"""Private source selection, distinct from the original media-only proof, model and any PE approval.

The source input is reconstructed, not authorized by a previous runner's printout. The
ordinary diagnostics can exercise this layer without selecting the reserved candidate.
"""
import argparse
import copy
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import gpui_expected_inventory as model
import gpui_member_stage_review as rev
import staged_bridge as media
from derive_renderer_model import derive
from staged_bridge import canonical, path, read_json, require, sha

EXPECTED='1931b4ae74d083b323613873477cc3e1dba477b4c412fc06a9c49337159b6653'
RECORD='candidate-source.json'
MATERIAL='embedded/verified-renderer-source-changes.json'
SOURCE_SCOPE='Three independently checked path sources for the private GPUI candidate only; no PE, package, legal or release clearance.'
MODEL_SCOPE='Separate Linux projection of the selected three-source GPUI member; never actual Windows, binary evidence or clearance.'
ACTUAL_SCOPE='Selected three-source GPUI Cargo inventory on actual Windows; never binary, legal or release clearance.'
PAIR={('gpui','0.3.0')}|{(n,v) for n,(v,_) in media.PINNED.items()}


def stable_json(value):
    return (json.dumps(value,indent=2,sort_keys=True,ensure_ascii=True)+'\n').encode('ascii')


def changes():
    return stable_json({'schema':1,'kind':'source modification record, not a rights approval',
        'name':'gpui','version':'0.3.0','source':rev.REG,'original_archive_sha256':rev.ARCHIVE,
        'original_vcs_revision':rev.UPSTREAM,'original_license':'Apache-2.0','original_license_sha256':rev.APACHE,
        'changed_files':[{'path':n,'before_sha256':a,'after_sha256':b} for n,(a,b) in sorted(rev.FILES.items())]})


def raw_expected(project=None):
    raw=derive(model.REF,project)
    require(canonical(raw)==EXPECTED and raw['scope']==model.SCOPE and raw['host']==model.LINUX and
            raw['blockers']==model.MODEL_BLOCKERS and raw['feature']==model.prepared.FEATURE and raw['target']==model.TARGET and
            len(raw['packages'])==433 and len(raw['workspace'])==8 and len(raw['patched_packages'])==3 and
            set(model.prepared.indexed(raw['patched_packages']))==PAIR and
            not {('gpui','0.3.0'),('seahash','4.1.0')} & set(model.prepared.indexed(raw['packages'])),
            'unknown separate full source projection; do not adopt observed compiler output as its own expected model')
    return raw


# Separate query-only observation for the main-branch 0.2.0 workspace.
# Reconstruct the independent Linux projection from Hs, never the CI output.
JAN_LOCK='757c3fc36d60c783c39eca19e9cd1cbd88e3888d987289ffeafbd1015ddd20db'
JAN_STAGE='0abc62cb0701debfc6e0ba03e8716c3ec72e0309c31529dbb815cc4602e47856'
JAN_MODEL='6f9e3866d30c56affbc0f9bca13cd65cef392066e15b483d6137268be6d9ddc3'
HS_STAGE='99a07cb88dbc3c73d3ec9cdacc87dd3e3e0b117c97dec7dbb627e5bf76ba9495'
HS_MODEL='6a055d60ae4f33821569586a61d74e3dd2dc0b80dee9a5650b4d390878d6c456'


def source_expectation(source,project):
    source_lock=sha(path(source,'Cargo.lock').read_bytes())
    if source_lock!=JAN_LOCK:
        expected=raw_expected(project)
        require(source_lock==read_json(model.REF.read_bytes())['canonical_source_lock_sha256'],
                'unreviewed canonical or expanded Cargo lock')
        return expected
    require(sha(path(project,'Cargo.lock').read_bytes())==JAN_STAGE,
            'unreviewed canonical or expanded Cargo lock')
    expected=raw_expected()
    windows=model.prepared.indexed(expected['packages'])[('windows','0.62.2')]
    flags=windows['features'][0].split(',')
    windows['features']=[','.join(sorted(flags+['Win32_Devices_FunctionDiscovery','Win32_Media_Audio_Endpoints']))]
    expected['cargo_lock_sha256']=JAN_STAGE
    require(canonical(expected)==JAN_MODEL,'January query model changed')
    witness=copy.deepcopy(expected)
    witness['cargo_lock_sha256']=HS_STAGE
    own={'relayhush-'+n for n in ('appaudio','core','desktop','media','platform','server','updater')}
    for row in witness['workspace']:
        if row['name'] in own:
            require(row['version']=='0.2.0','unexpected first-party version')
            row['version']='0.2.1'
            own.remove(row['name'])
    require(not own and canonical(witness)==HS_MODEL,'different independent Hs source projection')
    return expected


