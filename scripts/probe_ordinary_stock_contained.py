#!/usr/bin/env python3
"""Ordinary exact held stock diagnostic only, never custom-package evidence."""
import argparse,json,os,time
from pathlib import Path
import build_noffmpeg_windows as builder
import final_evidence_preflight as prereq
import final_native_candidate as final
import final_windows_media_evidence as contained


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('target','audit','sdk'):p.add_argument('--'+key,type=Path,required=True)
    x=p.parse_args();source=prereq.ordinary_checkout();temp=Path(os.environ['RUNNER_TEMP']).resolve();target=x.target.resolve();audit=x.audit.resolve();sdk=x.sdk.resolve()
    prereq.require(target==temp/'real-member-target' and audit==temp/'gpui-closed-source-audit' and sdk==temp/'relayhush-webrtc/win-x64-release','ORDINARY_STOCK_CONTAINED_PATHS')
    import stock_windows_bundle_diagnostic as stock
    lib=sdk/'lib/webrtc.lib';prereq.require(builder.sha(lib)==stock.STOCK_ARCHIVE_SHA,'ORDINARY_STOCK_CONTAINED_SDK_IDENTITY')
    pe=target/builder.TARGET/'release';desktop=final.regular(pe/'relayhush-desktop.exe');server=final.regular(pe/'relayhush-server.exe')
    for role,exe,features in [('desktop',desktop,final.FINAL_FEATURES),('server',server,final.FINAL_SERVER_FEATURES)]:
        final.check_compiled_artifact(final.regular(audit/(role+'-artifacts.jsonl')).read_text(encoding='utf-8-sig'),exe,role,features)
    pins=final.executable_records(desktop,server);(target/'evidence').mkdir()
    checks=contained.run_ordinary_stock_contained_media(source,target,desktop,server,pins,time.monotonic()+18*60)
    print('RH_ORDINARY_STOCK_CONTAINED_RESULT '+json.dumps({key:value['status'] for key,value in checks.items()},sort_keys=True),flush=True)
    prereq.require(set(checks)==set(contained.RUNTIME_KEYS) and all(v['status']=='passed' for v in checks.values()),'ORDINARY_STOCK_CONTAINED_RUNTIME_FAILED')
    final.require_same_bytes(pins,desktop,server)
    report=contained.regular(target/'evidence/final-windows-contained-media.json')
    print('RH_ORDINARY_STOCK_CONTAINED_PASS evidence_sha256='+contained.sha(report)+' no_package_no_export_no_custom_rights',flush=True)

if __name__=='__main__':raise SystemExit(prereq.run_ordinary_probe(main,'RH_ORDINARY_STOCK_CONTAINED'))
