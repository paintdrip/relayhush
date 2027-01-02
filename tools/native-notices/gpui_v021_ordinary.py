#!/usr/bin/env python3
"""Ordinary .1 host source facts, distinct from all historical and prepared rights gates."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import sys
import tempfile
import tomllib

from gpui_host_evidence import (TARGET, UX_DIRECT_LF, require_package_rows,
    require_ux_manifest_checkout, require_ux_focus_features, require_legacy_chrono_absent)
from gpui_source_delta import archive_inventory, read_tree

PRODUCTS=tuple('relayhush-'+x for x in ('appaudio','core','desktop','media','platform','server','updater'))
V021_LOCK='382b321c8c2a58e34e2ad30ba921d98b918049b530563de88516c02e89d239f0'
V021_MANIFEST='58cef8f4a69d0d1722beca3251b1357dd7c267eae1084967ea720e11e9f1fb10'
REGISTRY='registry+https://github.com/rust-lang/crates.io-index'

def sha(raw):return hashlib.sha256(raw).hexdigest()

def source_prefix(manifest):
    version=tomllib.loads(manifest.decode('utf-8'))['workspace']['package']['version']
    if version not in ('0.2.0','0.2.1'):raise ValueError('Unreviewed ordinary source version')
    return 'relayhush-'+version

def project_v021_lock(raw):
    if sha(raw)!=V021_LOCK:raise ValueError('Unreviewed exact .1 lock')
    projected=raw
    for name in PRODUCTS:
        anchor=f'[[package]]\nname = "{name}"\nversion = "0.2.1"\n'.encode()
        if projected.count(anchor)!=1:raise ValueError('Missing unique first-party .1 lock rekey')
        projected=projected.replace(anchor,anchor.replace(b'0.2.1',b'0.2.0'),1)
    if sha(projected)!=UX_DIRECT_LF:raise ValueError('The seven rekeys do not preserve ordinary external lock')
    return projected

def project_v021_rows(rows):
    projected=[]
    for row in rows:
        if row['name'] in PRODUCTS:
            if row['version']!='0.2.1' or row['declared_license']!='MIT' or row['registry_sha256'] is not None:
                raise ValueError('Wrong actual first-party .1 package row')
            projected.append({**row,'version':'0.2.0'})
        else:
            if row['name'].startswith('relayhush-'):raise ValueError('Unexpected first-party name')
            projected.append(dict(row))
    return projected

def committed(root,relative,*,uniform_crlf=False):
    original=subprocess.check_output(['git','-C',str(root),'show','HEAD:'+relative])
    working=(root/relative).read_bytes()
    if working!=original and not (uniform_crlf and working==original.replace(b'\n',b'\r\n')):
        raise ValueError('Working manifest or lock differs from exact source')
    return original

def validate_checkout(root):
    manifest=committed(root,'Cargo.toml',uniform_crlf=True)
    if sha(manifest)!=V021_MANIFEST or source_prefix(manifest)!='relayhush-0.2.1':
        raise ValueError('Unreviewed exact .1 workspace manifest')
    raw=committed(root,'Cargo.lock');project_v021_lock(raw)
    for name in PRODUCTS:
        package=tomllib.loads(committed(root,'crates/'+name.removeprefix('relayhush-')+'/Cargo.toml',uniform_crlf=True).decode('utf-8'))['package']
        if package['name']!=name or package['version']!={'workspace':True} or package['license'] not in ('MIT',{'workspace':True}):
            raise ValueError('Actual first-party package identity differs')
    desktop=committed(root,'crates/desktop/Cargo.toml',uniform_crlf=True)
    require_ux_manifest_checkout((root/'crates/desktop/Cargo.toml').read_bytes(),desktop)
    return raw

def query(root,path,arguments,fmt):
    with path.open('wb') as out:
        subprocess.run(['cargo','tree','--locked','--color','never',*arguments,'--target',TARGET,'--edges','normal,build','--prefix','none','--format',fmt],cwd=root,stdout=out,check=True)

def archive_facts(row):
    home=Path(os.environ.get('CARGO_HOME',str(Path.home()/'.cargo'))).resolve()
    name,version=row['name'],row['version']
    matches=[p for p in (home/'registry/cache').glob('*/'+name+'-'+version+'.crate') if p.is_file()]
    if len(matches)!=1:raise ValueError('Missing or ambiguous actual registry archive')
    notices=archive_inventory(matches[0].parent,name,version,row['registry_sha256'])
    if len({n['path'] for n in notices})!=len(notices):raise ValueError('Duplicate archived notice identity')
    # Source facts only: a missing named license is not clearance. No notice text exported.
    return {'name':name,'version':version,'named_notice_count':len(notices),'named_notice_index_sha256':sha(json.dumps(notices,sort_keys=True,separators=(',',':'),ensure_ascii=True).encode('ascii'))}

def record(root,store):
    if sys.platform!='win32' or platform.machine().lower() not in ('amd64','x86_64'):
        raise ValueError('Ordinary actual Windows x64 only')
    if any(os.getenv(v) for v in ('RUSTC','RUSTC_WRAPPER','RUSTC_WORKSPACE_WRAPPER')):
        raise ValueError('Compiler overrides not permitted')
    cargo=subprocess.check_output(['cargo','-Vv'],text=True,encoding='utf-8')
    if not re.search(r'^cargo 1\.101\.0\b',cargo) or f'host: {TARGET}' not in cargo.splitlines():raise ValueError('Pinned actual Windows MSVC Cargo required')
    revision=subprocess.check_output(['git','-C',str(root),'rev-parse','HEAD'],text=True).strip()
    if not re.fullmatch('[a-f0-9]{40}',revision):raise ValueError('Exact Git revision required')
    raw=validate_checkout(root)
    locked={(x['name'],x['version']):x for x in tomllib.loads(raw.decode('utf-8'))['package']}
    # Ordinary Cargo fetch obtains actual archives; it does not compile, patch, or package.
    subprocess.run(['cargo','fetch','--locked','--target',TARGET],cwd=root,check=True)
    with tempfile.TemporaryDirectory() as d:
        graph=Path(d)/'graph.txt';args=['-p','relayhush-desktop','--features','stable-client']
        query(root,graph,args,'{p}|{l}')
        rows=[]
        for (name,version),license_expression in sorted(read_tree(graph).items()):
            entry=locked[name,version]; origin=entry.get('source')
            if origin is None:
                if name not in PRODUCTS and name!='from_variants':raise ValueError('Unexpected local package')
            elif origin!=REGISTRY or not re.fullmatch('[a-f0-9]{64}',entry.get('checksum','')):raise ValueError('Unverified registry source type')
            rows.append({'name':name,'version':version,'declared_license':license_expression,'registry_sha256':entry.get('checksum')})
        # Compare *actual* selected rows to independent existing exact ordinary package
        # identity/license/checksum expectation, with only first-party version rekeys.
        # Never pass actual .1 bytes to known_lock_pair or emit projected rows.
        require_package_rows(project_v021_rows(rows),gateway=True)
        query(root,graph,args,'{p}|{l}|{f}')
        focus=require_ux_focus_features(graph)
        legacy={}
        for portable in (False,True):
            args=['-p','relayhush-desktop','-p','relayhush-server','-p','relayhush-updater','--no-default-features']
            if portable:args+=['--features','relayhush-desktop/portable-provenance']
            query(root,graph,args,'{p}|{l}')
            legacy['portable' if portable else 'text']=require_legacy_chrono_absent(graph,portable=portable)
        archives=[archive_facts(row) for row in rows if row['registry_sha256'] is not None]
    if validate_checkout(root)!=raw or subprocess.check_output(['git','-C',str(root),'rev-parse','HEAD'],text=True).strip()!=revision:
        raise ValueError('Source selection changed during actual query')
    report={'schema':1,'kind':'ordinary-gpui-v021-windows-source-graph','scope':'Actual stock Windows Cargo source only; named archive notice digests not a completeness or distribution approval',
        'version':'0.2.1','source_revision':revision,'lock_sha256':sha(raw),'workspace_manifest_sha256':V021_MANIFEST,
        'target':TARGET,'cargo':'1.101.0','features':['stable-client'],'packages':rows,'observed_focus_features':focus,
        'legacy_no_chrono_rows':legacy,'archive_notice_facts':archives,'release_clearance':False}
    with store.open('x',encoding='utf-8') as out:out.write(json.dumps(report,indent=2,sort_keys=True,ensure_ascii=True)+'\n')
    print(f'GPUI_V021_ORDINARY_WINDOWS_SOURCE_GRAPH {len(rows)} exact actual package rows; source only; release clearance false')

def main():
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='command',required=True)
    prefix=sub.add_parser('prefix');prefix.add_argument('--root',type=Path,required=True)
    r=sub.add_parser('record');r.add_argument('--root',type=Path,required=True);r.add_argument('--output',type=Path,required=True)
    a=p.parse_args();root=a.root.resolve()
    if a.command=='prefix':print(source_prefix(committed(root,'Cargo.toml',uniform_crlf=True)))
    else:record(root,a.output)
if __name__=='__main__':main()
