"""Exercise the same candidate source and Cargo evidence route on an ordinary Windows diagnostic.

Does not approve native SDK bytes, installer, runtime rights, or any release. No raw material is exported.
"""
import argparse
from pathlib import Path
import subprocess
import sys
import final_native_candidate as final
import final_native_review_rendezvous as public
import prepare_gpui_candidate_sources as route
from gpui_candidate_sources import (actual_windows,bind_graph,collector_proof,collect_selected_inventory,
                                    source_expectation,model,path,read_json,require,sha)
import native_package_evidence as native

def trace_scope(actual,desktop,server):
    reg={p['name']+'@'+p['version'] for p in actual['packages']}
    local={p['name']+'@'+p['version'] for p in actual['workspace']+actual['patched_packages']}
    require(not reg&local and set(desktop['registry_ids'])|set(server['registry_ids'])==reg and
            set(desktop['workspace_ids'])|set(server['workspace_ids'])==local,
            'real compiled registry/first-party/modified sets disagree with the separately observed source scope')

def notice_material(notices,actual):
    checked=set()
    for row in actual['packages']+actual['patched_packages']:
        prefix='rust/'+row['name']+'-'+row['version']+'/'
        for name,digest in list(native.crate_notice_files(row).items())+[
                ('upstream/'+n['revision']+'/'+n['upstream_path'],n['sha256']) for n in row['inherited_notices']]:
            rel=prefix+name;require(rel not in checked and sha(path(notices,rel).read_bytes())==digest,'missing, duplicate or wrong exact notice bytes')
            checked.add(rel)
    require(set(route.paired.bridge.inventory(notices))==checked|{'NOT-FOR-DISTRIBUTION.txt'},'unexpected/unlisted material in private Rust notice inventory')
    return len(checked)

def check_sources(source,outer,commit,observed,work):
    actual_windows()
    src,record=final.verify_staged_source(source,outer,{'commit':commit,'tree':subprocess.check_output(['git','-C',str(source),'rev-parse','HEAD^{tree}'],text=True).strip()})
    require(work==work.resolve() and not work.exists() and all(not work.is_relative_to(p) and not p.is_relative_to(work) for p in (source,outer)),
            'new external material audit required')
    work.mkdir();notices=work/'notices';dst=work/'selected.json'
    collect_selected_inventory(source,src,record,dst,notices,ordinary=True)
    actual=read_json(dst.read_bytes());separate=bind_graph(read_json(observed.read_bytes()),source_expectation(source,src),ordinary=True)
    require(actual==separate,'separately collected source-only and candidate-collector input results disagree')
    rows=public.package_rows(actual,ordinary_january=actual["cargo_lock_sha256"]==route.selected.JAN_STAGE);count=notice_material(notices,actual)
    require(len(rows['packages'])==433 and len(rows['patched_packages'])==3 and len(rows['workspace'])==8 and not rows['blocker_count'],
            'incomplete bounded reviewer view of the actual Windows Cargo sources')
    print(f'GPUI_WINDOWS_CANDIDATE_INPUT_MATERIAL registry=433 workspace=8 modified=3 exact_notice_files={count} public_row_shape=true only_source_not_package')

def check_traces(source,outer,commit,work,target,profile):
    require(profile in {'debug','release'},'exact ordinary compiler profile required')
    actual_windows();src,record=route.selected.open_selection(source,outer,commit);collector_proof(source,src,record,ordinary=True)
    actual=read_json(path(work,'selected.json').read_bytes());expected=route.selected.select_row(source_expectation(source,src),route.selected.MODEL_SCOPE)
    require(actual.get('scope')==route.selected.ACTUAL_SCOPE and not actual.get('blockers') and actual.get('host')==model.TARGET and
            all(actual[f]==expected[f] for f in model.FIELDS),'unverified Windows source rows for the compiler comparison')
    traces={}
    for role,features in [('desktop',final.FINAL_FEATURES),('server',final.FINAL_SERVER_FEATURES)]:
        trace=path(work,role+'-artifacts.jsonl')
        exe=path(target,model.TARGET+'/'+profile+'/relayhush-'+role+'.exe')
        final.check_compiled_artifact(trace.read_text(encoding='utf-8-sig'),exe,role,features)
        traces[role]=native.compiler_artifact_inventory(trace)
    trace_scope(actual,traces['desktop'],traces['server'])
    print('GPUI_WINDOWS_COMPILER_SCOPE actual_registry=433 actual_workspace=8 actual_modified=3 exact_native_binary_features=true diagnostic_SDK_no_release profile='+profile)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('action',choices=['sources','traces'])
    for n in ('source','outer','work'):p.add_argument('--'+n,type=Path,required=True)
    p.add_argument('--commit',required=True);p.add_argument('--observed',type=Path);p.add_argument('--target',type=Path);p.add_argument('--profile',choices=['debug','release'])
    opt=p.parse_args()
    if opt.action=='sources':
        require(opt.observed is not None and opt.target is None and opt.profile is None,'unambiguous source-only mode')
        check_sources(opt.source.absolute(),opt.outer.absolute(),opt.commit,opt.observed.absolute(),opt.work.absolute())
    else:
        require(opt.target is not None and opt.observed is None and opt.profile is not None,'unambiguous actual compiler mode')
        check_traces(opt.source.absolute(),opt.outer.absolute(),opt.commit,opt.work.absolute(),opt.target.absolute(),opt.profile)
