#!/usr/bin/env python3
"""Independent exact-source audit of the two participant-gain path-patched crates.
Reads actual private stage and canonical source only; never invokes staging/build/network.
"""
import hashlib,json,os,re,subprocess,tarfile,tomllib
from pathlib import Path,PurePosixPath

PINNED={
 'libwebrtc':('0.5.2','d5b5ed20500bf16a6b0574153de34bc487f5c50a54a0d8ac84d44c7e8a8f4cea'),
 'webrtc-sys':('0.4.2','1b84005da1a0089470a5f3ff18b99ac1166f8feee5bd5d6e802059697befba09'),
}
REV='3e9c6ef26537d11623a56729ffb56f42cccfe2a0'
LEGAL={'LICENSE':'c71d239df91726fc519c6eb72d318ec65820627232b2f796219e87dcf35d0ab4','NOTICE':'6d0f7c5e0deb284362296c5da110dd353831da2e67ca77cb5abc051b951b0fac'}
MARKER='media/.relayhush-participant-gain'
MARKER_BYTES=b'reviewed-pinned-remote-gain-v1\n'
PATCH='tools/participant-gain/patch-manifest.json'
REVIEWED_PATCH_SHA='cfbde7098b03ef483467878e16f1bacd135df0b30fc694be4e483b4334a4d84c'
PATCH_FILES={'webrtc-sys':{'include/livekit/audio_track.h','src/audio_track.cpp','src/audio_track.rs'},'libwebrtc':{'src/native/audio_track.rs','src/audio_track.rs'}}
HISTORIC_DIAGNOSTIC_PATCH_SHA='59f05896b1302bf6c3bfcf738a2aa649cc5e32349577f88a0d6e0aef499f3fa2'
DIAGNOSTIC_PATCH_SHA='1d18b36ee43ac75afec0105beb5c368fc09c1f1062c184c0ea2c04b78edad7da'
DIAGNOSTIC_FILES={'webrtc-sys':{'include/livekit/peer_connection_factory.h','src/peer_connection_factory.rs','src/peer_connection_factory.cpp'},'libwebrtc':{'src/peer_connection_factory.rs'}}

def patch_files(digest):
    require(digest in (REVIEWED_PATCH_SHA,HISTORIC_DIAGNOSTIC_PATCH_SHA,DIAGNOSTIC_PATCH_SHA),'reviewed patch manifest bytes differ')
    return {name:files|(DIAGNOSTIC_FILES[name] if digest in (HISTORIC_DIAGNOSTIC_PATCH_SHA,DIAGNOSTIC_PATCH_SHA) else set()) for name,files in PATCH_FILES.items()}

def reviewed_edit(name,before,replacement):
    return (b'Relayhush' in replacement or
            (name=='src/audio_track.cpp' and before==b'#include <algorithm>') or
            (name=='src/peer_connection_factory.cpp' and (
                (before==b'#include <memory>' and replacement==b'#include <memory>\n#include <atomic>') or
                (before.startswith(b'  if (peer_factory_.get() == nullptr)') and b'options.network_ignore_mask = 0;' in replacement and b'Keep default DTLS/SRTP security' in replacement))))


def require(c,msg):
    if not c:raise ValueError(msg)

def sha(raw):return hashlib.sha256(raw).hexdigest()
def canonical(rows):return sha(json.dumps(rows,sort_keys=True,separators=(',',':')).encode())
def blob(raw):return hashlib.sha1(f'blob {len(raw)}\0'.encode()+raw).hexdigest()
def pairs(items):
    out={}
    for key,value in items:
        require(key not in out,'duplicate stage provenance field: '+key);out[key]=value
    return out

def read_json(raw):return json.loads(raw,object_pairs_hook=pairs)

def relative(text):
    p=PurePosixPath(text);require(bool(p.parts) and not p.is_absolute() and p.as_posix()==text and '\\' not in text and ':' not in text and '..' not in p.parts and all(ch not in text for ch in '\r\n\x00'),'unsafe internal stage path')
    require(not any(x.endswith((' ','.')) or re.fullmatch(r'(?i)(?:CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\..*)?',x) for x in p.parts),'unsafe Windows internal stage path');return p

def path(root,name):
    p=relative(name);root=root.resolve();result=root
    for part in p.parts:
        result=result/part;require(not result.is_symlink() and not getattr(result,'is_junction',lambda:False)(),'linked internal stage path: '+name)
    require(result.is_file() and result.resolve().is_relative_to(root),'missing/nonregular internal stage file: '+name);return result

def inventory(root):
    require(root.is_dir() and not root.is_symlink() and not getattr(root,'is_junction',lambda:False)(),'invalid source tree root')
    rows={};fold=set()
    for p in root.rglob('*'):
        name=p.relative_to(root).as_posix();relative(name);require(name.casefold() not in fold,'case-colliding source stage entry');fold.add(name.casefold())
        require(not p.is_symlink() and not getattr(p,'is_junction',lambda:False)(),'linked source stage entry: '+name)
        if p.is_file():rows[name]=sha(p.read_bytes())
        else:require(p.is_dir(),'nonregular source stage entry: '+name)
    return rows

