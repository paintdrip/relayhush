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
WORKSPACE={*ROOTS,'relayhush-media','relayhush-appaudio','relayhush-platform'}
SDK={'livekit','libwebrtc','webrtc-sys','webrtc-sys-build'}
SOURCE='registry+https://github.com/rust-lang/crates.io-index'
TERMS={'MIT','MIT-0','Apache-2.0','BSD-2-Clause','BSD-3-Clause','ISC','0BSD','CC0-1.0','Unlicense','Zlib','BSL-1.0','Unicode-3.0','Unicode-DFS-2016','OpenSSL','OFL-1.1','Ubuntu-font-1.0','CDLA-Permissive-2.0'}
RUST_COMMIT='4fe83d837d4fb63f0c49e9bf5c74ea07cb8ced25'
REPO=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(REPO/'scripts'))
import collect_notices as common

def require(cond, message):
    if not cond: raise ValueError(message)

def sha(data): return hashlib.sha256(data).hexdigest()

def graph_keys(output):
    rows={}
    for line in output.splitlines():
        # cargo tree --prefix none --format '{p}|{f}' includes workspace path
        # and a trailing deduplication marker; all non-record lines must be known.
        if line.strip() in ('','[build-dependencies]'): continue
        match=re.fullmatch(r'([^ ]+) v([^ |]+)(?: \([^|]*\))?\|([^|]*?)(?: \(\*\))?',line)
        require(match is not None, 'unexpected cargo tree output: '+line)
        name,version,features=match.groups()
        normalized=','.join(sorted(filter(None,features.split(','))))
        rows.setdefault((name,version),set()).add(normalized)
    require(rows,'empty graph')
    return {key:sorted(features) for key,features in rows.items()}

def license_terms(expression):
    # This is intentionally a restrictive diagnostic filter, not an SPDX parser
    # or legal conclusion. Even unknown alternatives block automatic approval.
    expression=expression or ''
    if expression in ('MIT/Apache-2.0','Apache-2.0 / MIT'):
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

def call(project,*args):
    return subprocess.check_output(args,cwd=project,text=True,encoding='utf-8')

def inventory(project, destination,feature,notice_dir=None):
    # Baseline voice is a read-only inventory comparison, never a candidate.
    require(feature in ('voice','voice-vp8-only'),'unexpected feature')
    common_args=['--locked','--offline','--no-default-features','--features',f'relayhush-desktop/{feature}']
    tree=call(project,'cargo','tree',*common_args,'--target',TARGET,*[arg for p in ROOTS for arg in ('-p',p)],'-e','normal,build','--prefix','none','--format','{p}|{f}')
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
    entries=json.loads((project/'scripts/notice-overrides.json').read_text())['entries']
    native_dir=Path(__file__).resolve().parent
    native_entries=json.loads((native_dir/'inherited-lock.json').read_text())['entries']
    if notice_dir is not None:
        require(not notice_dir.exists(),'diagnostic notice destination already exists')
        notice_dir.mkdir(parents=True)
        (notice_dir/'NOT-FOR-DISTRIBUTION.txt').write_text('Unapproved diagnostic Rust notices only. Native SDK, complete binary SBOM and legal review pending.\n',encoding='utf-8')
    workspace=[]
    rows=[]
    blocked=[]
    for key,package in sorted(packages.items()):
        name,version=key
        if package['source'] is None:
            require(name in WORKSPACE, 'unexpected local dependency: '+name)
            workspace.append({'name':name,'version':version,'features':graph[key]})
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
            files,provenance=archive_notices(package,checksum)
            row['vcs']=provenance
            inherited=common.read_overrides(package,entries,project/'scripts')
            inherited+=common.read_overrides(package,native_entries,native_dir)
            extra=common.extra_notices(package,Path(package['manifest_path']).parent)
            if not any('/' not in path and len(raw)>300 and path.upper().startswith(('LICENSE','LICENCE','COPYING')) for path,raw in files.items()) and not any(len(raw)>300 and entry['upstream_path'].upper().startswith(('LICENSE','LICENCE','COPYING')) for entry,raw in inherited) and package.get('license_file') not in files:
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
    require({p['name'] for p in workspace}==WORKSPACE, 'native workspace closure changed')
    if __import__('os').environ.get('RUSTC'):blocked.append({'reason':'explicit RUSTC override; query-only host modeling or custom compiler is not actual release evidence'})
    if host!=TARGET:blocked.append({'reason':'cross-host inventory; actual Windows host required'})
    if feature!='voice-vp8-only':blocked.append({'reason':'baseline stock voice feature; never a redistribution candidate'})
    result={'scope':'candidate inventory only; no release clearance','target':TARGET,'host':host,'feature':feature,'cargo_lock_sha256':sha(lockbytes),'rust_commit':RUST_COMMIT,'workspace':workspace,'packages':rows,'blockers':blocked}
    destination.parent.mkdir(parents=True,exist_ok=True)
    with destination.open('x',encoding='utf-8') as out:json.dump(result,out,indent=2);out.write('\n')
    print(f'{len(rows)} registry packages, {len(workspace)} workspace packages, {len(blocked)} diagnostic blockers; no clearance.')

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project',type=Path,default=REPO)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--notice-dir',type=Path,help='write diagnostic-only Rust notice copies; may be incomplete and never a release package')
    parser.add_argument('--feature',choices=('voice','voice-vp8-only'),default='voice-vp8-only')
    args=parser.parse_args()
    inventory(args.project.resolve(),args.output.resolve(),args.feature,args.notice_dir.resolve() if args.notice_dir else None)

if __name__=='__main__':main()
