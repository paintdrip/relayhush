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

# Original complete 430-row manifest: b328e924cc1cef4db729a6aadad62cc40a2b48a4b397567b369aeae9f2c627e9
# from Windows job 162113136361. Never substitute a count for the row-by-row identity below.
ORIGINAL_LF='1eb9ccd776242c1c6725ad6c012957de1016e7b5a389f0e0aaf35482012812d5'
CURRENT_LF='a61a9a25e0662818924704cbfb445365c0db43b612932eb483e1b2fef3d4d48c'
WINDOWS_ROWS='5602346d59fcf618cde4dfcf8380dffef7fc7df23a2a90f1b98021f94f3ddc8f'

# Desktop explicitly selects the already linked rustls provider. This checks
# the single direct edge only, never rebinds historical binary evidence.
VOICE_TLS_LF='c3b493eddc2d65781bc732766f34496d975f4b0d67d27780a44c71efd428057f'
GATEWAY_LF='383bbc102289303d4c96ccf039965779511d0557fccc1b1fcfb2dda9c4d6f4a8'
# This exact source-only revision adds a first-party core edge and reuses
# already locked axum WebSocket, sha1, tungstenite and ureq dependencies.
# Recover the prior lock bytes before using its historical source record.
GATEWAY_EDGES={
 'axum': ('base64 0.22.1','sha1','tokio-tungstenite'),
 'relayhush-desktop': ('relayhush-core',),
 'relayhush-media': ('relayhush-core',),
 'relayhush-server': ('futures-util','relayhush-core','tokio-tungstenite','ureq'),
}
def project_gateway_lock(raw):
    digest=hashlib.sha256(raw).hexdigest()
    if digest==CURRENT_LF:return raw
    if digest==VOICE_TLS_LF:
        edge=b' "relayhush-updater",\n "rustls",\n'
        if raw.count(edge)!=1:raise ValueError('Direct desktop TLS edge differs')
        raw=raw.replace(edge,b' "relayhush-updater",\n',1)
        digest=hashlib.sha256(raw).hexdigest()
    if digest!=GATEWAY_LF:raise ValueError('Unreviewed gateway workspace/feature lock')
    parts=raw.split(b'[[package]]\n')
    for name,edges in GATEWAY_EDGES.items():
        anchor=f'name = "{name}"\n'.encode()
        matches=[i for i,chunk in enumerate(parts) if chunk.startswith(anchor)]
        if len(matches)!=1:raise ValueError('Gateway exact lock package anchor differs')
        i=matches[0]
        for edge in edges:
            line=f' "{edge}",\n'.encode()
            if parts[i].count(line)!=1:raise ValueError('Gateway exact lock source edge differs')
            parts[i]=parts[i].replace(line,b'',1)
    prior=b'[[package]]\n'.join(parts)
    if hashlib.sha256(prior).hexdigest()!=CURRENT_LF:raise ValueError('Gateway lock preimage differs from prior audited exact lock')
    return prior

def known_lock_pair(raw):
    # The recorded historical report used the old bytes: never rewrite its hashes.
    raw=project_gateway_lock(raw)
    anchor=b'[[package]]\nname = "relayhush-desktop"\nversion = "0.2.0"\ndependencies = [\n'
    edge=anchor+b' "accesskit 0.24.1",\n'
    if raw.count(edge)!=1 or hashlib.sha256(raw).hexdigest()!=CURRENT_LF:
        raise ValueError('Unreviewed current LF lock or direct accessibility source edge')
    old=raw.replace(edge,anchor,1)
    if hashlib.sha256(old).hexdigest()!=ORIGINAL_LF:
        raise ValueError('Historical Windows lock preimage does not match')
    return old

def require_package_rows(rows,*,gateway=False):
    if gateway:
        core=[r for r in rows if r.get('name')=='relayhush-core']
        if core!=[{'name':'relayhush-core','version':'0.2.0','declared_license':'MIT','registry_sha256':None}] or len(rows)!=431:
            raise ValueError('Unreviewed gateway first-party source row')
        rows=[r for r in rows if r.get('name')!='relayhush-core']
    serialized=json.dumps(rows,sort_keys=True,separators=(',',':'),ensure_ascii=True).encode()
    if len(rows)!=430 or hashlib.sha256(serialized).hexdigest()!=WINDOWS_ROWS:
        raise ValueError('Actual Windows package identities, licenses or registry digests differ from the audited source snapshot')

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
    known_lock_pair(committed)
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
    require_package_rows(rows,gateway=hashlib.sha256(committed).hexdigest() in (GATEWAY_LF,VOICE_TLS_LF))
    report={'schema':1,'scope':'Actual Windows x64 host, Cargo normal + build dependency graph; not a linked PE, native SDK or redistribution approval',
            'features':['stable-client'],'target':TARGET,'cargo':version[1],'source_revision':git,'lock_sha256':hashlib.sha256(lock.read_bytes()).hexdigest(),'packages':rows}
    store.write_text(json.dumps(report,indent=2,ensure_ascii=True,sort_keys=True)+'\n',encoding='utf-8')
    print(f"GPUI_WINDOWS_SOURCE_GRAPH {len(rows)} exact packages; only nonbinary manifest data; no release clearance")

if __name__=='__main__':
    a=argparse.ArgumentParser(description=__doc__);a.add_argument('--root',type=Path,required=True);a.add_argument('--output',type=Path,required=True);v=a.parse_args();record(v.root.resolve(),v.output)
