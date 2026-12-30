#!/usr/bin/env python3
"""Prepare a diagnostic Windows member source tree, never the reserved candidate.
Keeps the original two media patches and adds a separately identified GPUI source delta.
No writes to the canonical checkout/Cargo cache and no new binary or artifact export.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import tomllib
import urllib.request

from prepare_participant_gain_source import apply_archive, stage_source, require, file_hash

REG='registry+https://github.com/rust-lang/crates.io-index'
RENDERER_SHA='92c8921628e3982138048a3f759d156040a440ca299c99977a8472e4c311035c'
SEAHASH_SHA='1c107b6f4780854c8b126e228ea8869f4d7b71260f962fefb57b996b8959ba6b'
APACHE='752daf2fb234ca4a1fa372c073fe127f44b7b90fd2529ae44273a64f9d53da7a'
GPUI_COMMIT='531fd5df2f7fb9c6f8406f885c5254dfa5755ba9'
NOTE='# Relayhush: use the Rust standard library for optional clipboard change detection.\n'
PATCHES=(('Cargo.toml','1672046244a5e68570f5d2e66b1b9c641b3860a69fe718188e9fdca5834cb8af',
          '0b75537c1d2b9c1436e39d52789a778d9c811fb220695a832ed79a28ef88ce30',(('[dependencies.seahash]\nversion = "4.1"\n',NOTE),)),
         ('Cargo.toml.orig','4197e2d6d1a82179db22760611d413fa45c1d8707d2f124f92a251dfaff773ab',
          '0c30792df36cdbdc62d976d23fa961b0eb117e7507b40196132569788f0c06de',(('seahash = "4.1"\n',NOTE),)),
         ('src/platform.rs','1ae455fb05dfd1ad82d16a970f365adf59ce425d049cc847e48663755d287cba',
          '95618b40465a1e42554386b258b3b495f5285ab353c307cdd14e84cc38e60a70',
          (('use seahash::SeaHasher;','// Relayhush: our member editor exchanges plain text, not GPUI private metadata.'),
           ('let mut hasher = SeaHasher::new();','let mut hasher = std::hash::DefaultHasher::new();'))))

def one(text,old,new):
    require(text.count(old)==1,'source transformation no longer exact');return text.replace(old,new,1)

def replacement_graph(cargo,lock):
    rows=tomllib.loads(lock)['package'];consumer=[p for p in rows if any(d.split()[0]=='seahash' for d in p.get('dependencies',[]))]
    require(len(consumer)==1 and (consumer[0]['name'],consumer[0]['version'],consumer[0].get('checksum'))==('gpui','0.3.0',RENDERER_SHA),
            'clipboard checksum no longer used only by the exact GPUI version')
    require(not re.search(r'^\s*gpui\s*=',cargo,re.M),'unexpected existing gpui override')
    cargo=one(cargo,'[patch.crates-io]\n','[patch.crates-io]\ngpui = {path="patched-upstream/gpui-0.3.0"}\n')
    cargo=one(cargo,'exclude = ["patched-upstream/libwebrtc-0.5.2", "patched-upstream/webrtc-sys-0.4.2"]',
              'exclude = ["patched-upstream/libwebrtc-0.5.2", "patched-upstream/webrtc-sys-0.4.2", "patched-upstream/gpui-0.3.0"]')
    def origin(name,version,checksum):return f'name = "{name}"\nversion = "{version}"\nsource = "{REG}"\nchecksum = "{checksum}"\n'
    lock=one(lock,origin('gpui','0.3.0',RENDERER_SHA),'name = "gpui"\nversion = "0.3.0"\n')
    lock=one(lock,' "seahash",\n','');lock=one(lock,'[[package]]\n'+origin('seahash','4.1.0',SEAHASH_SHA)+'\n','')
    require(all(p['name']!='seahash' and not any(d.split()[0]=='seahash' for d in p.get('dependencies',[])) for p in tomllib.loads(lock)['package']),
            'unreviewed clipboard library still in package lock');return cargo,lock

def fetch(cache):
    slug='gpui-0.3.0.crate'
    if cache:
        f=cache/slug;require(f.is_file() and not f.is_symlink() and f.stat().st_size==5496906,'missing exact cached GPUI source');raw=f.read_bytes()
    else:
        with urllib.request.urlopen('https://static.crates.io/crates/gpui/'+slug,timeout=60) as response:raw=response.read(5496907)
    require(len(raw)==5496906 and hashlib.sha256(raw).hexdigest()==RENDERER_SHA,'wrong GPUI source archive');return raw

def platform_scope(root):
    # The unmodified, ordinary member UI must operate on plain strings rather than typed metadata.
    raw='\n'.join(f.read_text(encoding='utf-8') for f in (root/'crates/desktop/src/gpui_shell').rglob('*.rs'))
    require(raw.count('ClipboardItem::new_string(')>=3 and 'read_from_clipboard().and_then(|item| item.text())' in raw
            and 'ClipboardItem::new_string_with_' not in raw and 'downcast_metadata' not in raw,'unexpected member clipboard semantics')

def prepare(source,stage,commit,cache):
    source=source.resolve();stage=stage.resolve();require((source/'.git').exists(),'a clean canonical Git source is required');platform_scope(source)
    raw=fetch(cache)
    repo=stage_source(source,stage,commit,cache,source/'tools/participant-gain/patch-manifest.json');base=stage/'stage-prov.json'
    # Preserve the unmodified schema-1 intermediate; the legacy verifier must always reject
    # the expanded tree. Only the distinct, independently re-read schema-2 source wrapper
    # can select the member source. It does not clear a PE or package.
    # Keep a byte-identical independent baseline for the unchanged gain-stage verifier. Never
    # hardlink files: replacing a diagnostic manifest must not mutate evidence for its parent.
    baseline=stage/'gain-baseline';baseline.mkdir()
    for n in ('source','original-archives','inherited-legal'):shutil.copytree(stage/n,baseline/n)
    shutil.copyfile(base,baseline/'stage-prov.json')
    before={n:file_hash(repo/n) for n in ('Cargo.toml','Cargo.lock')};parent=json.loads(base.read_text())
    require(before==parent['staged_manifest_hashes'] and len(parent['path_packages'])==2,'baseline stage does not match the two-source proof')
    original=stage/'original-archives/gpui-0.3.0.crate';require(not original.exists(),'original renderer archive already exists');original.write_bytes(raw)
    target=repo/'patched-upstream/gpui-0.3.0';edits=[{'path':p,'before_sha256':b,'after_sha256':a,'replacements':[{'from':x,'to':y} for x,y in replaces]} for p,b,a,replaces in PATCHES]
    render=apply_archive(raw,{'name':'gpui','version':'0.3.0','archive_sha256':RENDERER_SHA,'patches':edits},target)
    require(render['legal_files']=={'LICENSE-APACHE':APACHE} and file_hash(target/'LICENSE-APACHE')==APACHE,'original renderer Apache text changed')
    require(json.loads((target/'.cargo_vcs_info.json').read_text())=={'git':{'sha1':GPUI_COMMIT},'path_in_vcs':'crates/gpui'},'wrong upstream GPUI commit')
    cargo,lock=replacement_graph(*( (repo/n).read_text(encoding='utf-8') for n in ('Cargo.toml','Cargo.lock') ))
    for n,val in [('Cargo.toml',cargo),('Cargo.lock',lock)]: (repo/n).write_text(val,encoding='utf-8',newline='\n')
    proof={'schema':1,'scope':'private diagnostic only; not final-source or PE clearance','source_commit':commit,'upstream_commit':GPUI_COMMIT,
           'base_stage_proof_sha256':file_hash(base),'base_manifests':before,'member_manifests':{n:file_hash(repo/n) for n in before},'renderer':render}
    (stage/'gpui-clipboard-prov.json').write_text(json.dumps(proof,indent=2,sort_keys=True)+'\n',encoding='utf-8',newline='\n')
    return repo

def graph(source,member):
    from sys import path
    path.insert(0,str(source/'tools/native-notices'))
    from gpui_source_delta import read_tree
    target='x86_64-pc-windows-msvc';args=['cargo','tree','--color','never','--locked','-p','relayhush-desktop','--features','stable-client','--target',target,'--edges','normal,build','--prefix','none','--format','{p}|{l}']
    with tempfile.TemporaryDirectory() as d:
        observed=[]
        for base in (source,member):
            f=Path(d)/'tree.txt'
            with f.open('wb') as out:subprocess.run(args,cwd=base,stdout=out,check=True)
            observed.append(read_tree(f))
    original,modified=observed
    require(original.get(('seahash','4.1.0'))=='MIT' and ('gpui','0.3.0') in original and ('gpui_platform_windows','0.3.0') in original,'unexpected Windows baseline')
    require(modified=={k:v for k,v in original.items() if k!=('seahash','4.1.0')},'real Cargo graph differs beyond the one removed dependency')
    print(f'GPUI_PRIVATE_MEMBER_GRAPH original={len(original)} member={len(modified)} only_removed=seahash@4.1.0 remaining_name_version_spdx_identical source_only_not_PE_clearance')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--source',required=True,type=Path);p.add_argument('--stage',required=True,type=Path)
    p.add_argument('--source-commit',required=True);p.add_argument('--archive-dir',type=Path);a=p.parse_args()
    repo=prepare(a.source,a.stage,a.source_commit,a.archive_dir);graph(a.source.resolve(),repo)
