#!/usr/bin/env python3
"""Compare independently generated actual candidate evidence to an explicit review lock.
This is a technical consistency check, never a distribution authorization."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys
import inventory

# These files have to be generated from the same clean build. A human reviewer
# must inspect the raw files and bind them into a lock; no auto-generating approval.
REQUIRED={'cargo-inventory.json','cargo-build-messages.jsonl','source-revisions.json',
          'gn-args.txt','gn-webrtc-deps.txt','gn-default-deps.txt','webrtc.ninja',
          'desktop_capture.ninja','archive-members.txt','archive-symbols.txt','sdk-LICENSE.md',
          'desktop-map.txt','desktop-headers.txt','desktop-imports.txt','desktop-dependents.txt',
          'server-map.txt','server-headers.txt','server-imports.txt','server-dependents.txt',
          'sdk-sha256.txt','executables-sha256.txt','rust-toolchain-notices-sha256.txt'}
FORBIDDEN=re.compile(r'(?i)(?<![a-z0-9])(?:lib)?(?:ffmpeg|openh264|avcodec|avformat|avutil|swresample|swscale|avfilter|avdevice)(?![a-z0-9])')
def require(c,m): inventory.require(c,m)
def check(root,lock,expected_graph):
    require(lock.get('status')=='independently-reviewed-technical-evidence', 'missing independent technical lock')
    rows=lock.get('files',{})
    require(set(rows)==REQUIRED, 'evidence file set incomplete/unexpected')
    for name,digest in rows.items():
        p=inventory.common.checked_file(root,name)
        require(re.fullmatch('[a-f0-9]{64}',digest) and inventory.sha(p.read_bytes())==digest and p.stat().st_size>0, 'evidence hash/content mismatch: '+name)
    actual=json.loads((root/'cargo-inventory.json').read_text(encoding='utf-8'))
    require(actual.get('host')==inventory.TARGET and actual.get('target')==inventory.TARGET and actual.get('feature')=='voice-vp8-only' and not actual.get('blockers'), 'not unblocked actual Windows native inventory')
    fields=('packages','workspace','cargo_lock_sha256','rust_commit','feature','target')
    require(all(actual.get(field)==expected_graph.get(field) for field in fields),'actual target graph/features/source evidence differs from independently calculated model')
    # Linkers can pull in static libraries not listed in PE imports; all of
    # these must be inspected. Do not waive a match using a permissive DLL list.
    for name in ('gn-webrtc-deps.txt','gn-default-deps.txt','webrtc.ninja','desktop_capture.ninja','archive-members.txt','archive-symbols.txt','desktop-map.txt','server-map.txt','desktop-imports.txt','server-imports.txt'):
        text=(root/name).read_text(encoding='utf-8-sig')
        require(not FORBIDDEN.search(text), 'forbidden component marker: '+name)
    sdk_license=(root/'sdk-LICENSE.md').read_text(encoding='utf-8-sig')
    headings=[h.strip() for h in re.findall(r'^# ([^\r\n]+)',sdk_license,re.M)]
    require(headings and len(headings)==len(set(headings)) and set(headings)==set(lock.get('reviewed_notice_headings',[])), 'native notice section inventory mismatch')
    require({'WebRTC','Opus','libvpx'} <= set(headings) or {'webrtc','opus','libvpx'} <= {h.lower() for h in headings}, 'required native codec notices missing')
    require(not any(FORBIDDEN.search(h) for h in headings),'forbidden native notice heading')
    # No release from a synthetic heading list. Independent reviewer must map
    # every generated component to its actual pinned source and obligations.
    mapping=lock.get('native_components',{})
    require(set(mapping)==set(headings) and all(v.get('revision') and v.get('source') and v.get('license') and v.get('obligations') for v in mapping.values()),'native component/source/obligation mapping incomplete')
    # Compiled artifact logs are required because cargo tree is not an exact build trace.
    extern=set()
    workspace=set()
    for line in (root/'cargo-build-messages.jsonl').read_text(encoding='utf-8').splitlines():
        try: row=json.loads(line)
        except json.JSONDecodeError:continue # Cargo command's stderr progress, not an artifact
        if row.get('reason')!='compiler-artifact':continue
        aid=row['package_id']
        if aid.startswith('registry+https://github.com/rust-lang/crates.io-index#'):
            extern.add(aid.split('#',1)[1])
        elif aid.startswith('path+file:'):
            fragment=aid.split('#',1)[1]
            workspace.add(fragment)
        else:raise ValueError('unknown compiler-artifact source: '+aid)
    expected={f"{p['name']}@{p['version']}" for p in actual['packages']}
    require(extern==expected,'compiled registry IDs differ from normal/build resolver: '+str(sorted(extern^expected)))
    require(workspace,'missing local compiler artifacts')
    # Native DLL import allowlist is evidence-specific, not widened global text guard.
    for role in ('desktop','server'):
        dep=(root/f'{role}-dependents.txt').read_text(encoding='utf-8-sig')
        imp=(root/f'{role}-imports.txt').read_text(encoding='utf-8-sig')
        from verify_pe_imports import dlls
        names=dlls(dep)|dlls(imp)
        require(names==set(lock.get('reviewed_dlls',{}).get(role,[])),f'{role} actual PE DLL list differs')
    print('Independent review lock/evidence consistency PASSED; legal, patent, media/device and publication gates remain external.')

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--evidence',type=Path,required=True);p.add_argument('--review-lock',type=Path,required=True);p.add_argument('--expected-graph',type=Path,required=True)
    a=p.parse_args()
    check(a.evidence.resolve(),json.loads(a.review_lock.read_text()),json.loads(a.expected_graph.read_text()))
if __name__=='__main__':main()
