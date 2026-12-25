#!/usr/bin/env python3
"""Prepare an exact *local* checkout for a future build; no network, sync or compilation."""
import argparse
import hashlib
from pathlib import Path
import subprocess
from verify_noffmpeg import EXPECTED

SDK_SHA='ae1248c55a7c42d5f0abc403f87a3b35e1ef3bb6'
WEBRTC_SHA='a6e44487fb2a1bf9d6e741fe25cb21d21d478215'
GCLIENT_SHA='a94038969a7af34269a710d9511bf5257955fa5393e86ebf7398dda5d130b157'
WINDOWS_SCRIPT_SHA='a156e561fc08ad9d765d8d7d669622a2563c2b8e85f31de3d57b2df505c6ab1d'
DEPS_SHA='dcf605b64a79a0ea7808b13bd9373a57d3bb441cb00436292ab865485a5ffdd3'

def sha(data): return hashlib.sha256(data).hexdigest()

def pin_gclient(data):
    if sha(data)!=GCLIENT_SHA:raise ValueError('unrecognized upstream .gclient')
    old=b'@m150_release';new=b'@'+WEBRTC_SHA.encode('ascii')
    if data.count(old)!=1:raise ValueError('unexpected upstream revision syntax')
    return data.replace(old,new)+b'\ntarget_os = ["win"]\n'

def gn_args(): return '\n'.join(f'{k} = {v}' for k,v in EXPECTED.items())+'\n'

def git_head(path):
    return subprocess.check_output(['git','-C',str(path),'rev-parse','HEAD'],text=True,timeout=10).strip()

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('sdk_checkout',type=Path);p.add_argument('--verify-synced-source',action='store_true');a=p.parse_args()
    root=a.sdk_checkout.resolve();work=root/'webrtc-sys/libwebrtc';gclient=work/'.gclient'
    try:
        if git_head(root)!=SDK_SHA: raise ValueError('wrong official SDK release commit')
        if sha((work/'build_windows.cmd').read_bytes().replace(b'\r\n',b'\n'))!=WINDOWS_SCRIPT_SHA: raise ValueError('upstream script changed')
        tracked_gclient=subprocess.check_output(['git','-C',str(root),'show','HEAD:webrtc-sys/libwebrtc/.gclient'],timeout=10).replace(b'\r\n',b'\n')
        expected_pinned=pin_gclient(tracked_gclient)
        argfile=work/'relayhush-noffmpeg.args.gn'
        if a.verify_synced_source:
            if gclient.read_bytes().replace(b'\r\n',b'\n')!=expected_pinned:raise ValueError('pinned gclient config changed')
            if argfile.read_text(encoding='utf-8')!=gn_args():raise ValueError('pinned GN arg file changed')
            diff=subprocess.check_output(['git','-C',str(root),'diff','--name-only','HEAD','--','webrtc-sys/libwebrtc/patches'],text=True,timeout=10)
            if diff.strip():raise ValueError('official upstream patch files changed')
            if git_head(work/'src')!=WEBRTC_SHA:raise ValueError('wrong WebRTC source commit')
            if sha((work/'src/DEPS').read_bytes().replace(b'\r\n',b'\n'))!=DEPS_SHA:raise ValueError('DEPS mismatch')
            if subprocess.check_output(['git','-C',str(work/'src'),'status','--porcelain','--untracked-files=no'],text=True,timeout=10).strip():raise ValueError('unexpected tracked source edits before official patches')
            print('Source, DEPS, candidate args and official patch file provenance verified. Still verify all gclient revinfo, toolchain and dependency closure.')
            return 0
        if subprocess.check_output(['git','-C',str(root),'status','--porcelain','--untracked-files=normal'],text=True,timeout=10).strip():raise ValueError('fresh unmodified dedicated SDK checkout required')
        original=gclient.read_bytes().replace(b'\r\n',b'\n');pinned=pin_gclient(original)
        if pinned!=expected_pinned:raise ValueError('upstream gclient provenance mismatch')
        if (work/'src').exists() or argfile.exists():raise ValueError('fresh dedicated source checkout required')
        with argfile.open('x',encoding='utf-8',newline='\n') as f:f.write(gn_args())
        gclient.write_bytes(pinned)
        print('Pinned local .gclient and generated GN args. No build performed.')
        return 0
    except (ValueError,OSError,subprocess.SubprocessError) as e:
        print('PREPARATION FAILED:',str(e) if isinstance(e,ValueError) else type(e).__name__);return 1
if __name__=='__main__':raise SystemExit(main())