def select_row(inventory,scope):
    result={**inventory,'scope':scope,'patched_packages':copy.deepcopy(inventory['patched_packages'])}
    row=next(p for p in result['patched_packages'] if (p['name'],p['version'])==('gpui','0.3.0'))
    document=changes();manifest=read_json(document)
    require(row['source']=='diagnostic-modified-upstream' and row['original_source']==rev.REG and
            row['checksum']==rev.ARCHIVE and row['path']=='patched-upstream/gpui-0.3.0' and
            row['license']=='Apache-2.0' and row['archive_notices']=={'LICENSE-APACHE':rev.APACHE} and
            row['vcs']['git']['sha1']==rev.UPSTREAM and row['changed_files']==manifest['changed_files'] and
            row['original_files_sha256']!=row['patched_files_sha256'] and MATERIAL not in row['embedded_notices'],
            'renderer identity, modifications or original notices differ')
    row['source']='patched-registry-source';row['patch_manifest_sha256']=sha(document)
    row['embedded_notices'][MATERIAL]=sha(document)
    return result


def expected_graph(project=None):
    return select_row(raw_expected(project),MODEL_SCOPE)


def bind_graph(actual,expected,notices=None,*,ordinary=False):
    pin=JAN_MODEL if ordinary and expected.get('cargo_lock_sha256')==JAN_STAGE else EXPECTED
    require(canonical(expected)==pin,'unrecognized independent source model')
    model.compare_observed(actual,expected)
    result=select_row(actual,ACTUAL_SCOPE);other=select_row(expected,MODEL_SCOPE)
    require(all(result[k]==other[k] for k in model.FIELDS),'selected Windows source graph differs from independent projection')
    if notices is not None:
        directory=notices/'rust/gpui-0.3.0/embedded'
        require(directory.resolve()==directory and directory.is_dir(),'existing real renderer notice inventory required')
        with (directory/Path(MATERIAL).name).open('xb') as f:f.write(changes())
    return result


def actual_windows():
    require(sys.platform=='win32' and platform.machine().lower() in ('amd64','x86_64') and
            not any(os.getenv(v) for v in ('RUSTC','RUSTC_WRAPPER','RUSTC_WORKSPACE_WRAPPER')),
            'actual Windows x64 compiler required; no host spoofing or compiler wrappers')


def selection(source,outer,commit):
    stage=outer/'prepared'
    require(source.resolve()==source and outer.resolve()==outer and not outer.is_relative_to(source) and not source.is_relative_to(outer),
            'independent clean original and real external private source wrapper required')
    result=rev.verify(source,stage)
    proof=read_json(path(stage,'gpui-clipboard-prov.json').read_bytes())
    original=read_json(path(stage/'gain-baseline','stage-prov.json').read_bytes())
    require(proof['source_commit']==original['source_commit']==commit and original['patch_manifest_sha256']==media.DIAGNOSTIC_PATCH_SHA and
            not result['release_clearance'] and (result['original_source_files'],result['changed_source_files'],result['patched_media_crates'])==(172,3,2),
            'different source checkout, altered renderer or incomplete reviewed media source')
    full=source_expectation(source,stage/'source')
    require(full['cargo_lock_sha256']==proof['member_manifests']['Cargo.lock'],
            'unreviewed canonical or expanded Cargo lock')
    tree=subprocess.check_output(['git','-C',str(source),'rev-parse',commit+'^{tree}'],text=True).strip()
    return {'schema':2,'scope':SOURCE_SCOPE,'source_commit':commit,'source_tree':tree,
            'media_stage_proof_sha256':proof['base_stage_proof_sha256'],'renderer_stage_proof_sha256':sha(path(stage,'gpui-clipboard-prov.json').read_bytes()),
            'member_manifests':proof['member_manifests'],'modified_renderer_tree_sha256':result['member_tree_sha256'],
            'renderer_changes_manifest_sha256':sha(changes()),'independent_source_model_sha256':canonical(full),'release_clearance':False}


