#!/usr/bin/env python3
"""Independently verify the diagnostic renderer source delta, not the final PE or a legal approval.
Read the upstream archive, every staged source file, canonical Git checkout and original gain proof.
Never run the producer or accept its claimed inventory as proof. No source, archives or logs exported.
"""
import argparse
import copy
from pathlib import Path
import tomllib

import staged_bridge
from staged_bridge import archive_bytes, canonical, inventory, path, read_json, require, sha

REG='registry+https://github.com/rust-lang/crates.io-index'
PACKAGE='gpui-0.3.0'
ARCHIVE='92c8921628e3982138048a3f759d156040a440ca299c99977a8472e4c311035c'
SEA='1c107b6f4780854c8b126e228ea8869f4d7b71260f962fefb57b996b8959ba6b'
UPSTREAM='531fd5df2f7fb9c6f8406f885c5254dfa5755ba9'
APACHE='752daf2fb234ca4a1fa372c073fe127f44b7b90fd2529ae44273a64f9d53da7a'
FILES={
    'Cargo.toml':('1672046244a5e68570f5d2e66b1b9c641b3860a69fe718188e9fdca5834cb8af', '0b75537c1d2b9c1436e39d52789a778d9c811fb220695a832ed79a28ef88ce30'),
    'Cargo.toml.orig':('4197e2d6d1a82179db22760611d413fa45c1d8707d2f124f92a251dfaff773ab','0c30792df36cdbdc62d976d23fa961b0eb117e7507b40196132569788f0c06de'),
    'src/platform.rs':('1ae455fb05dfd1ad82d16a970f365adf59ce425d049cc847e48663755d287cba','95618b40465a1e42554386b258b3b495f5285ab353c307cdd14e84cc38e60a70'),
}
MEDIA={f'{name}-{version}' for name,(version,digest) in staged_bridge.PINNED.items()}

def compare_lock(baseline,actual):
    expected=copy.deepcopy(baseline);rows=expected['package']
    gpui=[r for r in rows if r['name']=='gpui'];sea=[r for r in rows if r['name']=='seahash']
    require(len(gpui)==len(sea)==1,'missing or duplicate GPUI/SeaHash records')
    renderer=gpui[0];old=sea[0]
    require((renderer['version'],renderer.get('source'),renderer.get('checksum'))==('0.3.0',REG,ARCHIVE),'unknown original renderer identity')
    require(old=={'name':'seahash','version':'4.1.0','source':REG,'checksum':SEA},'unknown original clipboard provider')
    consumers=[(r['name'],d) for r in rows for d in r.get('dependencies',[]) if d.split()[0]=='seahash']
    require(consumers==[('gpui','seahash')],'unreviewed clipboard library consumer')
    rows.remove(old);renderer['dependencies'].remove('seahash');del renderer['source'],renderer['checksum']
    require(actual==expected,'unexpected difference elsewhere in complete member Cargo.lock')

def children(directory,expected):
    require(directory.is_dir() and not directory.is_symlink() and not getattr(directory,'is_junction',lambda:False)(), 'nonregular stage directory')
    require({p.name for p in directory.iterdir()}==expected,'unexpected stage member set')
    for p in directory.iterdir():require(not p.is_symlink() and not getattr(p,'is_junction',lambda:False)(),'linked stage member')

def same(left,right):require(inventory(left)==inventory(right),'baseline bytes differ in prepared member sources')

