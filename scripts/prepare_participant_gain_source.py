#!/usr/bin/env python3
"""Stage exact reviewed upstream crate archives and transparent gain bridge in a fresh source copy.
No mutation of caller checkout, Cargo registry or precompiled native SDK; no binary distribution.
"""
from __future__ import annotations
import argparse, hashlib, io, json, re, shutil, subprocess, tarfile, urllib.request
from pathlib import Path, PurePosixPath


def digest(raw): return hashlib.sha256(raw).hexdigest()
def file_hash(path): return digest(path.read_bytes())
def require(value, label):
    if not value: raise ValueError(label)

def inventory(root):
    records={}
    for p in sorted(root.rglob('*')):
        require(not p.is_symlink(), 'nonregular stage entry')
        if p.is_file(): records[p.relative_to(root).as_posix()]=file_hash(p)
        else: require(p.is_dir(), 'nonregular stage entry')
    return records

def apply_archive(raw, spec, target):
    require(digest(raw)==spec['archive_sha256'], 'upstream archive SHA mismatch')
    slug=spec['name']+'-'+spec['version'];target.mkdir()
    seen=set();total=0
    with tarfile.open(fileobj=io.BytesIO(raw),mode='r:gz') as archive:
        for item in archive.getmembers():
            parts=PurePosixPath(item.name).parts
            require(parts and parts[0]==slug and all(x not in ('','.','..') for x in parts) and not any('\\' in x or ':' in x for x in parts), 'archive path invalid')
            rel='/'.join(parts[1:]);require(rel not in seen,'duplicate archive path');seen.add(rel)
            if item.isdir():
                (target/rel).mkdir(parents=True,exist_ok=True);continue
            require(item.isfile() and rel and item.size<=8*1024*1024,'unexpected archive entry')
            total+=item.size;require(total<=16*1024*1024 and len(seen)<=1500,'archive exceeds bounds')
            dest=target/rel;dest.parent.mkdir(parents=True,exist_ok=True)
            content=archive.extractfile(item).read();require(len(content)==item.size,'archive truncated');dest.write_bytes(content)
    before=inventory(target)
    for patch in spec['patches']:
        dest=target/patch['path'];data=dest.read_bytes();require(digest(data)==patch['before_sha256'],'patch preimage mismatch')
        for edit in patch['replacements']:
            old,new=edit['from'].encode(),edit['to'].encode();require(data.count(old)==1,'patch anchor mismatch');data=data.replace(old,new)
        require(digest(data)==patch['after_sha256'],'patch result mismatch');dest.write_bytes(data)
    after=inventory(target);require(set(before)==set(after),'patch changed file set')
    require({p for p in before if before[p]!=after[p]}=={p['path'] for p in spec['patches']},'unexpected patch edit')
    licenses={p:h for p,h in before.items() if Path(p).name.upper().startswith(('LICENSE','NOTICE','COPYING','PATENTS'))}
    return {'name':spec['name'],'version':spec['version'],'archive_sha256':digest(raw),'path':'patched-upstream/'+slug,'original_files':before,'patched_files':after,'legal_files':licenses,'changed_files':[{k:v for k,v in p.items() if k!='replacements'} for p in spec['patches']]}