def seal(source,outer,commit):
    rev.children(outer,{'prepared'})
    value=selection(source,outer,commit)
    with (outer/RECORD).open('xb') as out:out.write(stable_json(value))
    return open_selection(source,outer,commit)


def open_selection(source,outer,commit):
    rev.children(outer,{'prepared',RECORD})
    record=path(outer,RECORD)
    require(record.read_bytes()==stable_json(selection(source,outer,commit)),'candidate source record differs from independent exact-byte reconstruction')
    return outer/'prepared/source',record


def collector_proof(source,project,provenance,*,ordinary=False):
    require(source.resolve()==source and provenance.absolute()==provenance and provenance.name==RECORD and
            project==provenance.parent/'prepared/source','final collector requires the separately sealed three-source Cargo tree')
    commit=subprocess.check_output(['git','-C',str(source),'rev-parse','HEAD'],text=True).strip()
    src,record=open_selection(source,provenance.parent,commit)
    require(src==project and record==provenance,'unexpected source selection')
    value=read_json(record.read_bytes())
    pin=canonical(source_expectation(source,project)) if ordinary else EXPECTED
    require(value['independent_source_model_sha256']==pin,'query-only model cannot authorize a final collector')
    return {'stage_provenance_sha256':sha(record.read_bytes()),'staged_manifest_hashes':value['member_manifests'],
            'media_stage_proof_sha256':value['media_stage_proof_sha256'],'renderer_stage_proof_sha256':value['renderer_stage_proof_sha256']}


def collect_selected_inventory(source,project,provenance,destination,notices,*,ordinary=False):
    import inventory
    actual_windows()
    before=collector_proof(source,project,provenance,ordinary=ordinary);stage=project.parent
    require(not destination.exists() and not notices.exists(),'fresh independent final source evidence required')
    original=destination.with_name('untransformed-three-source-observation.json')
    inventory.inventory(project,original,model.prepared.FEATURE,notices,source,diagnostic_renderer=stage)
    expected=source_expectation(source,project) if ordinary else raw_expected(project)
    observed=bind_graph(read_json(original.read_bytes()),expected,notices,ordinary=ordinary)
    require(collector_proof(source,project,provenance,ordinary=ordinary)==before,'verified source or manifests changed during actual Cargo inventory')
    with destination.open('xb') as f:f.write(stable_json(observed))


def verify_platform_input(source,outer,commit,observed):
    actual_windows()
    src,record=open_selection(source,outer,commit)
    expected=source_expectation(source,src)
    actual=read_json(observed.read_bytes())
    selected=bind_graph(actual,expected,ordinary=True)
    require(selected['host']==model.TARGET and selected['blockers']==[],'actual selected source inventory is blocked')
    print(f'GPUI_CANDIDATE_SOURCE_INPUT_ONLY registry={len(selected["packages"])} workspace={len(selected["workspace"])} verified_modified={len(selected["patched_packages"])} schema=2 same_source=true no_PE_package_or_clearance')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('command',choices=['seal','verify-source','check-windows'])
    p.add_argument('--source',type=Path,required=True);p.add_argument('--outer',type=Path,required=True);p.add_argument('--commit',required=True);p.add_argument('--observed',type=Path)
    a=p.parse_args();source=a.source.absolute();outer=a.outer.absolute()
    if a.command=='seal':seal(source,outer,a.commit)
    elif a.command=='verify-source':open_selection(source,outer,a.commit)
    else:
        require(a.observed is not None,'independent Windows input required')
        verify_platform_input(source,outer,a.commit,a.observed)
