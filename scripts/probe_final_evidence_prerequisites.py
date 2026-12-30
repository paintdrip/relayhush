#!/usr/bin/env python3
"""Ordinary hosted fixture: actual cross-edition shell and pinned Rust docs; no SDK."""
import json,os,subprocess,tempfile,time
from pathlib import Path
import build_noffmpeg_windows as builder
import final_evidence_preflight as prereq


def main():
    project=prereq.ordinary_checkout();temp=Path(os.environ['RUNNER_TEMP']).resolve();env=builder.clean_env(os.environ)
    old,red=prereq.powershell_probe(project,temp,env,fixed=False)
    print('RH_ORDINARY_POWERSHELL_LEGACY '+json.dumps(red,sort_keys=True),flush=True)
    prereq.require(not old and red['command_not_found'],'ORDINARY_POWERSHELL_LEGACY_FAILURE_NOT_REPRODUCED')
    fixed,green=prereq.powershell_probe(project,temp,env,fixed=True)
    print('RH_ORDINARY_POWERSHELL_FIXED '+json.dumps(green,sort_keys=True),flush=True)
    prereq.require(fixed,'ORDINARY_POWERSHELL_FIXED_NOT_OBSERVED')
    with tempfile.TemporaryDirectory(prefix='rh-rustup-minimal-',dir=temp) as d:
        child=dict(env,RUSTUP_HOME=str(Path(d).resolve()))
        subprocess.run(prereq.rust_install_args(with_docs=False),cwd=project,env=child,stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=True,timeout=300)
        before,root=prereq.rust_version_and_root(child)
        try:prereq.rust_notice_files(root)
        except prereq.PreflightError as exc:
            prereq.require(str(exc)=='PINNED_RUST_COPYRIGHT_ORIGINAL_MISSING:COPYRIGHT-library.html','ORDINARY_RUST_MINIMAL_WRONG_FAILURE')
            print('RH_ORDINARY_PINNED_RUST_MINIMAL_MISSING COPYRIGHT-library.html',flush=True)
        else:raise prereq.PreflightError('ORDINARY_RUST_MINIMAL_FAILURE_NOT_REPRODUCED')
        facts=prereq.install_rust_notices(project,child,time.monotonic()+300)
        after,root=prereq.rust_version_and_root(child)
        prereq.require(before==after and prereq.rust_notice_files(root)==facts,'ORDINARY_RUST_COMPILER_OR_NOTICE_CHANGED')
        print('RH_ORDINARY_RUST_DOCS_FIXED '+json.dumps({'compiler_commit':builder.RUST_COMMIT,'files':facts},sort_keys=True),flush=True)
    print('RH_ORDINARY_FINAL_PREREQUISITES_PASS no_sdk_no_package_no_export',flush=True)

if __name__=='__main__':main()
