#!/usr/bin/env python3
"""Diagnostic inventory only. It never authorizes or packages a native release."""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
import tarfile
import tomllib

TARGET='x86_64-pc-windows-msvc'
ROOTS=('relayhush-desktop','relayhush-server','relayhush-updater')
WORKSPACE={*ROOTS,'relayhush-media','relayhush-appaudio','relayhush-platform','relayhush-core'}
FIRST_PARTY_MACRO='from_variants'
MACRO_PATH='crates/relayhush-enum-compat/Cargo.toml'
SDK={'livekit','libwebrtc','webrtc-sys','webrtc-sys-build'}
SOURCE='registry+https://github.com/rust-lang/crates.io-index'
TERMS={'MIT','MIT-0','Apache-2.0','BSD-2-Clause','BSD-3-Clause','ISC','0BSD','CC0-1.0','Unlicense','Zlib','BSL-1.0','Unicode-3.0','Unicode-DFS-2016','OpenSSL','OFL-1.1','Ubuntu-font-1.0','CDLA-Permissive-2.0'}
RUST_COMMIT='4fe83d837d4fb63f0c49e9bf5c74ea07cb8ced25'
REPO=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(REPO/'scripts'))
import collect_notices as common
import gpui_upstream_material

def require(cond, message):
    if not cond: raise ValueError(message)

def sha(data): return hashlib.sha256(data).hexdigest()

def graph_keys(output):
    rows={}
    for line in output.splitlines():
        # cargo tree --prefix none --format '{p}|{f}' includes workspace path
        # and a trailing deduplication marker; all non-record lines must be known.
        require(all(ord(c)>=32 and ord(c)!=127 for c in line),'Cargo tree must be plain source metadata, not colored terminal presentation')
        if line in ('','[build-dependencies]'): continue
        match=re.fullmatch(r'([^ ]+) v([^ |]+)(?: \([^|]*\))?\|([^|]*?)(?: \(\*\))?',line)
        require(match is not None, 'unexpected cargo tree output: '+line)
        name,version,features=match.groups()
        require(not any(c.isspace() or c in '()[]' for c in features) and
                (not features or all(features.split(','))),'invalid rendered Cargo feature token')
        normalized=','.join(sorted(filter(None,features.split(','))))
        rows.setdefault((name,version),set()).add(normalized)
    require(rows,'empty graph')
    return {key:sorted(features) for key,features in rows.items()}

def declared_activations(instances,package):
    declared=package.get('features')
    require(isinstance(declared,dict),'missing original Cargo package feature declarations')
    for instance in instances:
        flags=instance.split(',') if instance else []
        require(all(f and f in declared for f in flags) and len(flags)==len(set(flags)),
                'resolved feature not declared in the actual Cargo package metadata')

def license_terms(expression):
    # This is intentionally a restrictive diagnostic filter, not an SPDX parser
    # or legal conclusion. Even unknown alternatives block automatic approval.
    expression=expression or ''
    if expression in ('MIT/Apache-2.0','Apache-2.0 / MIT','Apache-2.0/MIT','MIT / Apache-2.0'):
        expression=expression.replace('/',' OR ')
    expression=expression.replace('Apache-2.0 WITH LLVM-exception','Apache-2.0')
    terms=re.findall(r'[^\s()]+|[()]',expression)
    unknown=set(terms)-TERMS-{'AND','OR','(',')'}
    require(terms and not unknown, f'unreviewed license expression: {expression!r}')
    position=0
    def factor():
        nonlocal position
        require(position<len(terms),'incomplete SPDX expression')
        token=terms[position];position+=1
        if token=='(':
            expression_tokens()
            require(position<len(terms) and terms[position]==')','unclosed SPDX group')
            position+=1
        else: require(token in TERMS,'invalid SPDX term')
    def expression_tokens():
        nonlocal position
        factor()
        while position<len(terms) and terms[position] in ('AND','OR'):
            position+=1
            factor()
    expression_tokens()
    require(position==len(terms),'unexpected SPDX token')