def source_identity(source):
    head=subprocess.check_output(['git','-C',str(source),'rev-parse','HEAD'],text=True).strip();require(re.fullmatch(r'[a-f0-9]{40}',head),'invalid frozen source commit')
    require(not subprocess.check_output(['git','-C',str(source),'status','--porcelain','--untracked-files=normal'],text=True).strip(),'canonical source checkout not clean')
    raw=subprocess.check_output(['git','-C',str(source),'ls-tree','-r','-z',head,'--','crates','Cargo.toml','Cargo.lock',PATCH]);rows={}
    for record in raw.split(b'\0'):
        if not record:continue
        meta,name=record.split(b'\t',1);mode,kind,oid=meta.decode('ascii').split();name=name.decode('utf-8');require(kind=='blob' and mode in ('100644','100755'),'unreviewed canonical source file kind: '+name)
        raw_file=path(source,name).read_bytes();require(blob(raw_file)==oid,'canonical source checkout bytes differ from Git object (disable autocrlf in runner): '+name);rows[name]=sha(raw_file)
    crate_rows={name.removeprefix('crates/'):digest for name,digest in rows.items() if name.startswith('crates/')}
    require(crate_rows==inventory(source/'crates'),'canonical crate source inventory differs from tracked source');return head,rows,crate_rows

def archive_bytes(archive,slug,checksum):
    require(sha(archive.read_bytes())==checksum,'exact original registry archive checksum mismatch: '+slug)
    with tarfile.open(archive,mode='r:gz') as f:
        rows={};names=set();fold=set();total=0
        for m in f.getmembers():
            p=PurePosixPath(m.name);require(p.parts and p.parts[0]==slug and p.as_posix()==m.name and not p.is_absolute(),'unsafe original archive root')
            name='/'.join(p.parts[1:]);require(name not in names and name.casefold() not in fold,'duplicate archive member');names.add(name);fold.add(name.casefold())
            if m.isdir():continue
            relative(name);require(m.isfile() and m.size<=8*1024*1024,'unexpected original archive type or size');total+=m.size;require(total<=16*1024*1024 and len(names)<=1500,'original archive exceeds reviewed bounds');raw=f.extractfile(m).read();require(len(raw)==m.size,'original member truncated');rows[name]=raw
    return rows

