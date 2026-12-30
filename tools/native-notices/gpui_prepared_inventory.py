"""Private source-only diagnostic using both COMPLETE three-root Cargo inventories.

No PE, SDK, package, attestation, final model or distribution clearance is produced.
This bare observation cannot be a final input. A separate exact source wrapper and native check are required.
"""
import argparse
import json
from pathlib import Path
import tomllib
import gpui_member_stage_review as rev
import staged_bridge as bridge

REG=rev.REG
TARGET='x86_64-pc-windows-msvc'
FEATURE='stable-client,voice-vp8-only'
REPO='https://github.com/zed-industries/gpui'
MISSING={'package':'seahash','reason':'missing root or pinned inherited license'}
HOST={'reason':'cross-host inventory; actual Windows host required'}
require=bridge.require


def indexed(rows):
    out={(r['name'],r['version']):r for r in rows}
    require(len(out)==len(rows),'duplicate package in complete source inventory')
    return out


def compare(original,changed):
    for field in ('target','feature','host','rust_commit','workspace'):
        require(original[field]==changed[field],'different full target, toolchain or workspace/feature set')
    require(original['target']==TARGET and original['feature']==FEATURE,'different candidate target or feature scope')
    require(original['cargo_lock_sha256']!=changed['cargo_lock_sha256'],'original and prepared locks conflated')
    a=indexed(original['packages']);b=indexed(changed['packages']);old=a.pop(('gpui','0.3.0'));sea=a.pop(('seahash','4.1.0'))
    require(sea['checksum']==rev.SEA and sea['source']==REG and old['source']==REG and old['checksum']==rev.ARCHIVE,
            'unexpected original GPUI or optional clipboard provider archive')
    require(a==b,'different complete registry license/source/package/feature rows besides the reviewed two')
    x=indexed(original['patched_packages']);y=indexed(changed['patched_packages']);new=y.pop(('gpui','0.3.0'))
    require(set(x)=={('libwebrtc','0.5.2'),('webrtc-sys','0.4.2')} and x==y,'changed original media proof, legal material or features')
    for f in ('name','version','license','features','repository','checksum','vcs','archive_notices','inherited_notices'):
        require(old[f]==new[f],'changed renderer provenance, features or original license')
    require(new['source']=='diagnostic-modified-upstream' and new['original_source']==REG and new['repository']==REPO and
            new['license']=='Apache-2.0' and new['archive_notices']=={'LICENSE-APACHE':rev.APACHE} and
            all(new['embedded_notices'].get(k)==d for k,d in old['embedded_notices'].items()) and
            new['original_files_sha256']!=new['patched_files_sha256'],'modified renderer presented as unchanged or missing original material')
    host_blockers=[] if changed['host']==TARGET else [HOST]
    require(original['blockers']==[MISSING,*host_blockers] and changed['blockers']==host_blockers,
            'unexpected unresolved source material or discarded source blocker; see private inventory')
    return len(a),len(x)+1


def fresh_work(source,stage,work):
    require(not work.exists() and work.resolve()==work and
            all(not work.is_relative_to(p) and not p.is_relative_to(work) for p in (source,stage)),
            'fresh separate diagnostic directory required')
    work.mkdir()


def verified_sources(source,stage,project):
    require(project==stage/'source','expanded diagnostic source path mismatch')
    validated=rev.verify(source,stage)  # independently reads all originals, modifications and legal bytes
    base=stage/'gain-baseline'
    media=bridge.verify_stage(source,base/'source',base/'stage-prov.json')
    # rev.verify compared all media, legal and first-party sources and both original
    # archives byte-for-byte, before this immutable baseline is associated with its copy.
    return {**media,'stage':stage},validated


