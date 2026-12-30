#!/usr/bin/env python3
"""Exercise the actual final link-report preflight without a native SDK or export."""
import os
from pathlib import Path
import sys
import tempfile
import build_noffmpeg_windows as builder
import rights_review_material as rights


def main():
    e=os.environ
    builder.require(sys.platform=='win32' and all(e.get(k)==v for k,v in {'GITHUB_ACTIONS':'true','RUNNER_OS':'Windows','RUNNER_ENVIRONMENT':'github-hosted','GITHUB_REPOSITORY':'paintdrip/relayhush','GITHUB_RUN_ATTEMPT':'1'}.items()) and e.get('GITHUB_EVENT_NAME') in {'pull_request','workflow_dispatch'},'MSVC_PROBE_SCOPE')
    temp=Path(e['RUNNER_TEMP']).resolve()
    with tempfile.TemporaryDirectory(prefix='rh-link-fixture-',dir=temp) as td:
        root=Path(td).resolve();(root/'evidence').mkdir()
        r=builder.Runner(root,temp,builder.clean_env(e))
        vswhere=builder.locate(Path(e['ProgramFiles(x86)'])/'Microsoft Visual Studio/Installer/vswhere.exe')
        vs_out=r.run('fixture_vs_install',[vswhere,'-latest','-products','*','-version','[17.0,18.0)','-requires','Microsoft.VisualStudio.Component.VC.Tools.x86.x64','-property','installationPath'],seconds=30)
        linker,_=builder.msvc_release_tools(Path(vs_out.read_text(encoding='utf-8-sig').strip()))
        fixture,rsp,map_file=builder.msvc_link_input_preflight(r,linker)
        roots={'build':fixture}
        raw=map_file.read_bytes()
        mapped=rights.normalize_tool_text(raw,roots)
        rows=rights.rsp_rows(rsp.read_bytes(),roots,rights.observe_local)
        builder.require(len(rows)==2 and all(row['status']=='retained-and-hashed' for row in rows) and
                        len(rights.text(raw,rights.MAX_TOOL_TEXT,utf16=True).splitlines())==len(mapped.decode().splitlines()),
                        'MSVC_RIGHTS_PROJECTION_FIXTURE_ROWS')
        print('MSVC_RIGHTS_TEXT_PROJECTION_ACTUAL_FIXTURE_PASS input_rows=2 map_lines='+str(len(mapped.decode().splitlines()))+' no_export',flush=True)
    print('MSVC_FINAL_LINK_INPUT_PREFLIGHT_PASS actual_x64_two_objects_no_sdk_no_export',flush=True)

if __name__=='__main__':main()
