#!/usr/bin/env python3
"""Source inventory only. Never approves notices, linking, media rights, packaging or redistribution."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import tarfile
import tomllib

def read_tree(path):
    result={}
    for line in path.read_text(encoding='utf-8').splitlines():
        if any(ord(c)<32 for c in line):raise ValueError('nonplain graph: use cargo tree --color never')
        p,sep,lic=line.removesuffix(' (*)').partition('|')
        if not sep: raise ValueError('unexpected cargo tree line')
        m=re.fullmatch(r'([A-Za-z0-9_-]+) v([A-Za-z0-9.+-]+)(?: \([^\r\n]*\))?',p)
        if not m: raise ValueError('unexpected crate identity')
        key=m.groups()
        if key in result and result[key]!=lic:raise ValueError('inconsistent SPDX metadata')
        result[key]=lic
    return result

def archive_inventory(cache,name,version,expected):
    archive=cache/(name+'-'+version+'.crate')
    if not archive.is_file() or archive.is_symlink():raise ValueError('missing exact crate '+name)
    with archive.open('rb') as f:
        if hashlib.file_digest(f,'sha256').hexdigest()!=expected:raise ValueError('archive hash mismatch: '+name)
    found=[]
    prefix=name+'-'+version+'/'
    with tarfile.open(archive,mode='r:gz') as tf:
        for member in tf:
            if not member.isfile():continue
            if not member.name.startswith(prefix):raise ValueError('unexpected member path')
            local=member.name[len(prefix):];parts=local.split('/')
            # A tar has POSIX names even on Windows. Do not lose leading slashes,
            # empty/dot components or accept a Windows drive/backslash spelling.
            if any(part in ('','.','..') for part in parts) or any(c in local for c in ('\\',':')):
                raise ValueError('unexpected member path')
            label=parts[-1].upper()
            if not (label.startswith(('LICENSE','LICENCE','COPYING','NOTICE','OFL.')) or label in ('COPYRIGHT','AUTHORS')):continue
            if label.endswith(('.RS','.CPP','.H','.PY','.JS','.TS','.JSON')):continue
            if member.size>4_000_000:raise ValueError('unexpected oversized notice')
            f=tf.extractfile(member)
            if not f:raise ValueError('missing readable notice')
            with f: digest=hashlib.file_digest(f,'sha256').hexdigest()
            found.append({'path':local,'sha256':digest})
    return sorted(found,key=lambda r:r['path'])
def build(graph,old,lock,cache):
    g=read_tree(graph); base=read_tree(old)
    packages=tomllib.loads(lock.read_text(encoding='utf-8'))['package']
    locked={(entry['name'],entry['version']):entry for entry in packages if entry.get('source')=='registry+https://github.com/rust-lang/crates.io-index'}
    added=[]
    for name,version in sorted(set(g)-set(base)):
        rec=locked.get((name,version))
        if not rec or not re.fullmatch('[a-f0-9]{64}',rec.get('checksum','')):raise ValueError('missing registry checksum')
        notices=archive_inventory(cache,name,version,rec['checksum'])
        added.append({'name':name,'version':version,'registry_sha256':rec['checksum'],'spdx_metadata':g[name,version],'packaged_notice_inputs':notices})
    return {'schema':1,'scope':'Linux host; Windows MSVC target; Cargo normal + build dependency source graph; not a linked-binary or license clearance','target':'x86_64-pc-windows-msvc','gpui_packages':len(g),'legacy_packages':len(base),'removed_by_name_version':[list(x) for x in sorted(set(base)-set(g))],'new_registry_sources':added}
if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    for a in ('graph','old','lock','cache','output'):ap.add_argument('--'+a,type=Path,required=True)
    opt=ap.parse_args();data=build(opt.graph,opt.old,opt.lock,opt.cache);opt.output.write_text(json.dumps(data,ensure_ascii=False,indent=2,sort_keys=True)+'\n',encoding='utf-8')
    added=data['new_registry_sources'];print(len(added),'added registry archives verified;',sum(len(x['packaged_notice_inputs']) for x in added),'archived notice inputs;',sum(not x['packaged_notice_inputs'] for x in added),'without a named file. No binary approval.')