def archive_notices(package, checksum):
    name=f"{package['name']}-{package['version']}"
    directory=Path(package['manifest_path']).parent
    cache=directory.parents[2]/'cache'/directory.parent.name/f'{name}.crate'
    require(cache.is_file(), f'missing original archive: {name}')
    with cache.open('rb') as f:actual=hashlib.file_digest(f,'sha256').hexdigest()
    require(actual==checksum, f'archive checksum mismatch: {name}')
    files={}
    with tarfile.open(cache, mode='r:gz') as archive:
        members={}
        for m in archive.getmembers():
            p=PurePosixPath(m.name)
            require(not p.is_absolute() and '..' not in p.parts and '\\' not in m.name and p.parts[0]==name and m.name==p.as_posix(), f'unsafe archive member: {m.name}')
            require(m.name not in members,f'duplicate archive member: {m.name}')
            members[m.name]=m
            if len(p.parts)<2:continue
            relative=PurePosixPath(*p.parts[1:]).as_posix()
            if not (common.named_notice(p) or relative==package.get('license_file')):continue
            require(m.isfile(),f'nonregular notice: {m.name}')
            data=archive.extractfile(m).read()
            require(bool(data) and common.checked_file(directory,relative).read_bytes()==data,f'archive/extracted notice mismatch: {m.name}')
            files[relative]=data
        manifest=members.get(name+'/Cargo.toml')
        provenance={}
        if manifest:
            raw=archive.extractfile(manifest).read()
            require(common.checked_file(directory,'Cargo.toml').read_bytes()==raw, f'manifest mismatch: {name}')
            data=tomllib.loads(raw.decode('utf-8'))['package']
            require(data['name']==package['name'] and data['version']==package['version'] and data.get('license')==package.get('license'), f'archive package metadata mismatch: {name}')
            vcs=members.get(name+'/.cargo_vcs_info.json')
            if vcs:
                raw=archive.extractfile(vcs).read()
                require(common.checked_file(directory,'.cargo_vcs_info.json').read_bytes()==raw, f'archive revision mismatch: {name}')
                provenance=json.loads(raw)
    extracted={p.relative_to(directory).as_posix() for p in directory.rglob('*') if p.is_file() and common.named_notice(p)}
    if package.get('license_file'):extracted.add(package['license_file'])
    require(set(files)==extracted,f'archive/extracted notice inventory mismatch: {name}')
    return files,provenance

def registry_author_sources(package, checksum, directory, reference):
    # Source material from an author is considered only after checking the original .crate
    # and the locally extracted manifest/notice/VCS bytes used by this Cargo instance.
    files,provenance=archive_notices(package,checksum)
    original=gpui_upstream_material.material(package=package,checksum=checksum,vcs=provenance,
                                              packaged=files,directory=directory,reference=reference)
    return files,provenance,original


def hexf_declared_cc0(package,checksum,files,native_dir):
    """Narrow exact declared-CC0 evidence with NO invented upstream license file.
    A separate independent review decision is still mandatory for distribution.
    """
    if (package['name'],package['version'])!=('hexf-parse','0.2.1'):return None
    root=native_dir/'notice-sources/hexf-parse-cc0-declaration';evidence=json.loads((root/'declaration-evidence.json').read_bytes())
    require(checksum==evidence['checksum'] and package.get('license')=='CC0-1.0' and not files,'unexpected hexf package/terms/notice set; re-review')
    directory=Path(package['manifest_path']).parent;archive=directory.parents[2]/'cache'/directory.parent.name/'hexf-parse-0.2.1.crate'
    with tarfile.open(archive,'r:gz') as tar:
        members={m.name.removeprefix('hexf-parse-0.2.1/'):tar.extractfile(m).read() for m in tar.getmembers() if m.isfile()}
    require({k:sha(v) for k,v in members.items()}==evidence['archive_members'],'hexf original archive source/member set changed')
    for name,raw in members.items():require(common.checked_file(directory,name).read_bytes()==raw,'hexf extracted original archive mismatch: '+name)
    original=tomllib.loads(members['Cargo.toml.orig'].decode())['package'];vcs=json.loads(members['.cargo_vcs_info.json'])
    require(original['name']=='hexf-parse' and original['version']=='0.2.1' and original['license']=='CC0-1.0' and original['authors']==['Kang Seonghoon <public+rust@mearie.org>'] and vcs['git']['sha1']==evidence['source_revision'],'hexf original license declaration/author/revision changed')
    result={}
    for name,digest in evidence['public_legal_material'].items():
        raw=common.checked_file(root,name).read_bytes();require(sha(raw)==digest,'hexf documented CC0/source evidence bytes differ: '+name);result['embedded/hexf-cc0/'+name]=raw
    require(result['embedded/hexf-cc0/original-manifest.toml']==members['Cargo.toml.orig'] and result['embedded/hexf-cc0/normalized-manifest.toml']==members['Cargo.toml'] and result['embedded/hexf-cc0/cargo-vcs-info.json']==members['.cargo_vcs_info.json'],'hexf bundled original package attribution differs')
    result['embedded/hexf-cc0/declaration-evidence.json']=(root/'declaration-evidence.json').read_bytes();return result


