#!/usr/bin/env python3
"""Fail-closed notice pack for reviewed Windows text-only release graph.

This scope explicitly excludes native WebRTC binaries (LGPL/static-link review pending).
The artifact still requires release/PE dependency checks; this is not legal advice.
"""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import sys
import tomllib
import tarfile
import urllib.request
import xml.etree.ElementTree as ET

TEXT_TARGET = 'x86_64-pc-windows-msvc'
FONT_NOTICES = ('fonts/Hack-Regular.txt', 'fonts/OFL.txt', 'fonts/UFL.txt', 'fonts/emoji-icon-font-mit-license.txt')
TEXT_PACKAGES = ('relayhush-desktop','relayhush-server','relayhush-updater')
TEXT_WORKSPACE = {*TEXT_PACKAGES,'relayhush-platform'}
NATIVE_NAMES = {'relayhush-media','relayhush-appaudio','livekit','libwebrtc','webrtc-sys','webrtc-sys-build'}


def validate_scope(scope, platform, graph):
    if scope == 'native':
        raise ValueError('native scope blocked: pinned WebRTC Windows archive statically includes FFmpeg LGPL-2.1-or-later; notices alone do not satisfy relink/source obligations')
    if scope != 'text' or platform != TEXT_TARGET:
        raise ValueError('scope/target not reviewed; only Windows x86_64 MSVC text is allowed')
    if {name for name, _ in graph} & NATIVE_NAMES:
        raise ValueError('native dependency found in text-only scope; do not package')


def verify_audit_graph(rows, audit, host='x86_64-unknown-linux-gnu'):
    def key(row): return (row['name'],row['version'],row['checksum'],row['license'])
    variants=audit.get('host_graph_variants', {'x86_64-unknown-linux-gnu':{'add':[],'remove':[]}})
    if host not in variants:
        raise ValueError(f'license scope host not reviewed: {host}')
    variant=variants[host]
    actual={key(row) for row in rows}; expected={key(row) for row in audit['packages']}
    remove={key(row) for row in variant['remove']}; add={key(row) for row in variant['add']}
    if not remove <= expected or add & (expected - remove):
        raise ValueError(f'license scope invalid host variant: {host}')
    expected=(expected-remove)|add
    if actual != expected:
        added=sorted(actual-expected); removed=sorted(expected-actual)
        raise ValueError(f'license scope lock mismatch: added={added}, removed={removed}; re-audit before packaging')


def checked_file(root, relative):
    root=root.resolve(); p=(root/relative).resolve()
    if not p.is_relative_to(root) or not p.is_file(): raise ValueError(f'missing/outside notice: {relative}')
    return p


def read_registry_snapshot_lock(script_dir):
    document=json.loads((script_dir/'alpha2-registry-notice-lock.json').read_text(encoding='utf-8'))
    entries={}
    for row in document['packages']:
        key=(row['name'],row['version'])
        if key in entries or not re.fullmatch(r'[0-9a-f]{64}',row['checksum']) or not re.fullmatch(r'[0-9a-f]{40}',row['crate_revision']):
            raise ValueError(f'invalid registry snapshot identity: {key}')
        identifier='-'.join(key)
        if 'crate_vcs_dirty' in row and not isinstance(row['crate_vcs_dirty'],bool):raise ValueError(f'invalid original registry dirty-marker declaration: {key}')
        if row['crate_download_url']!=f'https://static.crates.io/crates/{key[0]}/{identifier}.crate':
            raise ValueError(f'unpinned registry snapshot URL: {key}')
        seen=set()
        for file in row['files']:
            name=file['crate_path']
            pure=PurePosixPath(name)
            if pure.is_absolute() or '..' in pure.parts or name!=pure.as_posix() or '\\' in name or name in seen or file['local_path']!=f'notice-sources/registry-alpha2/{identifier}/{name}':
                raise ValueError(f'invalid registry snapshot path: {key}')
            seen.add(name)
            if hashlib.sha256(checked_file(script_dir,file['local_path']).read_bytes()).hexdigest()!=file['sha256']:
                raise ValueError(f'registry snapshot checksum mismatch: {key}/{name}')
        if not seen or not any('/' not in name for name in seen):raise ValueError(f'missing root registry snapshot: {key}')
        entries[key]=row
    audit=json.loads((script_dir/'notice-scope-lock.json').read_text(encoding='utf-8'))
    key=lambda row:(row['name'],row['version'],row['checksum'],row['license'])
    if not entries or {key(row) for row in entries.values()}!={key(row) for row in audit['registry_snapshot_packages']}:
        raise ValueError('alpha2 registry snapshot package set mismatch')
    return entries