def stage_source(source, stage, sources, archive_dir, manifest):
    source=source.resolve();stage=stage.resolve();require(source!=stage and not stage.exists() and source not in stage.parents,'stage must be a fresh separate root')
    require(re.fullmatch(r'[0-9a-f]{40}',sources) is not None,'frozen source commit required')
    if (source/'.git').exists():
        require(subprocess.check_output(['git','-C',str(source),'rev-parse','HEAD'],text=True).strip()==sources,'source commit mismatch')
        require(not subprocess.check_output(['git','-C',str(source),'status','--porcelain','--untracked-files=normal'],text=True).strip(),'source checkout is not clean')
    spec=json.loads(manifest.read_text());require(spec['schema']==1 and len(spec['archives'])==2,'manifest schema')
    stage.mkdir(parents=True);repo=stage/'source';repo.mkdir();archives=stage/'original-archives';archives.mkdir();patched=repo/'patched-upstream';patched.mkdir()
    originals={}
    for name in ('Cargo.toml','Cargo.lock'):
        path=source/name;require(path.is_file() and not path.is_symlink(),'source manifest unavailable');shutil.copyfile(path,repo/name);originals[name]=file_hash(path)
    # Workspace source only; reject links and avoid copying target/.git or credentials.
    for name in ('crates',):
        inventory(source/name);shutil.copytree(source/name,repo/name)
    source_files=inventory(repo/'crates')
    records=[]
    for archive in spec['archives']:
        slug=archive['name']+'-'+archive['version'];file=archives/(slug+'.crate')
        if archive_dir:
            raw=(archive_dir/(slug+'.crate')).read_bytes()
        else:
            with urllib.request.urlopen(archive['url'],timeout=60) as response:
                raw=response.read(12*1024*1024+1)
        require(len(raw)<=12*1024*1024,'archive download bound');file.write_bytes(raw)
        record=apply_archive(raw,archive,patched/slug);record['archive_path']='original-archives/'+file.name;records.append(record)
    cargo=repo/'Cargo.toml';text=cargo.read_text();require(text.count('[workspace]')==1 and text.count('[patch.crates-io]')==1,'workspace patch anchors')
    text=text.replace('[workspace]\n','[workspace]\nexclude = ["patched-upstream/libwebrtc-0.5.2", "patched-upstream/webrtc-sys-0.4.2"]\n',1)
    for rec in records:
        require(re.search(r'^'+re.escape(rec['name'])+r'\s*=',text,re.M) is None,'conflicting upstream patch')
        text=text.replace('[patch.crates-io]\n',f'[patch.crates-io]\n{rec["name"]} = {{path="{rec["path"]}"}}\n',1)
    cargo.write_text(text,newline='\n')
    lock=repo/'Cargo.lock';text=lock.read_text()
    for rec in records:
        old=f'name = "{rec["name"]}"\nversion = "{rec["version"]}"\nsource = "registry+https://github.com/rust-lang/crates.io-index"\nchecksum = "{rec["archive_sha256"]}"\n'
        require(text.count(old)==1,'lock provenance mismatch');text=text.replace(old,f'name = "{rec["name"]}"\nversion = "{rec["version"]}"\n')
    lock.write_text(text,newline='\n')
    mark=repo/'crates/media/.relayhush-participant-gain';mark.write_text('reviewed-pinned-remote-gain-v1\n',newline='\n')
    legal=stage/'inherited-legal';legal.mkdir();inherited=[]
    pinned='3e9c6ef26537d11623a56729ffb56f42cccfe2a0'
    for name,expected in [('LICENSE','c71d239df91726fc519c6eb72d318ec65820627232b2f796219e87dcf35d0ab4'),('NOTICE','6d0f7c5e0deb284362296c5da110dd353831da2e67ca77cb5abc051b951b0fac')]:
        original=source/'tools/native-notices/notice-sources/livekit/rust-sdks'/pinned/name;require(file_hash(original)==expected,'inherited legal snapshot mismatch');shutil.copyfile(original,legal/name);inherited.append({'name':name,'revision':pinned,'url':f'https://raw.githubusercontent.com/livekit/rust-sdks/{pinned}/{name}','sha256':expected,'path':'inherited-legal/'+name})
    provenance={'schema':1,'inherited_legal':inherited,'source_commit':sources,'source_manifest_hashes':originals,'staged_manifest_hashes':{n:file_hash(repo/n) for n in originals},'patch_manifest_sha256':file_hash(manifest),'source_crates_inventory':source_files,'staged_crates_inventory':inventory(repo/'crates'),'path_packages':records}
    (stage/'stage-prov.json').write_text(json.dumps(provenance,indent=2,sort_keys=True)+'\n',newline='\n')
    return repo

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--source',type=Path,required=True);p.add_argument('--stage',type=Path,required=True);p.add_argument('--source-commit',required=True);p.add_argument('--archive-dir',type=Path);args=p.parse_args()
    manifest=Path(__file__).resolve().parents[1]/'tools/participant-gain/patch-manifest.json'
    stage_source(args.source,args.stage,args.source_commit,args.archive_dir,manifest);print('PARTICIPANT_GAIN_STAGED (exact two source archives and path lock, no SDK binaries)')
if __name__=='__main__': main()
