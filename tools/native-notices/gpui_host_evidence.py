#!/usr/bin/env python3
"""Windows host Cargo evidence only. No source path, executable, library or SDK is included."""
import argparse
import hashlib
import json
from pathlib import Path
import platform
import re
import subprocess
import sys
import tempfile
import tomllib

from gpui_source_delta import read_tree

TARGET='x86_64-pc-windows-msvc'

def record(root,store):
    if sys.platform!='win32' or platform.machine().lower() not in ('amd64','x86_64'):
        raise ValueError('ordinary Windows x64 host required')
    cargo=subprocess.check_output(['cargo','-Vv'],text=True,encoding='utf-8')
    version=re.search(r'^cargo (1\.101\.0)\b',cargo)
    if not version or f'host: {TARGET}' not in cargo.splitlines():
        raise ValueError('expected pinned cargo on an actual Windows MSVC host')
    git=subprocess.check_output(['git','-C',str(root),'rev-parse','HEAD'],text=True).strip()
    if not re.fullmatch('[a-f0-9]{40}',git):raise ValueError('source revision required')
    lock=root/'Cargo.lock'
    committed=subprocess.check_output(['git','-C',str(root),'show','HEAD:Cargo.lock'])
    if lock.read_bytes()!=committed:raise ValueError('working Cargo.lock differs from committed bytes')
    packages=tomllib.loads(committed.decode('utf-8'))['package']
    locked={(x['name'],x['version']):x for x in packages}
    with tempfile.TemporaryDirectory() as d:
        graph=Path(d)/'graph.txt'
        with graph.open('wb') as f:
            subprocess.run(['cargo','tree','--color','never','--locked','-p','relayhush-desktop','--features','stable-client','--target',TARGET,'--edges','normal,build','--prefix','none','--format','{p}|{l}'],cwd=root,stdout=f,check=True)
        facts=read_tree(graph)
    rows=[]
    for (name,ver),lic in sorted(facts.items()):
        r=locked[name,ver];origin=r.get('source')
        if origin is None:
            if not name.startswith('relayhush-') and name!='from_variants':raise ValueError('unrecognized project-local dependency')
        elif origin!='registry+https://github.com/rust-lang/crates.io-index' or not re.fullmatch('[0-9a-f]{64}',r.get('checksum','')):
            raise ValueError('unverified source type')
        rows.append({'name':name,'version':ver,'declared_license':lic,'registry_sha256':r.get('checksum')})
    required={'gpui','gpui_platform_windows','gpui_renderer_d3d11'}
    if not required<={r['name'] for r in rows}:raise ValueError('expected GPUI D3D11 project graph')
    report={'schema':1,'scope':'Actual Windows x64 host, Cargo normal + build dependency graph; not a linked PE, native SDK or redistribution approval',
            'features':['stable-client'],'target':TARGET,'cargo':version[1],'source_revision':git,'lock_sha256':hashlib.sha256(lock.read_bytes()).hexdigest(),'packages':rows}
    store.write_text(json.dumps(report,indent=2,ensure_ascii=True,sort_keys=True)+'\n',encoding='utf-8')
    print(f"GPUI_WINDOWS_SOURCE_GRAPH {len(rows)} exact packages; only nonbinary manifest data; no release clearance")

if __name__=='__main__':
    a=argparse.ArgumentParser(description=__doc__);a.add_argument('--root',type=Path,required=True);a.add_argument('--output',type=Path,required=True);v=a.parse_args();record(v.root.resolve(),v.output)
