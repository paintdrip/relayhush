#!/usr/bin/env python3
"""Deterministic manifest of a separately reviewed managed text package (not a signer/installer)."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import stat

NAME='managed-package.json'
EXES={'relayhush-desktop.exe','relayhush-server.exe','relayhush-manager.exe'}
REQUIRED=EXES|{'LICENSE','WINDOWS-MANAGED-TEXT-PREVIEW.md','relayhush-desktop.reviewed-dlls.txt','relayhush-server.reviewed-dlls.txt','relayhush-manager.reviewed-dlls.txt','third-party/crate-notice-index.json'}
ROOT_FILES=REQUIRED-{'third-party/crate-notice-index.json'}
FORBIDDEN={'exe','dll','lib','a','so','dylib','sys','ocx','scr','com','msi','msp','bat','cmd','ps1','psm1','vbs','vbe','js','jse','wsf','wsh','jar','py','zip','7z','rar','lnk','url','hta','cpl','reg'}
RESERVED={'CON','PRN','AUX','NUL','CONIN$','CONOUT$','CLOCK$'}

def req(ok,msg):
    if not ok:raise ValueError(msg)

def version_ok(v):return bool(re.fullmatch(r'(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)-alpha\.(?:0|[1-9]\d*)',v)) and len(v)<=64

def normal(p):
    s=p.lstat();return not stat.S_ISLNK(s.st_mode) and not(getattr(s,'st_file_attributes',0)&0x400)

def component_ok(c):
    if not c or len(c)>120 or not c.isascii() or c in {'.','..'} or c.startswith(' ') or c.endswith((' ','.')) or '~' in c or any(ord(x)<32 or ord(x)==127 or x in ':<>"|?*\\' for x in c):return False
    stem=c.split('.',1)[0].rstrip(' ').upper();return stem not in RESERVED and not re.fullmatch(r'(?:COM|LPT)[0-9]',stem)

def build_manifest(root,version):
    root=Path(root);req(version_ok(version),'canonical alpha version required');req(root.is_dir() and normal(root),'managed package root must be a regular directory')
    files=[];seen=set();total=0
    for p in sorted(root.rglob('*')):
        req(normal(p),'symbolic link/reparse entry');relative=p.relative_to(root);name=relative.as_posix();req(len(name)<=240 and all(component_ok(c) for c in relative.parts),'unsafe Windows package path')
        canonical=name.casefold();req(canonical not in seen,'case-insensitive package collision');seen.add(canonical)
        if p.is_dir():req(relative.parts[0]=='third-party','unexpected managed package directory');continue
        req(p.is_file(),'nonregular package member')
        if name==NAME:continue
        req(name in ROOT_FILES or relative.parts[0]=='third-party','unexpected managed package file')
        if name not in EXES:req(p.suffix[1:].lower() not in FORBIDDEN and '.so.' not in p.name.lower(),'unexpected executable/native/archive payload')
        size=p.stat().st_size;total+=size;req(size<=128*1024*1024 and total<=192*1024*1024 and len(files)<2048,'managed package bounds')
        with p.open('rb') as f:digest=hashlib.file_digest(f,'sha256').hexdigest()
        files.append({'path':name,'size':size,'sha256':digest})
    req(REQUIRED<={x['path'] for x in files},'missing managed package executables/docs/notices')
    return {'schema':1,'version':version,'flavor':'managed-text-preview','manager_api':1,'files':sorted(files,key=lambda x:x['path'])}

def write_manifest(root,version):
    root=Path(root);p=root/NAME;req(not p.exists() and not p.is_symlink(),'manifest already exists; use fresh package directory');obj=build_manifest(root,version)
    with p.open('x',encoding='utf-8',newline='\n') as f:json.dump(obj,f,ensure_ascii=True,indent=2);f.write('\n')
    return obj

def verify_manifest(root,version):
    root=Path(root);p=root/NAME;req(p.is_file() and normal(p) and p.stat().st_size<=2*1024*1024,'manifest missing or oversized');obj=json.loads(p.read_bytes());req(obj==build_manifest(root,version),'manifest inventory/hash mismatch');return obj

def main():
    p=argparse.ArgumentParser();p.add_argument('root',type=Path);p.add_argument('--version',required=True);p.add_argument('--verify',action='store_true');a=p.parse_args()
    try:
        obj=verify_manifest(a.root,a.version) if a.verify else write_manifest(a.root,a.version)
        print(f'MANAGED_MANIFEST_{"VERIFIED" if a.verify else "WRITTEN"} {len(obj["files"])} files')
    except (ValueError,OSError) as exc:raise SystemExit('MANAGED_MANIFEST_BLOCKED: '+str(exc))
if __name__=='__main__':main()
