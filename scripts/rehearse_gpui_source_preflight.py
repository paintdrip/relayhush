"""Exercise only the production source-input routine on a normal Windows PR runner.

No reserved ref operation, codec build, executable, package, signed decision or artifact export.
The same clean child environment, independent Windows Cargo model and bounded deadline apply.
"""
import argparse
import os
from pathlib import Path
import re
import subprocess
import sys
import time

import final_native_candidate as final
import prepare_gpui_candidate_sources as route

paired=route.paired
selected=route.selected

def ordinary_base(source,commit,env):
    event=env.get('GITHUB_EVENT_NAME','');ref=env.get('GITHUB_REF','')
    ordinary=(event=='pull_request' and re.fullmatch(r'refs/pull/[1-9][0-9]{0,8}/merge',ref) or
              event=='workflow_dispatch' and ref=='refs/heads/media-release-integration-20261228')
    if (not ordinary or env.get('GITHUB_REPOSITORY')!='paintdrip/relayhush' or
        not re.fullmatch('[0-9a-f]{40}',commit) or env.get('GITHUB_SHA')!=commit):
        raise ValueError('ordinary checkout required')
    temp=Path(env.get('RUNNER_TEMP',''));workspace=Path(env.get('GITHUB_WORKSPACE',''))
    if (not temp.is_absolute() or temp.resolve()!=temp or not temp.is_dir() or source.resolve()!=source or
        workspace!=source or not workspace.is_dir() or temp.is_relative_to(source) or source.is_relative_to(temp)):
        raise ValueError('distinct ordinary workspace and runner temporary directory required')
    root=temp/'gpui-ordinary-input'
    if root.exists() or root.is_symlink():raise ValueError('ordinary scratch prefix already occupied')
    return root

def run(source,commit):
    selected.actual_windows()
    root=ordinary_base(source,commit,os.environ)
    if final.git(source,'rev-parse','HEAD')!=commit:raise ValueError('different checked-out revision')
    tree=final.git(source,'rev-parse','HEAD^{tree}')
    if not re.fullmatch('[0-9a-f]{40}',tree):raise ValueError('invalid Git tree')
    start=time.monotonic()
    stage,receipt=final.stage_member_source(source,root,{'commit':commit,'tree':tree},start+13*60)
    outer=root.with_name(root.name+'-source-stage')
    work=root.with_name(root.name+'-source-only-inventory')/'complete-pair'
    if (stage!=outer/'prepared/source' or receipt!=outer/'candidate-source.json' or
        selected.read_json(receipt.read_bytes()).get('release_clearance') is not False):
        raise ValueError('mismatched or non-source-only receipt')
    before=selected.read_json(selected.path(work,'original.json').read_bytes())
    after=selected.read_json(selected.path(work,'prepared.json').read_bytes())
    count,changed=paired.compare(before,after)
    if (len(before['packages']),count,changed,len(after['workspace']),after['blockers'])!=(435,433,3,7,[]):
        raise ValueError('different complete native source observation')
    print(f'GPUI_ORDINARY_BOUNDED_SOURCE_ENTRY elapsed_seconds={round(time.monotonic()-start)} identical_clean_source_preflight=true original_registry=435 prepared_registry=433 workspace=7 modified=3 no_SDK_PE_package_or_authorization',flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--source',required=True,type=Path);p.add_argument('--commit',required=True)
    opt=p.parse_args()
    try:run(opt.source.absolute(),opt.commit)
    except subprocess.TimeoutExpired:raise SystemExit('FAIL_GPUI_ORDINARY_BOUNDED_SOURCE_TIMEOUT') from None
    except (OSError,ValueError,KeyError,subprocess.SubprocessError,final.FinalError) as err:
        code=str(err) if type(err) is final.FinalError and re.fullmatch(r'FINAL_[A-Z0-9_]+',str(err)) else 'SOURCE_INPUT_REFUSED'
        raise SystemExit('FAIL_GPUI_ORDINARY_BOUNDED_'+code) from None