def verify(source,stage):
    source=source.resolve();stage=stage.resolve();require(not stage.is_relative_to(source) and not source.is_relative_to(stage),'private stage must be separate from source')
    base=stage/'gain-baseline';member=stage/'source';original=base/'source'
    expected={'source','original-archives','inherited-legal','stage-prov.json'}
    children(base,expected);children(stage,expected|{'gain-baseline','gpui-clipboard-prov.json'});children(member,{'Cargo.toml','Cargo.lock','crates','patched-upstream'})
    # This is the original exact, fail-closed verifier; no changes or exceptional names in it.
    checked=staged_bridge.verify_stage(source,original,base/'stage-prov.json')
    require(path(base,'stage-prov.json').read_bytes()==path(stage,'stage-prov.json').read_bytes(),'superseded baseline proof differs')
    same(original/'crates',member/'crates');same(base/'inherited-legal',stage/'inherited-legal')
    children(member/'patched-upstream',MEDIA|{PACKAGE});children(stage/'original-archives',{x+'.crate' for x in MEDIA|{PACKAGE}})
    for s in MEDIA:
        same(original/'patched-upstream'/s,member/'patched-upstream'/s)
        n='original-archives/'+s+'.crate';require(path(base,n).read_bytes()==path(stage,n).read_bytes(),'original gain archive differs')
    archive=path(stage,'original-archives/'+PACKAGE+'.crate');require(archive.stat().st_size==5496906,'unexpected renderer archive size')
    src=archive_bytes(archive,PACKAGE,ARCHIVE);before={n:sha(b) for n,b in src.items()};after=dict(before)
    require(read_json(src['.cargo_vcs_info.json'])=={'git':{'sha1':UPSTREAM},'path_in_vcs':'crates/gpui'},'wrong upstream revision')
    crate=tomllib.loads(src['Cargo.toml'].decode())['package'];require((crate['name'],crate['version'],crate['license'])==('gpui','0.3.0','Apache-2.0'),'original renderer license or identity differs')
    root=member/'patched-upstream'/PACKAGE
    for n,(old,new) in FILES.items():
        require(before.get(n)==old,'wrong original renderer preimage');after[n]=new
        require(b'Relayhush' in path(root,n).read_bytes(),'modified upstream file has no change notice')
    require(inventory(root)==after,'unreviewed/missing renderer source or changed source postimage')
    notices={n:h for n,h in before.items() if Path(n).name.upper().startswith(('LICENSE','NOTICE','COPYING','PATENTS'))}
    require(notices=={'LICENSE-APACHE':APACHE} and path(root,'LICENSE-APACHE').read_bytes()==src['LICENSE-APACHE'],'original renderer legal bytes differ')
    seen=read_json(path(stage,'gpui-clipboard-prov.json').read_bytes())
    expected_keys={'schema','scope','source_commit','upstream_commit','base_stage_proof_sha256','base_manifests','member_manifests','renderer'}
    require(set(seen)==expected_keys and seen['schema']==1 and seen['scope']=='private diagnostic only; not final-source or PE clearance' and seen['source_commit']==checked['source_commit'] and seen['upstream_commit']==UPSTREAM,'wrong diagnostic proof identity or scope')
    change_rows=[{'path':n,'before_sha256':FILES[n][0],'after_sha256':FILES[n][1]} for n in FILES]
    require(seen['renderer']=={'name':'gpui','version':'0.3.0','archive_sha256':ARCHIVE,'path':'patched-upstream/'+PACKAGE,'original_files':before,'patched_files':after,'legal_files':notices,'changed_files':change_rows},'provided renderer evidence does not equal independent full inventory')
    files=('Cargo.toml','Cargo.lock');old_map={n:sha(path(original,n).read_bytes()) for n in files};new_map={n:sha(path(member,n).read_bytes()) for n in files}
    require(seen['base_stage_proof_sha256']==checked['stage_provenance_sha256'] and old_map==checked['staged_manifest_hashes']==seen['base_manifests'] and new_map==seen['member_manifests'],'reported stage manifest identities differ')
    def parsed(root,n):return tomllib.loads(path(root,n).read_text(encoding='utf-8'))
    cargo=parsed(original,'Cargo.toml');excluded=cargo['workspace']['exclude'];overrides=cargo['patch']['crates-io']
    require(set(excluded)=={'patched-upstream/'+s for s in MEDIA} and 'gpui' not in overrides,'unexpected base patch selectors')
    destination='patched-upstream/'+PACKAGE;excluded.append(destination);overrides['gpui']={'path':destination}
    require(cargo==parsed(member,'Cargo.toml'),'unexpected change in member Cargo manifest')
    compare_lock(parsed(original,'Cargo.lock'),parsed(member,'Cargo.lock'))
    return {'upstream_sha256':ARCHIVE,'upstream_commit':UPSTREAM,'license_sha256':APACHE,'original_source_files':len(src),'changed_source_files':len(FILES),'member_tree_sha256':canonical(after),'patched_media_crates':len(checked['packages']),'release_clearance':False}

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--source',required=True,type=Path);p.add_argument('--stage',required=True,type=Path);a=p.parse_args()
    v=verify(a.source,a.stage);print('GPUI_RENDERER_DIAGNOSTIC_SOURCE_RECONSTRUCTED',v['original_source_files'],'files;',v['changed_source_files'],'exact changes;',v['patched_media_crates'],'unchanged reviewed media crates; no PE or release authority')