def verify_registry_snapshot(package,checksum,entry,script_dir):
    key=(package['name'],package['version']);identifier='-'.join(key)
    if entry['checksum']!=checksum or entry['license']!=package.get('license') or entry['repository']!=package.get('repository'):
        raise ValueError(f'registry snapshot metadata mismatch: {identifier}')
    directory=Path(package['manifest_path']).parent
    vcs=json.loads(checked_file(directory,'.cargo_vcs_info.json').read_text(encoding='utf-8'))
    if vcs['git']['sha1']!=entry['crate_revision'] or vcs.get('path_in_vcs','')!=entry['path_in_vcs'] or ('crate_vcs_dirty' in entry and vcs['git'].get('dirty',False)!=entry['crate_vcs_dirty']):
        raise ValueError(f'registry snapshot crate revision mismatch: {identifier}')
    # Cargo's exact registry cache archive, not a mutable Git branch or an unverified extracted file.
    archive=directory.parents[2]/'cache'/directory.parent.name/f'{identifier}.crate'
    if not archive.is_file():raise ValueError(f'missing original registry archive: {identifier}')
    with archive.open('rb') as f:actual_checksum=hashlib.file_digest(f,'sha256').hexdigest()
    if actual_checksum!=checksum:raise ValueError(f'original registry archive checksum mismatch: {identifier}')
    expected={f['crate_path']:f for f in entry['files']}
    actual={p.relative_to(directory).as_posix() for p in directory.rglob('*') if p.is_file() and named_notice(p)}
    if package.get('license_file'):actual.add(package['license_file'])
    if set(expected)!=actual:raise ValueError(f'registry snapshot notice inventory mismatch: {identifier}')
    # Re-read the original validated archive too; extraction and checked-in
    # snapshots alone must not be able to agree on a tampered notice.
    with tarfile.open(archive,mode='r:gz') as tar:
        members=tar.getmembers()
        if 'crate_vcs_dirty' in entry:
            original_vcs=[m for m in members if m.name==f'{identifier}/.cargo_vcs_info.json']
            if len(original_vcs)!=1 or not original_vcs[0].isfile() or tar.extractfile(original_vcs[0]).read()!=checked_file(directory,'.cargo_vcs_info.json').read_bytes():
                raise ValueError(f'original registry archive VCS evidence mismatch: {identifier}')
        for name,file in expected.items():
            original=checked_file(script_dir,file['local_path']).read_bytes()
            extracted=checked_file(directory,name).read_bytes()
            matches=[m for m in members if m.name==f'{identifier}/{name}']
            if len(matches)!=1 or not matches[0].isfile():raise ValueError(f'invalid registry archive notice member: {identifier}/{name}')
            member=tar.extractfile(matches[0])
            if member is None or member.read()!=original or extracted!=original or hashlib.sha256(original).hexdigest()!=file['sha256']:
                raise ValueError(f'registry snapshot notice mismatch: {identifier}/{name}')
    result={'crate_download_url':entry['crate_download_url'],'crate_revision':entry['crate_revision'],'path_in_vcs':entry['path_in_vcs'],'original_archive_sha256':checksum,'snapshot_files':[{'path':f['crate_path'],'sha256':f['sha256']} for f in entry['files']]}
    if 'crate_vcs_dirty' in entry:result['crate_vcs_dirty']=entry['crate_vcs_dirty']
    return result