def call(project,*args):
    return subprocess.check_output(args,cwd=project,text=True,encoding='utf-8')

def stock_patched_notice_row(package,proof,source_project,notice_dir,features):
    """Retain original Apache package materials for exact independently verified local patch.
    No pretending the modified source is an unchanged registry archive or first-party MIT.
    """
    import staged_bridge
    name=package['name'];row=dict(proof['packages'][name]);root=Path(package['manifest_path']).parent.resolve();require(root==(proof['stage']/'source'/row['path']).resolve() and package['version']==row['version'] and package.get('license')==row['license'],'actual Cargo patched package identity/path differs from staged proof');row['features']=features
    files={}
    for relative,digest in row['archive_notices'].items():
        raw=staged_bridge.path(root,relative).read_bytes();require(sha(raw)==digest,'patched package original legal bytes changed');files[relative]=raw
    embedded={}
    for filename,outname in [('Cargo.toml','upstream-manifest.toml'),('Cargo.toml.orig','upstream-manifest-original.toml'),('.cargo_vcs_info.json','upstream-cargo-vcs.json')]:embedded['embedded/'+outname]=staged_bridge.path(root,filename).read_bytes()
    patch=staged_bridge.path(source_project,staged_bridge.PATCH).read_bytes();require(sha(patch)==row['patch_manifest_sha256'],'canonical reviewed patch manifest changed');embedded['embedded/participant-gain-patch-manifest.json']=patch
    record={k:row[k] for k in ('name','version','source','original_source','checksum','license','repository','vcs','path','original_files_sha256','patched_files_sha256','changed_files','patch_manifest_sha256')};record['original_archive_url']=f'https://static.crates.io/crates/{name}/{name}-{row["version"]}.crate';record['modification_notice']='Relayhush modified only the listed receiver-local playout gain bridge source files'+(' and explicit isolated diagnostic factory opt-in bridge files' if row['patch_manifest_sha256'] in (staged_bridge.HISTORIC_DIAGNOSTIC_PATCH_SHA,staged_bridge.DIAGNOSTIC_PATCH_SHA) else '')+(' and the headset-only device processing policy/live state receipt' if row['patch_manifest_sha256']==staged_bridge.DIAGNOSTIC_PATCH_SHA else '')+'; exact Apache-2.0 original license and notice retained. Original upstream crate archive SHA is not the modified source tree SHA.'
    embedded['embedded/participant-gain-patch-provenance.json']=(json.dumps(record,indent=2,sort_keys=True)+'\n').encode();row['embedded_notices']={n:sha(b) for n,b in sorted(embedded.items())};inherited=[]
    for legal,digest in staged_bridge.LEGAL.items():
        raw=staged_bridge.path(proof['stage'],'inherited-legal/'+legal).read_bytes();require(sha(raw)==digest,'original inherited Apache package legal bytes changed');relative='upstream/'+staged_bridge.REV+'/'+legal;files[relative]=raw;inherited.append({'url':f'https://raw.githubusercontent.com/livekit/rust-sdks/{staged_bridge.REV}/{legal}','revision':staged_bridge.REV,'sha256':digest,'repository':'https://github.com/livekit/rust-sdks','upstream_path':legal})
    row['inherited_notices']=inherited;license_terms(row['license'])
    if notice_dir:
        dest=notice_dir/'rust'/f'{name}-{row["version"]}'
        for relative,raw in {**files,**embedded}.items():
            target=dest/relative;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(raw)
    return row


