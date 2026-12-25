#!/usr/bin/env python3
"""Local-only construction checks for three real managed Windows lab fixtures."""
import argparse
import hashlib
import os
from pathlib import Path
import re
import subprocess
import tomllib
import zipfile

from build_managed_manifest import verify_manifest

VERSIONS=('0.1.0-alpha.2','0.1.0-alpha.3','0.1.0-alpha.4')
LOCAL_PACKAGES=frozenset({'relayhush-appaudio','relayhush-core','relayhush-desktop','relayhush-managed-protocol','relayhush-manager','relayhush-media','relayhush-platform','relayhush-server','relayhush-updater'})
DESKTOP='relayhush-desktop.exe'
DESKTOP_IMPORTS='relayhush-desktop.reviewed-dlls.txt'
MAX_ZIP=64*1024*1024
MAX_TOTAL=192*1024*1024
MAX_ENTRY=128*1024*1024
MAX_ENTRIES=2048


def need(ok,reason):
    if not ok:raise ValueError(reason)


def bump_bytes(root,lock):
    old,new=(v.encode('ascii') for v in VERSIONS[:2])
    parsed=tomllib.loads(root.decode('utf-8'));need(parsed['workspace']['package']['version']==VERSIONS[0],'unexpected source version')
    changed_root,n=re.subn(rb'(?m)^version = "'+re.escape(old)+rb'"(?=\r?$)',b'version = "'+new+b'"',root)
    need(n==1,'workspace version replacement must be exact')
    parsed['workspace']['package']['version']=VERSIONS[1]
    need(tomllib.loads(changed_root.decode('utf-8'))==parsed,'workspace manifest changed beyond version')
    original=tomllib.loads(lock.decode('utf-8'))
    local={p['name']:p for p in original['package'] if 'source' not in p}
    need(set(local)==LOCAL_PACKAGES and len(local)==sum('source' not in p for p in original['package']),'unexpected workspace/local package graph')
    need(all(p['version']==VERSIONS[0] for p in local.values()),'unexpected local lock version')
    chunks=lock.split(b'[[package]]');seen=set()
    for i,chunk in enumerate(chunks[1:],1):
        match=re.search(rb'(?m)^name = "([^"\r\n]+)"(?=\r?$)',chunk)
        need(match is not None,'malformed lock package')
        name=match.group(1).decode('utf-8')
        if name not in LOCAL_PACKAGES:continue
        need(name not in seen,'duplicate local lock package');seen.add(name)
        chunks[i],n=re.subn(rb'(?m)^version = "'+re.escape(old)+rb'"(?=\r?$)',b'version = "'+new+b'"',chunk)
        need(n==1,'local lock version replacement must be exact')
    need(seen==LOCAL_PACKAGES,'incomplete local lock change')
    changed_lock=b'[[package]]'.join(chunks)
    for p in local.values():p['version']=VERSIONS[1]
    need(tomllib.loads(changed_lock.decode('utf-8'))==original,'dependency graph or external package changed')
    return changed_root,changed_lock


def bump(root):
    root=Path(root);manifest=root/'Cargo.toml';lock=root/'Cargo.lock'
    source_m,source_l=manifest.read_bytes(),lock.read_bytes()
    a,b=bump_bytes(source_m,source_l)
    manifest.write_bytes(a);lock.write_bytes(b)
    print('MANAGED_E2E_LOCAL_WORKSPACE_VERSION_ALPHA3_ONLY',flush=True)


def file_record(path):
    with path.open('rb') as f:return path.stat().st_size,hashlib.file_digest(f,'sha256').hexdigest()