def read_overrides(package, entries, sources_root, verify_network=False):
    matched=[]; directory=Path(package['manifest_path']).parent
    identifier=f"{package['name']}-{package['version']}"
    for entry in entries:
        if identifier not in entry['packages']: continue
        vcs_path=directory/'.cargo_vcs_info.json'
        if not vcs_path.is_file(): raise ValueError(f'missing crate revision evidence for {identifier}')
        revision=json.loads(vcs_path.read_text())['git']['sha1']
        expected_revision=entry.get('crate_revision',entry['revision'])
        if revision != expected_revision or not re.fullmatch(r'[0-9a-f]{40}',entry['revision']):
            raise ValueError(f'pinned revision mismatch for {identifier}')
        repo=entry['repository']
        if not repo.startswith('https://github.com/'):
            raise ValueError('unapproved upstream repository')
        expected_url=f"https://raw.githubusercontent.com/{repo.removeprefix('https://github.com/')}/{entry['revision']}/{entry['upstream_path']}"
        if entry['url'] != expected_url: raise ValueError('unpinned upstream URL')
        if 'crate_revision' in entry:
            evidence=checked_file(sources_root,entry['submodule_evidence'])
            if hashlib.sha256(evidence.read_bytes()).hexdigest()!=entry['submodule_evidence_sha256']:
                raise ValueError('submodule evidence checksum mismatch')
            submod=json.loads(evidence.read_text());
            if submod.get('sha')!=entry['revision']:
                raise ValueError('submodule revision mismatch')
        source=checked_file(sources_root,entry['local_path']); raw=source.read_bytes()
        if hashlib.sha256(raw).hexdigest()!=entry['sha256']:
            raise ValueError(f'upstream license checksum mismatch: {entry["url"]}')
        if verify_network:
            req=urllib.request.Request(entry['url'],headers={'User-Agent':'relayhush-notice-audit'})
            with urllib.request.urlopen(req,timeout=30) as resp: remote=resp.read()
            if hashlib.sha256(remote).hexdigest()!=entry['sha256']:
                raise ValueError(f'upstream license network checksum mismatch: {entry["url"]}')
        matched.append((entry,raw))
    return matched


def named_notice(path):
    upper=path.name.upper()
    return upper.startswith(('LICENSE','LICENCE','COPYING','NOTICE','COPYRIGHT','PATENTS')) \
        or upper.endswith(('-LICENSE.TXT','-LICENSE.MD','-LICENCE.TXT'))


def extra_notices(package,directory):
    name=package['name']; result={}
    if name=='epaint_default_fonts':
        for path in FONT_NOTICES: result[path]=checked_file(directory,path).read_bytes()
    if name=='libsqlite3-sys':
        # SQLite's bundled amalgamation contains exact public-domain declaration.
        source=checked_file(directory,'sqlite3/sqlite3.h').read_text(encoding='utf-8')
        end=source.find('*************************************************************************')
        if end<0 or 'disclaims copyright' not in source[:end]: raise ValueError('SQLite copyright declaration missing')
        result['embedded/SQLite-public-domain-notice.txt']=source[:end].encode('utf-8')
    if name=='khronos_api':
        # The crate embeds registry XML at build time. Keep copyright/license
        # comments from the exact packaged GL/EGL/WGL/ANGLE files.
        for relative in ('api/xml/gl.xml','api/xml/wgl.xml','api/xml/glx.xml','api_egl/api/egl.xml','api_angle/scripts/gl_angle_ext.xml','api_angle/scripts/egl_angle_ext.xml'):
            source=checked_file(directory,relative).read_text(encoding='utf-8')
            parser=ET.XMLParser(target=ET.TreeBuilder(insert_comments=True)); xml=ET.fromstring(source,parser=parser)
            notices=[]
            for child in list(xml):
                if child.tag not in ('comment',ET.Comment): continue
                if child.text and re.search(r'Copyright|Permission is hereby granted|Licensed under',child.text,re.I): notices.append(child.text.strip())
                if notices and child.tag=='comment': break
            if not notices: raise ValueError(f'generated registry license header missing: {relative}')
            result['embedded/'+relative.replace('/','_')+'.notice.txt']=('\n\n'.join(notices)+'\n').encode('utf-8')
        # ANGLE comment points to external BSD LICENSE; exact submodule override required below.
    return result