def inventory(project, destination,feature,notice_dir=None,source_project=None,stage_proof=None,*,diagnostic_renderer=None):
    source_project=project if source_project is None else source_project
    renderer=None
    if diagnostic_renderer is not None:
        import gpui_prepared_inventory as prepared
        require(stage_proof is None and feature==prepared.FEATURE,'separate reviewed prepared-renderer diagnostic required')
        stage_proof,renderer=prepared.verified_sources(source_project,diagnostic_renderer,project)
    # Baseline voice is a read-only inventory comparison, never a candidate.
    require(feature in ('voice','voice-vp8-only','voice-vp8-only,windows-native-renderer','voice-vp8-only,windows-native-renderer,portable-provenance','stable-client','stable-client,voice-vp8-only'),'unexpected feature')
    qualified=','.join('relayhush-desktop/'+f for f in feature.split(','))+',relayhush-server/sfu-gateway'
    common_args=['--locked','--offline','--no-default-features','--features',qualified]
    tree=call(project,'cargo','tree','--color','never',*common_args,'--target',TARGET,*[arg for p in ROOTS for arg in ('-p',p)],'-e','normal,build','--prefix','none','--format','{p}|{f}')
    graph=graph_keys(tree)
    metadata=json.loads(call(project,'cargo','metadata',*common_args,'--format-version','1'))
    lockbytes=(project/'Cargo.lock').read_bytes()
    lock=tomllib.loads(lockbytes.decode('utf-8'))
    packages={}
    for package in metadata['packages']:
        key=(package['name'],package['version'])
        if key not in graph:continue
        require(key not in packages, f'ambiguous metadata identity {key}')
        packages[key]=package
    require(set(packages)==set(graph),'incomplete metadata/target tree')
    require(SDK <= {n for n,_ in graph},'native SDK packages missing')
    version=call(project,'rustc','--version','--verbose')
    require('commit-hash: '+RUST_COMMIT in version, 'unexpected Rust toolchain')
    host=re.search(r'^host: (.*)$',version,re.M).group(1)
    entries=json.loads((source_project/'scripts/notice-overrides.json').read_text())['entries']
    native_dir=Path(__file__).resolve().parent
    native_entries=json.loads((native_dir/'inherited-lock.json').read_text())['entries']
    gpui_evidence=gpui_upstream_material.load_reference(native_dir) if any(n=='gpui' for n,_ in graph) else {}
    if notice_dir is not None:
        require(not notice_dir.exists(),'diagnostic notice destination already exists')
        notice_dir.mkdir(parents=True)
        (notice_dir/'NOT-FOR-DISTRIBUTION.txt').write_text('Unapproved diagnostic Rust notices only. Native SDK, complete binary SBOM and legal review pending.\n',encoding='utf-8')
    workspace=[]
    local_macro=False
    rows=[]
    patched=[]
    blocked=[]
    for key,package in sorted(packages.items()):
        name,version=key
        declared_activations(graph[key],package)
        if package['source'] is None:
            if renderer is not None and name=='gpui':
                candidates=[p for p in lock['package'] if (p['name'],p['version'])==key]
                require(len(candidates)==1 and 'source' not in candidates[0] and 'checksum' not in candidates[0],'unexpected prepared renderer lock origin')
                patched.append(prepared.renderer_notice(package,project,diagnostic_renderer,notice_dir,graph[key],renderer));continue
            if stage_proof and name in stage_proof['packages']:
                candidates=[p for p in lock['package'] if (p['name'],p['version'])==key]
                require(len(candidates)==1 and 'source' not in candidates[0] and 'checksum' not in candidates[0],'unexpected patched registry lock record')
                patched.append(stock_patched_notice_row(package,stage_proof,source_project,notice_dir,graph[key]));continue
            if name==FIRST_PARTY_MACRO:
                require(Path(package['manifest_path']).resolve()==(project/MACRO_PATH).resolve() and version=='1.0.2' and package.get('license')=='MIT' and any(t.get('kind')==['proc-macro'] for t in package['targets']), 'unreviewed local macro identity/path/license')
                records=[p for p in lock['package'] if p['name'] in {FIRST_PARTY_MACRO,'from_variants_impl'}]
                require(len(records)==1 and records[0]['name']==FIRST_PARTY_MACRO and 'source' not in records[0] and 'checksum' not in records[0],'external legacy macro still present')
                local_macro=True
            else:require(name in WORKSPACE, 'unexpected local dependency: '+name)
            identity={'name':name,'version':version,'features':graph[key]}
            if name==FIRST_PARTY_MACRO:
                identity['first_party_source']={'manifest_path':MACRO_PATH,'license':'MIT','manifest_sha256':sha((project/MACRO_PATH).read_bytes()),'source_files':{p.relative_to(project).as_posix():sha(p.read_bytes()) for p in sorted((project/MACRO_PATH).parent.joinpath('src').rglob('*.rs'))}}
            workspace.append(identity)
            continue
        candidates=[p for p in lock['package'] if (p['name'],p['version'])==key]
        require(len(candidates)==1,'ambiguous lock identity: '+name)
        source=candidates[0].get('source')
        checksum=candidates[0].get('checksum')
        require(source==package['source']==SOURCE and isinstance(checksum,str) and re.fullmatch(r'[0-9a-f]{64}',checksum), 'unreviewed registry source: '+name)
        row={'name':name,'version':version,'source':source,'checksum':checksum,'license':package.get('license'),'features':graph[key],'repository':package.get('repository')}
        try: license_terms(package.get('license'))
        except ValueError as exc:blocked.append({'package':name,'reason':str(exc)})
        try:
            files,provenance,author_material=registry_author_sources(package,checksum,native_dir,gpui_evidence)
            row['vcs']=provenance
            inherited=common.read_overrides(package,entries,source_project/'scripts')
            inherited+=common.read_overrides(package,native_entries,native_dir)
            inherited+=author_material
            extra=common.extra_notices(package,Path(package['manifest_path']).parent)
            binding_lock=native_dir/'renderer-binding-notices.json'
            if binding_lock.is_file():
                binding=json.loads(binding_lock.read_text()).get(f'{name}-{version}')
                if binding:
                    raw=common.checked_file(native_dir,binding['local_path']).read_bytes()
                    require(sha(raw)==binding['sha256'] and re.fullmatch(r'[0-9a-f]{64}',binding['source_sha256']) and re.fullmatch(r'[0-9a-f]{40}',binding['source_revision']),'generated registry legal excerpt provenance mismatch')
                    for rel,digest in binding['crate_generated_files_sha256'].items():require(sha(common.checked_file(Path(package['manifest_path']).parent,rel).read_bytes())==digest,'actual generated crate source differs from independently pinned binding: '+rel)
                    proof=common.checked_file(native_dir,binding['source_tree_evidence']).read_bytes();require(sha(proof)==binding['source_tree_evidence_sha256'],'generated binding source Git/lineage evidence differs')
                    extra['embedded/generated-registry-copyright.txt']=raw;extra['embedded/generated-registry-source-evidence.json']=proof
            declaration=hexf_declared_cc0(package,checksum,files,native_dir)
            if declaration:extra.update(declaration);row['declared_license_evidence']='explicit CC0 original package declaration with exact independently matched source and official legal text; independent review required'
            if not declaration and not any('/' not in path and len(raw)>300 and path.upper().startswith(('LICENSE','LICENCE','COPYING')) for path,raw in files.items()) and not any(len(raw)>300 and entry['upstream_path'].upper().startswith(('LICENSE','LICENCE','COPYING')) for entry,raw in inherited) and package.get('license_file') not in files:
                blocked.append({'package':name,'reason':'missing root or pinned inherited license'})
            row['archive_notices']={p:sha(raw) for p,raw in sorted(files.items())}
            row['embedded_notices']={p:sha(raw) for p,raw in sorted(extra.items())}
            row['inherited_notices']=[{k:entry[k] for k in ('url','revision','sha256','repository','upstream_path')} for entry,_ in inherited]
            if notice_dir:
                dest=notice_dir/'rust'/f'{name}-{version}'
                combined={**files,**extra}
                for entry,raw in inherited:
                    combined['upstream/'+entry['revision']+'/'+entry['upstream_path']]=raw
                for path,raw in combined.items():
                    target=dest/path
                    target.parent.mkdir(parents=True,exist_ok=True)
                    target.write_bytes(raw)
        except (ValueError,OSError,tarfile.TarError,KeyError) as exc:
            blocked.append({'package':name,'reason':str(exc)})
        rows.append(row)
    require({p['name'] for p in workspace}==WORKSPACE|({FIRST_PARTY_MACRO} if local_macro else set()), 'native workspace closure changed')
    if stage_proof:require({p['name'] for p in patched}==set(stage_proof['packages'])|({'gpui'} if renderer is not None else set()),'actual Cargo did not use exactly the independently verified modified source packages')
    if feature in ('stable-client','stable-client,voice-vp8-only'):
        import staged_bridge
        local={p['name']:{f for instance in p['features'] for f in instance.split(',') if f} for p in workspace}
        require(stage_proof and stage_proof['patch_manifest_sha256']==staged_bridge.DIAGNOSTIC_PATCH_SHA,'stable client requires exact isolated evidence bridge source proof')
        require(all('isolated-media-evidence' in local.get(name,set()) for name in ('relayhush-desktop','relayhush-media')),'stable client omitted isolated evidence feature')
    if __import__('os').environ.get('RUSTC'):blocked.append({'reason':'explicit RUSTC override; query-only host modeling or custom compiler is not actual release evidence'})
    if host!=TARGET:blocked.append({'reason':'cross-host inventory; actual Windows host required'})
    if feature=='voice':blocked.append({'reason':'baseline stock voice feature; never a redistribution candidate'})
    result={'scope':'candidate inventory only; no release clearance','target':TARGET,'host':host,'feature':feature,'cargo_lock_sha256':sha(lockbytes),'rust_commit':RUST_COMMIT,'workspace':workspace,'packages':rows,'blockers':blocked}
    if stage_proof:result['patched_packages']=patched
    if renderer is not None:result['scope']='prepared GPUI source comparison only; not a final model, PE or release clearance'
    destination.parent.mkdir(parents=True,exist_ok=True)
    with destination.open('x',encoding='utf-8') as out:json.dump(result,out,indent=2);out.write('\n')
    print(f'{len(rows)} registry packages, {len(workspace)} workspace packages, {len(blocked)} diagnostic blockers; no clearance.')

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project',type=Path,default=REPO)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--notice-dir',type=Path,help='write diagnostic-only Rust notice copies; may be incomplete and never a release package')
    parser.add_argument('--source-project',type=Path,help='clean canonical Git root for verified staged upstream source')
    parser.add_argument('--stage-provenance',type=Path,help='actual private staged source provenance JSON')
    parser.add_argument('--feature',choices=('voice','voice-vp8-only','voice-vp8-only,windows-native-renderer','voice-vp8-only,windows-native-renderer,portable-provenance','stable-client','stable-client,voice-vp8-only'),default='voice-vp8-only')
    args=parser.parse_args()
    project=args.project.resolve();source=args.source_project.resolve() if args.source_project else project
    require(bool(args.source_project)==bool(args.stage_provenance),'source-project and stage-provenance must be supplied together')
    proof=None
    if args.stage_provenance:
        import staged_bridge
        proof=staged_bridge.verify_stage(source,project,args.stage_provenance.resolve())
    inventory(project,args.output.resolve(),args.feature,args.notice_dir.resolve() if args.notice_dir else None,source,proof)

if __name__=='__main__':main()
