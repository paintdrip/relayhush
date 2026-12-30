#!/usr/bin/env python3
"""Bounded real pinned Cargo layout probe; own inert Rust only, no SDK or export."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile
import verify_noffmpeg as review
import build_noffmpeg_windows as builder


def run():
    p=argparse.ArgumentParser();p.add_argument('--expect-old-failure',action='store_true');args=p.parse_args()
    assert os.environ.get('RUNNER_OS')=='Windows' and os.environ.get('RUNNER_ENVIRONMENT')=='github-hosted'
    with tempfile.TemporaryDirectory(prefix='rh-cargo-path-',dir=Path(os.environ['RUNNER_TEMP']).resolve()) as temp:
        work=Path(temp).resolve();project=work/'candidate';source=project/'patched-upstream/webrtc-sys-0.4.2';(source/'src').mkdir(parents=True);(project/'src').mkdir()
        (source/'Cargo.toml').write_text('[package]\nname="webrtc-sys"\nversion="0.4.2"\nedition="2021"\n',encoding='utf-8')
        (source/'src/lib.rs').write_text('pub fn inert_fixture() -> u32 { 42 }\n',encoding='utf-8')
        (project/'Cargo.toml').write_text('[package]\nname="rh-path-fixture"\nversion="0.1.0"\nedition="2021"\n[dependencies]\nwebrtc-sys={path="patched-upstream/webrtc-sys-0.4.2"}\n',encoding='utf-8')
        (project/'src/main.rs').write_text('fn main(){ assert_eq!(webrtc_sys::inert_fixture(),42); }\n',encoding='utf-8')
        target=work/'cargo-target';env=builder.clean_env(os.environ)
        env.update(CARGO_TARGET_DIR=str(target),RUSTFLAGS='-C target-feature=+crt-static',CARGO_PROFILE_RELEASE_DEBUG='0',CARGO_INCREMENTAL='0')
        cargo=['cargo','+'+builder.RUST];opts={'cwd':project,'env':env,'check':True,'capture_output':True,'text':True,'encoding':'utf-8','timeout':120}
        def call(*cmd):return subprocess.run([*cargo,*cmd],**opts).stdout
        ver=subprocess.run(['rustc','+'+builder.RUST,'-Vv'],**opts).stdout
        assert builder.RUST_COMMIT in ver,'wrong compiler'
        call('generate-lockfile','--offline')
        metadata=call('metadata','--locked','--offline','--format-version','1','--filter-platform',builder.TARGET)
        package_id=review.staged_webrtc_package_id(metadata,project)
        trace=call('rustc','-p','rh-path-fixture','--bin','rh-path-fixture','--locked','--offline','--release','--target',builder.TARGET,'--message-format=json','--','-C','save-temps=yes')
        rows=[rec for line in trace.splitlines() if line.strip() for rec in [json.loads(line)] if rec.get('reason')=='compiler-artifact' and rec.get('package_id')==package_id and rec.get('target',{}).get('name')=='webrtc_sys']
        assert len(rows)==1 and rows[0]['fresh'] is False
        paths=[Path(n) for n in rows[0]['filenames'] if n.endswith('.rlib')]
        assert len(paths)==1 and paths[0].is_file() and paths[0].resolve()==paths[0]
        assert (target/builder.TARGET/'release/rh-path-fixture.exe').is_file(), 'actual release binary missing'
        relative=paths[0].relative_to(target).as_posix()
        print('RH_FINAL_PATH_FIXTURE_ACTUAL '+json.dumps({'compiler':builder.RUST,'relative_rlib':relative,'legacy_deps_exists':(target/builder.TARGET/'release/deps').is_dir(),'size':paths[0].stat().st_size}),flush=True)
        if args.expect_old_failure:
            try:review.relayhush_rlib(trace,target,package_id=package_id)
            except review.ReviewError as exc:
                assert str(exc)=='fresh release deps root absent or redirected',str(exc)
                print('RH_FINAL_PATH_FIXTURE_OLD_REJECTION_REPRODUCED',flush=True)
            else:raise AssertionError('old rejection was not reproduced')
        else:
            assert review.relayhush_rlib(trace,target,package_id=package_id)==paths[0]
            print('RH_FINAL_PATH_FIXTURE_VERIFIED_ACTUAL_CARGO_ARTIFACT',flush=True)

if __name__=='__main__':run()