def verify_zip(root,archive,version):
    root=Path(root);archive=Path(archive)
    obj=verify_manifest(root,version)
    inventory={v['path']:(v['size'],v['sha256']) for v in obj['files']}
    need(len(inventory)==len(obj['files']),'duplicate package manifest path')
    manifest=root/'managed-package.json'
    expected={**inventory,'managed-package.json':file_record(manifest)}
    need(0<archive.stat().st_size<=MAX_ZIP,'fixture archive size limit')
    seen=set();directories=set();total=0
    with zipfile.ZipFile(archive) as z:
        members=z.infolist();need(0<len(members)<=MAX_ENTRIES,'fixture ZIP entry count')
        for entry in members:
            name=entry.filename
            if entry.is_dir():
                clean=name.rstrip('/')
                need(clean not in directories and clean.startswith('third-party') and any(v.startswith(clean+'/') for v in expected),'unexpected ZIP directory')
                directories.add(clean);continue
            need(name in expected and name not in seen,'unexpected or duplicate fixture member')
            seen.add(name);size,digest=expected[name];total+=size
            need(entry.file_size==size and size<=MAX_ENTRY and total<=MAX_TOTAL and not(entry.flag_bits&1),'fixture member bounds')
            h=hashlib.sha256();count=0
            with z.open(entry) as r:
                while data:=r.read(65536):
                    count+=len(data);need(count<=size,'fixture member expanded beyond declared bytes');h.update(data)
            need(count==size and h.hexdigest()==digest,'fixture ZIP member differs from verified package inventory')
        need(seen==set(expected),'fixture ZIP missing inventory')
    return {'version':version,'files':inventory}


def compare_packages(packages):
    need(tuple(x['version'] for x in packages)==VERSIONS,'fixture version roles do not match exact alpha2/3/4')
    old,nxt,bad=(x['files'] for x in packages)
    need(set(old)==set(nxt)==set(bad),'fixture inventories changed')
    need(old[DESKTOP]!=nxt[DESKTOP],'actual desktop binary must change')
    need(all(old[name]==nxt[name] for name in old if name not in {DESKTOP,DESKTOP_IMPORTS}),'stable manager/server/notices or unrelated files changed')
    need(nxt==bad,'bad fixture must be byte-identical to good fixture except declared manifest version')


def verify_triplet(roots,zips):
    need(len(roots)==len(zips)==3,'need three exact fixture roles')
    compare_packages([verify_zip(r,z,v) for r,z,v in zip(roots,zips,VERSIONS)])


def self_check(exe,version):
    need(version in VERSIONS[:2],'self-check only exact actual desktop versions')
    exe=Path(exe).resolve(strict=True)
    env={k:v for k,v in os.environ.items() if not k.startswith('RELAYHUSH_')}
    r=subprocess.run([exe,'--self-check'],capture_output=True,timeout=15,check=False,text=True,env=env,cwd=exe.parent)
    expected=f'Relayhush {version} | native voice compiled: false | OS: windows | no devices accessed'
    need(r.returncode==0 and r.stdout.strip()==expected,'actual desktop version or text-only self-check refused')
    print('MANAGED_E2E_REAL_DESKTOP_SELF_CHECK_'+version,flush=True)


def main():
    p=argparse.ArgumentParser(description=__doc__);subs=p.add_subparsers(dest='cmd',required=True)
    b=subs.add_parser('bump');b.add_argument('root',type=Path)
    s=subs.add_parser('self-check');s.add_argument('exe',type=Path);s.add_argument('version')
    v=subs.add_parser('verify');v.add_argument('old_root',type=Path);v.add_argument('old_zip',type=Path);v.add_argument('next_root',type=Path);v.add_argument('next_zip',type=Path);v.add_argument('bad_root',type=Path);v.add_argument('bad_zip',type=Path)
    a=p.parse_args()
    try:
        if a.cmd=='bump':bump(a.root)
        elif a.cmd=='self-check':self_check(a.exe,a.version)
        else:
            verify_triplet([a.old_root,a.next_root,a.bad_root],[a.old_zip,a.next_zip,a.bad_zip]);print('MANAGED_E2E_THREE_EXACT_FIXTURE_INVENTORIES_VERIFIED',flush=True)
    except (ValueError,OSError,KeyError,UnicodeError,zipfile.BadZipFile,subprocess.SubprocessError) as exc:
        # Do not echo arbitrary subprocess output, filesystem paths or env values.
        raise SystemExit('MANAGED_E2E_FIXTURE_BLOCKED '+type(exc).__name__) from None

if __name__=='__main__':main()
