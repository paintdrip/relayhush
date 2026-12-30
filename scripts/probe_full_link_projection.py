#!/usr/bin/env python3
"""Actual ordinary VS2022 held GPUI map/RSP projection, no text or binary export."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import build_noffmpeg_windows as builder
import rights_review_material as rights
import msvc_verbose_link as verbose
import stock_windows_bundle_diagnostic as stock_diag


def private_input_facts(path, limit, role, kind):
    """Fixed role/kind and metadata only; never path, body or upstream data."""
    if role not in {'desktop','server'} or kind not in {'map','rsp','trace'}:
        raise ValueError('FULL_LINK_PROJECTION_INPUT_LABEL')
    try:
        regular=path.is_file()
        redirect=path.is_symlink() or path.resolve()!=path
        size=path.stat().st_size if regular else 0
    except OSError:
        regular=False;redirect=True;size=0
    print(f'FULL_LINK_PROJECTION_INPUT_FACTS role={role} kind={kind} regular={int(regular)} '
          f'redirected={int(redirect)} bytes={size} limit={limit}',flush=True)
    return rights.read_regular_text(path,limit)


def main():
    a=argparse.ArgumentParser(description=__doc__)
    for name in ('target','audit','stage','source','sdk'):
        a.add_argument('--'+name,required=True,type=Path)
    a.add_argument('--material-rehearsal',action='store_true')
    x=a.parse_args()
    e=os.environ
    builder.require(sys.platform=='win32' and all(e.get(k)==v for k,v in
        {'GITHUB_ACTIONS':'true','RUNNER_OS':'Windows','RUNNER_ENVIRONMENT':'github-hosted',
         'GITHUB_REPOSITORY':'paintdrip/relayhush','GITHUB_RUN_ATTEMPT':'1'}.items()) and
        e.get('GITHUB_EVENT_NAME') in {'pull_request','workflow_dispatch'},'FULL_LINK_PROJECTION_SCOPE')
    clean=builder.clean_env(e);temp=Path(e['RUNNER_TEMP']).resolve()
    target=x.target.resolve();audit=x.audit.resolve();stage=x.stage.resolve();source=x.source.resolve();sdk=x.sdk.resolve()
    builder.require(target==temp/'real-member-target' and audit==temp/'gpui-closed-source-audit'
                    and stage==temp/'gpui-ordinary-input-source-stage/prepared/source'
                    and source==Path(e['GITHUB_WORKSPACE']).resolve() and sdk.is_relative_to(temp),
                    'FULL_LINK_PROJECTION_EXACT_PRIVATE_ROOTS')
    vswhere=builder.locate(Path(e['ProgramFiles(x86)'])/'Microsoft Visual Studio/Installer/vswhere.exe')
    vs=subprocess.check_output([str(vswhere),'-latest','-products','*','-version','[17.0,18.0)','-requires',
             'Microsoft.VisualStudio.Component.VC.Tools.x86.x64','-property','installationPath'],env=clean,timeout=30).decode('utf-8-sig').strip()
    linker,_=builder.msvc_release_tools(Path(vs))
    rust=Path(subprocess.check_output(['rustc','--print','sysroot'],env=clean,timeout=30).decode().strip()).resolve()
    installed={'msvc':linker.parents[3],'windows-sdk':(Path(e['ProgramFiles(x86)'])/'Windows Kits/10/Lib').resolve(),
               'rust-toolchain':rust}
    roots={**installed,'desktop-target':target,'build':audit,'sdk':sdk,'source':source,'staged-source':stage,
           'cargo-home':Path(e.get('CARGO_HOME',str(Path.home()/'.cargo'))).resolve(),
           'scratch':Path(e.get('TEMP',str(temp))).resolve()}
    if temp!=roots['scratch']:roots['runner-temp']=temp
    ar,_=builder.inspector_paths(Path(e['ProgramFiles']))
    version=subprocess.run([str(ar),'--version'],env=clean,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=30,check=True)
    builder.require(not version.stderr,'FULL_RUNTIME_INSPECTOR_DIAGNOSTIC')
    builder.llvm_inspector_version(version.stdout.decode('utf-8-sig'))
    inspector_hash=builder.sha(ar)
    material=None;material_records={};material_links={}
    if x.material_rehearsal:
        import final_evidence_preflight as prereq
        prereq.require(prereq.ordinary_checkout()==source,'ORDINARY_MATERIAL_CHECKOUT')
        material=temp/'rh-ordinary-full-rights-text';material.mkdir();(material/'evidence').mkdir()
    for role in ('desktop','server'):
        raw=private_input_facts(audit/(role+'.map'),rights.MAX_LINK_MAP_TEXT,role,'map')
        rsp=private_input_facts(audit/(role+'_link_inputs.rsp'),16*1024*1024,role,'rsp')
        trace=private_input_facts(audit/(role+'-artifacts.jsonl'),verbose.MAX_DIAGNOSTIC,role,'trace')
        if role=='desktop':
            # Independently validate the same resolver and exact archive object
            # binding on the actual stock diagnostic Rust dependency. Stock
            # native rights/codec screening is intentionally NOT asserted.
            metadata_env=dict(clean,CARGO_TARGET_DIR=str(target),CARGO_BUILD_BUILD_DIR=str(target))
            metadata=subprocess.check_output(['cargo','+'+builder.RUST,'metadata','--locked','--format-version','1',
                '--manifest-path',str(stage/'crates/desktop/Cargo.toml'),'--no-default-features','--features',builder.FINAL_FEATURE_ARGS,
                '--filter-platform',builder.TARGET],cwd=stage,env=metadata_env,timeout=120)
            review=builder.review
            package_id=review.staged_webrtc_package_id(metadata.decode('utf-8-sig'),stage)
            rlib=review.relayhush_rlib(trace.decode('utf-8-sig'),target,package_id=package_id)
            lib=sdk/'lib/webrtc.lib'
            print('FULL_GPUI_ACTUAL_STOCK_RLIB_PACKAGE_PROVEN alias='+rlib.stem+' stock_diagnostic_only',flush=True)
            alias,bundled_name,member_sha=stock_diag.prove_stock_bundle_member(ar,lib,rlib)
            print('FULL_GPUI_ACTUAL_STOCK_RLIB_PACKAGE_AND_MEMBER_PROVEN alias='+alias+' bundled_member='+bundled_name+' member_sha256='+member_sha+' stock_diagnostic_only',flush=True)
        body=verbose.rust_verbose_diagnostic(trace,cargo_target='relayhush-'+role)
        mapped=rights.normalize_tool_text(raw,roots,linked_map=True)
        normalized_search=rights.normalize_tool_text(body.encode('utf-8'),roots)
        print('FULL_LINK_PROJECTION_RSP_SHAPE role='+role+' '+json.dumps(builder.link_input_report_shapes(rsp),sort_keys=True),flush=True)
        print('FULL_LINK_PROJECTION_VERBOSE_SHAPE role='+role+' '+json.dumps(verbose.verbose_link_facts(body),sort_keys=True),flush=True)
        def archive_reader(index,path):
            child=subprocess.run([str(ar),'t',path],env=clean,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=60,check=True)
            builder.require(not child.stderr,'FULL_RUNTIME_ARCHIVE_INSPECTOR_DIAGNOSTIC')
            if material:
                with (material/'evidence'/(role+'_runtime_archive_'+str(index)+'.txt')).open('xb') as f:f.write(child.stdout)
            return child.stdout
        proof=verbose.prove_runtime_link(role,rsp,rights.text(raw,rights.MAX_LINK_MAP_TEXT,utf16=True),
            body,installed,roots,archive_reader,rights.observe_local)
        observed=proof['observed']
        if material:
            evidence=material/'evidence';map_name='relayhush-desktop.map' if role=='desktop' else 'server.map'
            for name,bytes_ in ((map_name,raw),(role+'_artifacts.jsonl',trace),(role+'_link_inputs.rsp',rsp),(role+'_link_search.txt',body.encode('utf-8'))):
                with (evidence/name).open('xb') as out:out.write(bytes_)
                material_records[name]=rights.file_record_bytes(bytes_)
            material_links[role]=observed
        builder.require(len(rights.text(raw,rights.MAX_LINK_MAP_TEXT,utf16=True).splitlines())==len(mapped.decode().splitlines()) and
                        len(body.splitlines())==len(normalized_search.decode().splitlines()),
                        'FULL_LINK_PROJECTION_MAP_OR_SEARCH_ROWS')
        for row in observed['map_runtime_alias_bindings']:
            print('FULL_GPUI_ACTUAL_RUNTIME_ARCHIVE_PROOF role='+role+' '+json.dumps(
                verbose.archive_proof_facts(row),sort_keys=True)+' no_export',flush=True)
        print('FULL_GPUI_ACTUAL_HELD_LINK_PROJECTION_PASS role='+role+' map_lines='+str(len(mapped.decode().splitlines()))+
              ' rsp='+str(len(proof['rsp_rows']))+' search='+str(len(proof['search_rows']))+
              ' retained='+str(observed['input_path_count'])+' missing=0'+
              ' installed='+str(len(observed['selected_installed_libraries']))+' no_export',flush=True)
    builder.require(builder.sha(ar)==inspector_hash,'FULL_RUNTIME_INSPECTOR_CHANGED')
    if material:
        import probe_full_rights_material as rehearsal
        rehearsal.project_actual_material(source,target,audit,sdk,roots,vswhere,installed['msvc'],clean,material/'evidence',material_records,material_links,material)

if __name__=='__main__':
    try:main()
    except (builder.BuildError,builder.review.ReviewError,stock_diag.StockBundleError,rights.ReviewMaterialError,verbose.VerboseLinkError,OSError,ValueError,KeyError,subprocess.SubprocessError) as exc:
        # Only known fixed exception labels, never an upstream path or body.
        if isinstance(exc,(builder.BuildError,builder.review.ReviewError,stock_diag.StockBundleError,rights.ReviewMaterialError,verbose.VerboseLinkError)):print('FULL_GPUI_LINK_PROJECTION_BLOCKED '+str(exc),flush=True)
        else:print('FULL_GPUI_LINK_PROJECTION_BLOCKED '+type(exc).__name__,flush=True)
        raise SystemExit(1)