def collect_crate_notices(package,destination,entries,sources_root,verify_network=False):
    directory=Path(package['manifest_path']).parent; destination=Path(destination)
    files={}; root_notice=False
    for p in directory.rglob('*'):
        if not p.is_file() or not named_notice(p): continue
        relative=p.relative_to(directory).as_posix(); files[relative]=checked_file(directory,relative).read_bytes()
        root_notice |= '/' not in relative
    if package.get('license_file'):
        relative=package['license_file']; files[relative]=checked_file(directory,relative).read_bytes(); root_notice=True
    files.update(extra_notices(package,directory))
    inherited=read_overrides(package,entries,sources_root,verify_network)
    if not root_notice and not inherited:
        raise ValueError(f"missing root-level or verified inherited license for {package['name']}-{package['version']}")
    if package['name']=='khronos_api' and not any('crate_revision' in entry for entry,_ in inherited):
        raise ValueError('missing exact ANGLE submodule BSD license')
    inherited_rows=[]
    for entry,raw in inherited:
        path='upstream/'+entry['upstream_path'].replace('/','_')
        if path in files: path='upstream/'+entry['repository'].rsplit('/',1)[-1]+'-'+path.removeprefix('upstream/')
        files[path]=raw
        inherited_rows.append({k:entry[k] for k in ('url','revision','sha256','repository','upstream_path')})
    if not files:raise ValueError(f'missing notice content for {package["name"]}')
    destination.mkdir(parents=True,exist_ok=True)
    for relative,raw in sorted(files.items()):
        path=destination/relative;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(raw)
    return {'name':package['name'],'version':package['version'],'license_expression':package['license'],
        'notice_files':[{ 'path':name,'sha256':hashlib.sha256(raw).hexdigest() } for name,raw in sorted(files.items())],
        'inherited_notices':inherited_rows}


def cargo_json(args,root):
    return json.loads(subprocess.check_output(['cargo',*args],cwd=root))


def text_graph(project,platform):
    output=subprocess.check_output(['cargo','tree','--locked','--offline','--target',platform,*[arg for package in TEXT_PACKAGES for arg in ('-p',package)],'--no-default-features','-e','normal,build','--prefix','none','--format','{p}'],cwd=project,text=True)
    graph=set()
    for line in output.splitlines():
        match=re.match(r'^([^ ]+) v([^ ]+)',line.strip())
        if match:graph.add((match.group(1), match.group(2)))
    if not graph:raise ValueError('empty cargo target graph')
    return graph


