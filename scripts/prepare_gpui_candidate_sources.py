"""Private, hash-bound GPUI source input. Never approves, builds a PE, or packages a release."""
import argparse
import os
from pathlib import Path
import subprocess
import sys
import build_noffmpeg_windows as builder
import prepare_gpui_member_sources as producer

HERE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE/'tools/native-notices'))
import gpui_candidate_sources as selected
import gpui_prepared_inventory as paired
# Fixed coarse public categories only. Never echo exception text, compiler
# logs, paths, notices, URLs or package bodies from the private child.
PREFLIGHT_CODES = frozenset({
    'SOURCE_LOCK_REQUIRES_INDEPENDENT_REAUDIT',
    'WINDOWS_SOURCE_EXPECTATION_REFUSED',
    'STAGE_PREPARATION_REFUSED',
    'WINDOWS_SOURCE_TOOL_FAILURE',
})

def refusal_code(error, phase):
    if type(error) is ValueError and str(error) in {
        'actual application Cargo.lock differs; re-audit exact final feature scope',
        'unreviewed canonical or expanded Cargo lock',
        'unknown source expectation',
    }:
        return 'SOURCE_LOCK_REQUIRES_INDEPENDENT_REAUDIT'
    if phase == 'windows':
        if isinstance(error, subprocess.SubprocessError):
            return 'WINDOWS_SOURCE_TOOL_FAILURE'
        return 'WINDOWS_SOURCE_EXPECTATION_REFUSED'
    return 'STAGE_PREPARATION_REFUSED'


def prepare(source,outer,commit,cache=None):
    if (source.resolve()!=source or outer.resolve()!=outer or source==outer or source.is_relative_to(outer) or
        outer.is_relative_to(source) or outer.exists()):raise ValueError('fresh separate three-source wrapper required')
    if not (source/'.git').exists():raise ValueError('canonical clean Git source required')
    outer.mkdir()
    member=producer.prepare(source,outer/'prepared',commit,cache)
    sealed,record=selected.seal(source,outer,commit)
    if sealed!=member:raise ValueError('different selected Cargo source')
    return sealed,record


def verify_fresh_windows(source,outer,commit,work):
    selected.actual_windows()
    src,_=selected.open_selection(source,outer,commit)
    if (work.resolve()!=work or work.exists() or any(work.is_relative_to(p) or p.is_relative_to(work) for p in (source,outer))):
        raise ValueError('fresh separate source-only verification directory required')
    work.mkdir()
    os.environ['RUSTUP_TOOLCHAIN']=builder.RUST
    os.environ['CARGO_TARGET_DIR']=str(work/'query-target')
    # Preserve the mature, immutable toolchain pin; the release builder re-checks it independently.
    def run(argv,cwd,timeout):
        subprocess.run(argv,cwd=cwd,check=True,timeout=timeout,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    run(['rustup','toolchain','install',builder.RUST,'--profile','minimal','--target',builder.TARGET],source,300)
    version=subprocess.check_output(['rustc','-Vv'],cwd=source,text=True,timeout=15)
    if ('commit-hash: '+builder.RUST_COMMIT not in version.splitlines() or
        'host: '+builder.TARGET not in version.splitlines()):raise ValueError('native original pinned Windows compiler required')
    run(['cargo','fetch','--locked'],source,300)
    os.environ['CARGO_NET_OFFLINE']='true'
    paired.run(source,src.parent,work/'complete-pair')
    selected.verify_platform_input(source,outer,commit,work/'complete-pair/prepared.json')
    print('GPUI_FROZEN_THREE_SOURCE_INPUT_VERIFIED only source, no PE, package or distribution clearance')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('action',choices=['prepare','prepare-and-check-native'])
    p.add_argument('--source',required=True,type=Path);p.add_argument('--outer',required=True,type=Path);p.add_argument('--commit',required=True)
    p.add_argument('--work',type=Path);p.add_argument('--archive-dir',type=Path)
    opt=p.parse_args();source=opt.source.absolute();outer=opt.outer.absolute()
    if opt.action=='prepare-and-check-native':
        phase='prepare'
        try:
            selected.actual_windows()
            if opt.work is None or opt.archive_dir is not None:raise ValueError('fresh private native preflight with unmodified origin archives required')
            member,_=prepare(source,outer,opt.commit,opt.archive_dir)
            phase='windows'
            verify_fresh_windows(source,outer,opt.commit,opt.work.absolute())
        except (ValueError,OSError,KeyError,subprocess.SubprocessError) as error:
            raise SystemExit('GPUI_SOURCE_PREFLIGHT_REFUSED '+refusal_code(error,phase)) from None
    else:
        member,_=prepare(source,outer,opt.commit,opt.archive_dir)
        producer.graph(source,member)
