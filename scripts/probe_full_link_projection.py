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


def private_input_facts(path, limit, role, kind):
    """Fixed role/kind and metadata only; never path, body or upstream data."""
    if role not in {'desktop','server'} or kind not in {'map','rsp'}:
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
    for role in ('desktop','server'):
        raw=private_input_facts(audit/(role+'.map'),rights.MAX_LINK_MAP_TEXT,role,'map')
        rsp=private_input_facts(audit/(role+'_link_inputs.rsp'),16*1024*1024,role,'rsp')
        mapped=rights.normalize_tool_text(raw,roots,linked_map=True)
        print('FULL_LINK_PROJECTION_RSP_SHAPE role='+role+' '+json.dumps(builder.link_input_report_shapes(rsp),sort_keys=True),flush=True)
        rows=rights.rsp_rows(rsp,roots,rights.observe_local)
        observed=builder.link_input_records(builder.read_link_input_report(rsp),installed,
                                            rights.text(raw,rights.MAX_LINK_MAP_TEXT,utf16=True),
                                            desktop=role=='desktop')
        rights.bind_installed_inputs(rows,observed)
        builder.require(len(rights.text(raw,rights.MAX_LINK_MAP_TEXT,utf16=True).splitlines())==len(mapped.decode().splitlines()),
                        'FULL_LINK_PROJECTION_MAP_ROWS')
        print('FULL_GPUI_ACTUAL_HELD_LINK_PROJECTION_PASS role='+role+' map_lines='+str(len(mapped.decode().splitlines()))+
              ' inputs='+str(len(rows))+' retained='+str(len(rows))+' missing=0'+
              ' installed='+str(len(observed['selected_installed_libraries']))+' no_export',flush=True)

if __name__=='__main__':
    try:main()
    except (builder.BuildError,rights.ReviewMaterialError,OSError,ValueError,KeyError,subprocess.SubprocessError) as exc:
        # Only known fixed exception labels, never an upstream path or body.
        if isinstance(exc,(builder.BuildError,rights.ReviewMaterialError)):print('FULL_GPUI_LINK_PROJECTION_BLOCKED '+str(exc),flush=True)
        else:print('FULL_GPUI_LINK_PROJECTION_BLOCKED '+type(exc).__name__,flush=True)
        raise SystemExit(1)
