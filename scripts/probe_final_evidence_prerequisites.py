#!/usr/bin/env python3
"""Ordinary hosted fixture: actual cross-edition shell and pinned Rust docs; no SDK."""
import json,os,subprocess,tempfile,time
from pathlib import Path
import build_noffmpeg_windows as builder
import final_evidence_preflight as prereq


def legacy_hash_failure(facts):
    return (facts['exit'] == 1 and facts['command_not_found'] is True and
            facts['known_missing_command'] == 'Get-FileHash' and
            facts['phases'] == ['RH_PS_STAGE inert-Get-FileHash'])


def main():
    project=prereq.ordinary_checkout();temp=Path(os.environ['RUNNER_TEMP']).resolve();env=builder.clean_env(os.environ)
    old,red=prereq.powershell_probe(project,temp,env,fixed=False)
    print('RH_ORDINARY_POWERSHELL_LEGACY '+json.dumps(red,sort_keys=True),flush=True)
    prereq.require(not old and legacy_hash_failure(red),'ORDINARY_POWERSHELL_LEGACY_FAILURE_NOT_REPRODUCED')
    fixed,green=prereq.powershell_probe(project,temp,env,fixed=True)
    print('RH_ORDINARY_POWERSHELL_FIXED '+json.dumps(green,sort_keys=True),flush=True)
    prereq.require(fixed,'ORDINARY_POWERSHELL_FIXED_NOT_OBSERVED')
    with tempfile.TemporaryDirectory(prefix='rh-rustup-minimal-',dir=temp) as d:
        child=dict(env,RUSTUP_HOME=str(Path(d).resolve()))
        subprocess.run(prereq.rust_install_args(with_docs=False),cwd=project,env=child,stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=True,timeout=300)
        before,root=prereq.rust_version_and_root(child)
        minimal=prereq.rust_notice_files(root)
        prereq.require(root.is_relative_to(Path(d).resolve()), 'ORDINARY_RUST_MINIMAL_SYSROOT')
        prereq.require(not any((root/'share/doc/rust/html'/name).exists() for name in minimal),
                       'ORDINARY_RUST_LEGACY_PATH_UNEXPECTED')
        print('RH_ORDINARY_PINNED_RUST_MINIMAL_ORIGINALS old_html_path_absent '+json.dumps(minimal,sort_keys=True),flush=True)
        facts=prereq.install_rust_notices(project,child,time.monotonic()+300)
        after,new_root=prereq.rust_version_and_root(child)
        prereq.require(before==after and root==new_root and prereq.rust_notice_files(root)==facts==minimal,'ORDINARY_RUST_COMPILER_OR_NOTICE_CHANGED')
        prereq.require((root/'share/doc/rust/html/index.html').is_file(), 'ORDINARY_RUST_DOCS_NOT_INSTALLED')
        print('RH_ORDINARY_RUST_DOCS_UNCHANGED_ORIGINALS '+json.dumps({'compiler_commit':builder.RUST_COMMIT,'files':facts},sort_keys=True),flush=True)
    print('RH_ORDINARY_FINAL_PREREQUISITES_PASS no_sdk_no_package_no_export',flush=True)

if __name__=='__main__':raise SystemExit(prereq.run_ordinary_probe(main,'RH_ORDINARY_PREREQUISITES'))
