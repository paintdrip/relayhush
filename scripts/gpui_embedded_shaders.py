#!/usr/bin/env python3
"""Prove exact renderer build outputs occur in mapped readonly bytes of this PE. Never exports either."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
import sys

NAMES={x+'_'+stage+'.cso' for x in ('quad','opaque_quad','shadow','path_tile','underline','monochrome_sprite','subpixel_sprite','polychrome_sprite') for stage in ('vs','ps')}
def require(ok,why):
    if not ok:raise ValueError(why)
def mapped_readonly(pe):
    require(len(pe)>=512 and pe[:2]==b'MZ','bounded x64 PE required')
    h=struct.unpack_from('<I',pe,60)[0]
    require(64<=h<=len(pe)-28 and pe[h:h+4]==b'PE\x00\x00','bounded x64 PE required')
    machine,n=struct.unpack_from('<HH',pe,h+4);optional=struct.unpack_from('<H',pe,h+20)[0]
    require(machine==0x8664 and 0<n<=96 and optional>=112 and struct.unpack_from('<H',pe,h+24)[0]==0x20b,'x64 PE32+ required')
    begin=h+24+optional
    require(begin+40*n<=len(pe),'invalid section table')
    bins=[]
    for i in range(n):
        pos=begin+40*i
        name=pe[pos:pos+8].rstrip(b'\x00');virtual=struct.unpack_from('<I',pe,pos+8)[0]
        size,start=struct.unpack_from('<II',pe,pos+16);flags=struct.unpack_from('<I',pe,pos+36)[0]
        if name!=b'.rdata':continue
        require(flags&0x40000040==0x40000040 and not flags&0xa0000000,'expected initialized readonly .rdata')
        require(virtual>0 and size>0 and start>=begin+40*n and start+size<=len(pe),'invalid mapped readonly range')
        bins.append(pe[start:start+min(virtual,size)])
    require(len(bins)==1,'one mapped readonly .rdata required')
    return bins[0]
def dxbc(obj):
    if not (36<=len(obj)<=4_000_000 and obj[:4]==b'DXBC'):return False
    version,length,count=struct.unpack_from('<III',obj,20)
    if version!=1 or length!=len(obj) or not 1<=count<=128 or 32+4*count>length:return False
    for i in range(count):
        off=struct.unpack_from('<I',obj,32+4*i)[0]
        if off<32+4*count or off+8>length or off+8+struct.unpack_from('<I',obj,off+4)[0]>length:return False
    return True
def exact_object_groups(rows,profile):
    require(profile in {'debug','release'},'exact shader compiler profile required')
    require(isinstance(rows,list) and len(rows)==16 and all(isinstance(row,dict) for row in rows) and
            {row.get('source_object') for row in rows}==NAMES,
            '16 expected named DXBC objects required')
    groups={}
    for row in rows:
        require(set(row)=={'source_object','size','sha256'} and type(row['size']) is int and
                36<=row['size']<=4_000_000 and isinstance(row['sha256'],str) and re.fullmatch(r'[a-f0-9]{64}',row['sha256']),
                'named DXBC object identity required')
        groups.setdefault(row['sha256'],[]).append(row['source_object'])
    duplicates=sorted(sorted(names) for names in groups.values() if len(names)>1)
    if profile=='debug':
        require(len(groups)==16,'16 distinct actual renderer objects required for debug')
    else:
        # Optimized same-stage entry points can legitimately produce identical
        # DXBC bytes. Never merge across vertex/fragment stages. The separate
        # pinned FXC /O3 reconstruction must independently match every name,
        # exact size/hash, and this entire equivalence partition before rights.
        require(len(groups)>=2 and all(len({name.rsplit('_',1)[1] for name in names})==1 for names in duplicates),
                'release shader equivalence crosses compiler stages')
    return len(groups),duplicates


def verify(pe,objects,profile='debug'):
    require(set(objects)==NAMES,'16 expected DXBC names required')
    area=mapped_readonly(pe);rows=[]
    for name,obj in sorted(objects.items()):
        require(dxbc(obj),'invalid DXBC source: '+name)
        require(area.find(obj)>=0,'exact build output missing from mapped readonly data: '+name)
        rows.append({'source_object':name,'size':len(obj),'sha256':hashlib.sha256(obj).hexdigest()})
    unique,duplicates=exact_object_groups(rows,profile)
    return {'schema':1,'scope':'All 16 named GPUI shader bytes in this PE mapped .rdata; release equivalence requires independent exact reproduction; not rights clearance',
            'executable_size':len(pe),'executable_sha256':hashlib.sha256(pe).hexdigest(),
            'profile':profile,'unique_objects':unique,'duplicate_groups':duplicates,'objects':rows}
def observe(target,exe):
    target=target.resolve(strict=True);exe=exe.resolve(strict=True)
    require(exe.is_relative_to(target) and exe.name=='relayhush-desktop.exe' and
            exe.parent.name in {'debug','release'} and exe.stat().st_size<=500_000_000,'exact private desktop target/profile required')
    candidates=set()
    for path in target.rglob('quad_vs.cso'):
        rel=path.relative_to(target)
        if path.parent.name=='out' and any(re.fullmatch(r'gpui_renderer_d3d11(?:-[0-9a-f]{7,64})?',part) for part in rel.parts):
            require(path.resolve()==path and not path.is_symlink(),'unexpected shader source redirection');candidates.add(path.parent)
    require(len(candidates)==1,'one exact renderer Cargo build directory required')
    src=candidates.pop();objects={}
    for path in src.glob('*.cso'):
        require(path.resolve()==path and path.is_file() and not path.is_symlink() and path.stat().st_size<=4_000_000,'unexpected shader source')
        objects[path.name]=path.read_bytes()
    return verify(exe.read_bytes(),objects,exe.parent.name)
def bind_receipt(stored,observed,held):
    require(stored==observed and
            held=={'size':observed['executable_size'],'sha256':observed['executable_sha256']},'shader evidence differs from the original build outputs or held PE')
    unique,duplicates=exact_object_groups(observed['objects'],observed['profile'])
    require((unique,duplicates)==(observed['unique_objects'],observed['duplicate_groups']),
            'shader named-object equivalence differs from actual receipt')
def recheck(target,exe,stored,held):
    require(sys.platform=='win32','recheck on the actual native Windows host required')
    observed=observe(target,exe);bind_receipt(stored,observed,held)
    return observed
def record(target,exe,dest):
    require(sys.platform=='win32' and not dest.exists(),'fresh Windows diagnostic report only')
    receipt=observe(target,exe)
    with dest.open('x',encoding='utf-8',newline='\n') as f:f.write(json.dumps(receipt,sort_keys=True,indent=2)+'\n')
    print(f"GPUI_EXACT_PE_SHADER_BYTES verified={len(receipt['objects'])} unique={receipt['unique_objects']} profile={receipt['profile']} exe_sha256={receipt['executable_sha256']}; hashes only, no binary or standalone approval")
    print('GPUI_SHADER_NAMED_EQUIVALENCE '+json.dumps({'profile':receipt['profile'],'unique_objects':receipt['unique_objects'],'duplicate_groups':receipt['duplicate_groups']},sort_keys=True),flush=True)
if __name__=='__main__':
    a=argparse.ArgumentParser(description=__doc__);a.add_argument('--target',type=Path,required=True);a.add_argument('--exe',type=Path,required=True);a.add_argument('--report',type=Path,required=True)
    a.add_argument('--check-existing-sha256');a.add_argument('--check-existing-size',type=int)
    o=a.parse_args()
    if o.check_existing_sha256 is not None or o.check_existing_size is not None:
        require(o.check_existing_sha256 is not None and re.fullmatch(r'[0-9a-f]{64}',o.check_existing_sha256) and
                type(o.check_existing_size) is int and o.check_existing_size>0,'both original held executable records required')
        def unique(rows):
            d=dict(rows);require(len(d)==len(rows),'duplicate field in shader receipt');return d
        require(o.report.is_file() and o.report.resolve()==o.report.absolute() and o.report.stat().st_size<=16384,'bounded original shader receipt required')
        stored=json.loads(o.report.read_bytes(),object_pairs_hook=unique)
        recheck(o.target,o.exe,stored,{'size':o.check_existing_size,'sha256':o.check_existing_sha256})
        print('GPUI_HELD_PE_SHADER_RECHECK named_original_objects=16 unique_byte_streams='+str(stored['unique_objects'])+' exact_original_executable=1 no_binary_or_release')
    else:record(o.target,o.exe,o.report)