def verify_stage(source,project,provenance):
    source=source.resolve();project=project.resolve();provenance=provenance.resolve();stage=project.parent
    require(project.name=='source' and provenance==stage/'stage-prov.json' and not stage.is_relative_to(source),'not the exact separate staged source root')
    require({p.name for p in project.iterdir()}=={'Cargo.toml','Cargo.lock','crates','patched-upstream'},'unexpected staged Cargo root entry (target/compiler cache must be external)')
    head,source_rows,crates=source_identity(source);doc=read_json(provenance.read_bytes());require(set(doc)=={'schema','source_commit','source_manifest_hashes','staged_manifest_hashes','patch_manifest_sha256','source_crates_inventory','staged_crates_inventory','inherited_legal','path_packages'} and doc['schema']==1 and doc['source_commit']==head,'source-stage provenance identity/schema mismatch')
    require(doc['source_manifest_hashes']=={n:source_rows[n] for n in ('Cargo.toml','Cargo.lock')} and doc['source_crates_inventory']==crates,'source stage self-reported origin differs from independently checked Git source')
    expected_crates={**crates,MARKER:sha(MARKER_BYTES)};require(MARKER not in crates and inventory(project/'crates')==expected_crates==doc['staged_crates_inventory'],'staged first-party source/marker differs from exact clean source')
    spec_raw=path(source,PATCH).read_bytes();require(sha(spec_raw) in (REVIEWED_PATCH_SHA,HISTORIC_DIAGNOSTIC_PATCH_SHA,DIAGNOSTIC_PATCH_SHA) and sha(spec_raw)==doc['patch_manifest_sha256'] and sha(spec_raw)==source_rows[PATCH],'reviewed patch manifest bytes differ')
    spec=read_json(spec_raw);require(spec['schema']==1 and spec['upstream_webrtc_commit']=='a6e44487fb2a1bf9d6e741fe25cb21d21d478215' and set(x['name'] for x in spec['archives'])==set(PINNED) and len(spec['archives'])==2,'unknown source archive/patch scope')
    provided={r['name']:r for r in doc['path_packages']};require(set(provided)==set(PINNED) and len(doc['path_packages'])==2,'unknown/duplicate path patched package')
    expected_dirs={name+'-'+v for name,(v,h) in PINNED.items()};require({p.name for p in (project/'patched-upstream').iterdir()}==expected_dirs,'extra patched source root')
    require({p.name for p in (stage/'original-archives').iterdir()}=={name+'.crate' for name in expected_dirs},'extra original archive root')
    result={}
    cargo=path(source,'Cargo.toml').read_text(encoding='utf-8');lock=path(source,'Cargo.lock').read_text(encoding='utf-8')
    require(cargo.count('[workspace]\n')==1 and cargo.count('[patch.crates-io]')==1,'unsupported canonical Cargo manifest staging anchors')
    cargo=cargo.replace('[workspace]\n','[workspace]\nexclude = ["patched-upstream/libwebrtc-0.5.2", "patched-upstream/webrtc-sys-0.4.2"]\n',1)
    for item in spec['archives']:
        name=item['name'];v,h=PINNED[name];slug=name+'-'+v;row=provided[name];path_name='patched-upstream/'+slug;archive_name='original-archives/'+slug+'.crate'
        require(item['version']==v and item['archive_sha256']==h and item['license']=='Apache-2.0' and item['url']==f'https://static.crates.io/crates/{name}/{slug}.crate','unexpected original upstream registry identity')
        require(row['name']==name and row['version']==v and row['archive_sha256']==h and row['path']==path_name and row['archive_path']==archive_name,'stage package metadata differs')
        raw=archive_bytes(path(stage,archive_name),slug,h);original={n:sha(b) for n,b in raw.items()};after=dict(raw);patches=item['patches'];require(set(p['path'] for p in patches)==patch_files(sha(spec_raw))[name] and len(patches)==len(patch_files(sha(spec_raw))[name]),'reviewed participant gain exact file-set changed')
        for p in patches:
            name_path=p['path'];data=raw[name_path];require(sha(data)==p['before_sha256'],'original exact patch preimage differs: '+name_path)
            for edit in p['replacements']:
                before=edit['from'].encode();replacement=edit['to'].encode();require(data.count(before)==1 and reviewed_edit(name_path,before,replacement),'patch anchor/marked modified-file attribution differs');data=data.replace(before,replacement)
            require(sha(data)==p['after_sha256'] and b'Relayhush' in data,'exact patch postimage/modified-file notice differs');after[name_path]=data
        modified={n:sha(b) for n,b in after.items()};legal={n:sha(b) for n,b in raw.items() if PurePosixPath(n).name.upper().startswith(('LICENSE','NOTICE','COPYING','PATENTS'))}
        require(row['original_files']==original and row['patched_files']==modified and row['legal_files']==legal and row['changed_files']==[{k:v for k,v in p.items() if k!='replacements'} for p in patches],'self-reported patched-source inventory differs from reconstruction')
        require(inventory(project/path_name)==modified,'actual staged upstream files differ from independently reconstructed exact source')
        vcs=read_json(raw['.cargo_vcs_info.json']);manifest=tomllib.loads(raw['Cargo.toml'].decode())['package'];require(vcs['git']['sha1']==REV and manifest['name']==name and manifest['version']==v and manifest['license']=='Apache-2.0','original upstream manifest/VCS license declaration mismatch')
        result[name]={'name':name,'version':v,'source':'patched-registry-source','original_source':'registry+https://github.com/rust-lang/crates.io-index','checksum':h,'license':manifest['license'],'repository':manifest['repository'],'vcs':vcs,'path':path_name,'original_files_sha256':canonical(original),'patched_files_sha256':canonical(modified),'changed_files':row['changed_files'],'patch_manifest_sha256':sha(spec_raw),'archive_notices':legal}
        require(not re.search(r'^'+re.escape(name)+r'\s*=',cargo,re.M),'unexpected original Cargo patch already exists');cargo=cargo.replace('[patch.crates-io]\n','[patch.crates-io]\n'+name+' = {path="'+path_name+'"}\n',1)
        old=f'name = "{name}"\nversion = "{v}"\nsource = "registry+https://github.com/rust-lang/crates.io-index"\nchecksum = "{h}"\n';require(lock.count(old)==1,'original Cargo.lock registry provenance mismatch');lock=lock.replace(old,f'name = "{name}"\nversion = "{v}"\n')
    expected_manifests={'Cargo.toml':sha(cargo.encode()),'Cargo.lock':sha(lock.encode())};require(doc['staged_manifest_hashes']==expected_manifests and all(sha(path(project,n).read_bytes())==h for n,h in expected_manifests.items()),'staged Cargo manifests contain unexpected changes')
    expected_legal=[]
    for name,h in LEGAL.items():
        relative_path='inherited-legal/'+name;original=path(source,'tools/native-notices/notice-sources/livekit/rust-sdks/'+REV+'/'+name);require(sha(original.read_bytes())==h and path(stage,relative_path).read_bytes()==original.read_bytes(),'exact original LiveKit inherited legal bytes differ');expected_legal.append({'name':name,'revision':REV,'url':f'https://raw.githubusercontent.com/livekit/rust-sdks/{REV}/{name}','sha256':h,'path':relative_path})
    require(doc['inherited_legal']==expected_legal,'staged inherited legal inventory differs');require({p.name for p in (stage/'inherited-legal').iterdir()}==set(LEGAL),'extra inherited legal file')
    return {'source_commit':head,'staged_manifest_hashes':expected_manifests,'stage_provenance_sha256':sha(provenance.read_bytes()),'patch_manifest_sha256':sha(spec_raw),'packages':result,'stage':stage}