def renderer_notice(package,source,stage,dest,features,checked):
    root=source/'patched-upstream/gpui-0.3.0';manifest=bridge.path(root,'Cargo.toml')
    require(Path(package['manifest_path']).resolve()==manifest and (package['name'],package['version'],package['source'],
            package['repository'],package['license'])==('gpui','0.3.0',None,REPO,'Apache-2.0'),'unexpected Cargo renderer path/terms')
    require(checked['upstream_sha256']==rev.ARCHIVE and checked['upstream_commit']==rev.UPSTREAM and
            checked['license_sha256']==rev.APACHE and checked['release_clearance'] is False,'missing independent exact-source verification')
    archive=bridge.path(stage,'original-archives/gpui-0.3.0.crate');before=bridge.archive_bytes(archive,'gpui-0.3.0',rev.ARCHIVE)
    old={n:bridge.sha(v) for n,v in before.items()};new=bridge.inventory(root)
    require(set(new)==set(old) and {n for n in old if old[n]!=new[n]}==set(rev.FILES) and
            all((old[n],new[n])==pair for n,pair in rev.FILES.items()) and
            bridge.canonical(new)==checked['member_tree_sha256'],'expanded renderer source changed between verification and inventory')
    actual_vcs=bridge.read_json(before['.cargo_vcs_info.json'])
    require(actual_vcs=={'git':{'sha1':rev.UPSTREAM},'path_in_vcs':'crates/gpui'} and
            bridge.sha(before['LICENSE-APACHE'])==rev.APACHE,'wrong retained original renderer revision or license')
    declared=tomllib.loads(before['Cargo.toml'].decode())['package']
    require((declared['name'],declared['version'],declared['repository'],declared['license'])==
            ('gpui','0.3.0',REPO,'Apache-2.0'),'original renderer archive metadata differs')
    changes=[{'path':n,'before_sha256':old[n],'after_sha256':new[n]} for n in sorted(rev.FILES)]
    row={'name':'gpui','version':'0.3.0','source':'diagnostic-modified-upstream','original_source':REG,'checksum':rev.ARCHIVE,
         'license':'Apache-2.0','repository':REPO,'vcs':actual_vcs,'path':'patched-upstream/gpui-0.3.0','features':features,
         'archive_notices':{'LICENSE-APACHE':rev.APACHE},'inherited_notices':[],
         'original_files_sha256':bridge.canonical(old),'patched_files_sha256':bridge.canonical(new),'changed_files':changes,
         'modification_notice':'Relayhush modified the two listed Cargo manifests and GPUI optional clipboard-metadata comparison. The original source archive and original Apache license are distinct from these modified files.'}
    retained={'embedded/original-cargo-manifest.toml':before['Cargo.toml'],'embedded/original-cargo-manifest-orig.toml':before['Cargo.toml.orig'],
              'embedded/original-cargo-vcs.json':before['.cargo_vcs_info.json'],
              'embedded/changed-cargo-manifest.toml':manifest.read_bytes(),
              'embedded/changed-cargo-manifest-orig.toml':bridge.path(root,'Cargo.toml.orig').read_bytes(),
              'embedded/modified-renderer-provenance.json':(json.dumps(row,indent=2,sort_keys=True)+'\n').encode()}
    row['embedded_notices']={n:bridge.sha(b) for n,b in sorted(retained.items())}
    if dest is not None:
        for name,raw in {'LICENSE-APACHE':before['LICENSE-APACHE'],**retained}.items():
            f=dest/'rust/gpui-0.3.0'/name;f.parent.mkdir(parents=True,exist_ok=True)
            with f.open('xb') as out:out.write(raw)
    return row


def run(source,stage,work):
    import inventory
    fresh_work(source,stage,work)
    base=stage/'gain-baseline'
    proof=bridge.verify_stage(source,base/'source',base/'stage-prov.json')
    inventory.inventory(base/'source',work/'original.json',FEATURE,work/'original-notices',source,proof)
    inventory.inventory(stage/'source',work/'prepared.json',FEATURE,work/'prepared-notices',source,diagnostic_renderer=stage)
    a=bridge.read_json(bridge.path(work,'original.json').read_bytes());b=bridge.read_json(bridge.path(work,'prepared.json').read_bytes())
    common,patched=compare(a,b)
    print(f'GPUI_FULL_PRIVATE_RUST_NOTICE_COMPARISON original_registry={len(a["packages"])} prepared_registry={common} prepared_upstream_changes={patched} workspace={len(b["workspace"])} same_other_rows=true source_blockers={len(b["blockers"])} PE_and_release_not_approved')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for n in ('source','stage','work'):p.add_argument('--'+n,type=Path,required=True)
    opt=p.parse_args();run(opt.source.resolve(),opt.stage.resolve(),opt.work.resolve())
