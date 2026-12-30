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
import stock_windows_bundle_diagnostic as stock_diag


def run():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--stock-sdk',type=Path);args=p.parse_args()
    assert os.environ.get('RUNNER_OS')=='Windows' and os.environ.get('RUNNER_ENVIRONMENT')=='github-hosted'
    with tempfile.TemporaryDirectory(prefix='rh-cargo-path-',dir=Path(os.environ['RUNNER_TEMP']).resolve()) as temp:
        work=Path(temp).resolve();project=work/'candidate';source=project/'patched-upstream/webrtc-sys-0.4.2';(source/'src').mkdir(parents=True);(project/'src').mkdir()
        (source/'Cargo.toml').write_text('[package]\nname="webrtc-sys"\nversion="0.4.2"\nedition="2021"\n',encoding='utf-8')
        (source/'src/lib.rs').write_text('pub fn inert_fixture() -> u32 { 42 }\n',encoding='utf-8')
        (project/'Cargo.toml').write_text('[package]\nname="rh-path-fixture"\nversion="0.1.0"\nedition="2021"\n[dependencies]\nwebrtc-sys={path="patched-upstream/webrtc-sys-0.4.2"}\n',encoding='utf-8')
        (project/'src/main.rs').write_text('fn main(){ assert_eq!(webrtc_sys::inert_fixture(),42); }\n',encoding='utf-8')
        if args.stock_sdk:
            # Own tiny Rust library only; native archive is bundled into an
            # rlib for inspection, not linked to or run as a desktop program.
            (source/'build.rs').write_text('fn main(){println!("cargo:rustc-link-search=native={}",std::env::var("RH_STOCK_SDK_LIB").unwrap());println!("cargo:rustc-link-lib=static=webrtc");}\n',encoding='utf-8')
            (project/'src/lib.rs').write_text('pub fn inert_fixture() -> u32 { webrtc_sys::inert_fixture() }\n',encoding='utf-8')
        target=work/'cargo-target';env=builder.clean_env(os.environ)
        env.update(CARGO_TARGET_DIR=str(target),CARGO_BUILD_BUILD_DIR=str(target),RUSTFLAGS='-C target-feature=+crt-static',CARGO_PROFILE_RELEASE_DEBUG='0',CARGO_INCREMENTAL='0')
        if args.stock_sdk:env['RH_STOCK_SDK_LIB']=str((args.stock_sdk.resolve()/'lib'))
        cargo=['cargo','+'+builder.RUST];opts={'cwd':project,'env':env,'check':True,'capture_output':True,'text':True,'encoding':'utf-8','timeout':120}
        def call(*cmd):return subprocess.run([*cargo,*cmd],**opts).stdout
        ver=subprocess.run(['rustc','+'+builder.RUST,'-Vv'],**opts).stdout
        assert builder.RUST_COMMIT in ver,'wrong compiler'
        call('generate-lockfile','--offline')
        metadata=call('metadata','--locked','--offline','--format-version','1','--filter-platform',builder.TARGET)
        package_id=review.staged_webrtc_package_id(metadata,project)
        trace=call('rustc','-p','rh-path-fixture',*(['--lib'] if args.stock_sdk else ['--bin','rh-path-fixture']),'--locked','--offline','--release','--target',builder.TARGET,'--message-format=json','--','-C','save-temps=yes')
        rows=[rec for line in trace.splitlines() if line.strip() for rec in [json.loads(line)] if rec.get('reason')=='compiler-artifact' and rec.get('package_id')==package_id and rec.get('target',{}).get('name')=='webrtc_sys']
        assert len(rows)==1 and rows[0]['fresh'] is False
        paths=[Path(n) for n in rows[0]['filenames'] if n.endswith('.rlib')]
        assert len(paths)==1 and paths[0].is_file() and paths[0].resolve()==paths[0]
        if not args.stock_sdk:assert (target/builder.TARGET/'release/rh-path-fixture.exe').is_file(), 'actual release binary missing'
        relative=paths[0].relative_to(target).as_posix()
        print('RH_FINAL_PATH_FIXTURE_ACTUAL '+json.dumps({'compiler':builder.RUST,'relative_rlib':relative,'legacy_deps_exists':(target/builder.TARGET/'release/deps').is_dir(),'size':paths[0].stat().st_size}),flush=True)
        assert review.relayhush_rlib(trace,target,package_id=package_id)==paths[0]
        # The old guard demonstrably failed on this exact actual layout.
        assert not (target/builder.TARGET/'release/deps').is_dir()
        print('RH_FINAL_PATH_FIXTURE_VERIFIED_ACTUAL_CARGO_ARTIFACT',flush=True)
        if args.stock_sdk:
            ar,_=builder.inspector_paths(Path(os.environ['ProgramFiles']))
            alias,bundled_name,member_sha=stock_diag.prove_stock_bundle_member(ar,args.stock_sdk.resolve()/'lib/webrtc.lib',paths[0])
            print('RH_STOCK_TINY_RUST_BUNDLE_PROVEN alias='+alias+' bundled_member='+bundled_name+' member_sha256='+member_sha+' no_export',flush=True)

if __name__=='__main__':run()