def collect(project, destination, scope, platform, verify_network=False):
    validate_scope(scope,platform,set())
    script_dir=Path(__file__).resolve().parent
    audit=json.loads((script_dir/'notice-scope-lock.json').read_text()); entries=json.loads((script_dir/'notice-overrides.json').read_text())['entries']
    registry_snapshots=read_registry_snapshot_lock(script_dir)
    graph=text_graph(project,platform);validate_scope(scope,platform,graph)
    if not TEXT_WORKSPACE <= {name for name,_ in graph}:raise ValueError('missing reviewed workspace package in text graph')
    metadata=cargo_json(['metadata','--locked','--offline','--no-default-features','--format-version','1','--filter-platform',platform],project)
    lock=tomllib.loads((project/'Cargo.lock').read_text());checksums={(p['name'],p['version']):p.get('checksum') for p in lock['package'] if p.get('source')}
    packages=[p for p in metadata['packages'] if p.get('source') and (p['name'],p['version']) in graph]
    actual=[{'name':p['name'],'version':p['version'],'checksum':checksums.get((p['name'],p['version'])),'license':p.get('license')} for p in packages]
    if any(not p['checksum'] or not p['license'] for p in actual):raise ValueError('unverified crate checksum/license in text scope')
    if {(p['name'],p['version']) for p in packages} != {key for key in graph if key[0] not in TEXT_WORKSPACE}:
        raise ValueError('cargo scope resolution incomplete or unexpected workspace package; re-audit')
    # Installed exact rustc documentation is the distribution-specific license inventory
    # (including standard library components not in Cargo.lock).
    version=subprocess.check_output(['rustc','--version','--verbose'],cwd=project,text=True)
    for key in ('release','commit-hash'):
        line=next((x for x in version.splitlines() if x.startswith(f'{key}: ')), '')
        if line != f'{key}: {audit["rustc"][key]}': raise ValueError('Rust toolchain provenance changed; re-audit')
    host=next((x.removeprefix('host: ') for x in version.splitlines() if x.startswith('host: ')), '')
    verify_audit_graph(actual,audit,host=host)
    if not set(registry_snapshots) <= {(p['name'],p['version']) for p in actual}:raise ValueError('missing reviewed alpha2 registry snapshot package')
    sysroot=Path(subprocess.check_output(['rustc','--print','sysroot'],cwd=project,text=True).strip())
    rustdocs=sysroot/'share/doc/rust'
    rust_notices=[checked_file(rustdocs,name) for name in ('COPYRIGHT-library.html','COPYRIGHT.html')]
    # Stage in a temporary sibling: a failed notice check leaves no convincing partial pack.
    destination=destination.resolve();stage=destination.with_name(destination.name+'.staging')
    if stage.exists():raise ValueError(f'stale collector stage exists: {stage}; remove explicitly before retry')
    if destination.exists():raise ValueError(f'notice destination already exists: {destination}')
    stage.mkdir(parents=True)
    try:
        rows=[]
        for package in sorted(packages,key=lambda p:(p['name'],p['version'])):
            key=(package['name'],package['version'])
            proof=verify_registry_snapshot(package,checksums[key],registry_snapshots[key],script_dir) if key in registry_snapshots else None
            row=collect_crate_notices(package,stage/'rust'/f"{package['name']}-{package['version']}",entries,script_dir,verify_network)
            row['crate_checksum']=checksums[key]
            if proof is not None:row['registry_snapshot']=proof
            rows.append(row)
        rustdir=stage/'rust-toolchain';rustdir.mkdir()
        for file in rust_notices:shutil.copyfile(file,rustdir/file.name)
        (rustdir/'rustc-version.txt').write_text(version,encoding='utf-8')
        (stage/'crate-notice-index.json').write_text(json.dumps({'scope':'reviewed Windows text-only desktop/server/updater normal/build graph; no native WebRTC; actual binary imports/release checks still required','target':platform,'host':host,'packages':rows,'rust_toolchain':[{ 'path':p.name,'sha256':hashlib.sha256(p.read_bytes()).hexdigest() } for p in rust_notices]},indent=2)+'\n',encoding='utf-8')
        stage.rename(destination)
    except BaseException:
        shutil.rmtree(stage,ignore_errors=True)
        raise
    print(f'Collected {len(rows)} reviewed crate packages + Rust toolchain files into {destination}')


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('destination',type=Path);parser.add_argument('--platform',required=True);parser.add_argument('--scope',choices=('text','native'),required=True);parser.add_argument('--project',type=Path,default=Path.cwd());parser.add_argument('--verify-upstream',action='store_true',help='Re-download each exact URL and compare its checked-in hash (optional network provenance verification)');args=parser.parse_args()
    try:collect(args.project.resolve(),args.destination,args.scope,args.platform,args.verify_upstream)
    except (ValueError,OSError,subprocess.CalledProcessError,KeyError,tarfile.TarError) as error:print(f'NOTICE PACK BLOCKED: {error}',file=sys.stderr);sys.exit(1)


if __name__=='__main__':main()
