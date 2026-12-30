#!/usr/bin/env python3
"""Ordinary exact custom archive source facts; no device/PE/package/review approval."""
import argparse
import collections
import json
import os
from pathlib import Path
import sys
import subprocess
import build_noffmpeg_windows as builder
import native_archive_projection as archive_projection
from final_artifact_root import artifact_root


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',required=True,type=Path);args=p.parse_args()
    source=builder.verify_archive_diagnostic_checkout(os.environ,sys.platform,child=True);root=artifact_root(source,os.environ['GITHUB_RUN_ID'])
    builder.require(args.root.resolve()==root and root.is_dir(),'ORDINARY_ARCHIVE_DIAGNOSTIC_ROOT')
    details=[];archive=archive_projection.validate(archive_projection.project(root,diagnostic=lambda row:details.append(row)))
    print('RH_CUSTOM_ARCHIVE_PROJECTION '+json.dumps({'rows':len(archive['rows']),'redacted_count':archive['redacted_count'],'complete':archive['complete'],'archive':archive.get('archive'),'raw':archive.get('raw'),'coff_directory':archive.get('coff_second_linker_member_sha256'),'reason_counts':dict(collections.Counter(r.get('reason') for r in archive['rows'] if r['redacted']))},sort_keys=True),flush=True)
    for row in details[:120]:print('RH_CUSTOM_ARCHIVE_REDACTION '+json.dumps(row,sort_keys=True),flush=True)
    for member in sorted(builder.review.exact_bundle_sources()):
        matches=[row for row in archive['rows'] if row['member']==member]
        if len(matches)==1 and not matches[0]['redacted']:print('RH_CUSTOM_ARCHIVE_SELECTED_MEMBER '+json.dumps(matches[0],sort_keys=True),flush=True)
    # Use the exact same independent GN/notice/source closure function as
    # the final candidate collector, with its normal isolated clean child env.
    sys.path.insert(0,str(source/'tools/native-notices'))
    import native_package_evidence as collector
    private=root.parent/(root.name+'-ordinary-archive-review');builder.require(not private.exists(),'ORDINARY_ARCHIVE_REVIEW_ROOT_NOT_FRESH');private.mkdir();notices=private/'notice-material';notices.mkdir()
    # Independently reproduce old ambient invocation before the verified
    # exact-context query. Only metadata and semantic equality, never stderr
    # text or private runner paths, leave this hosted process.
    try:
        src=root/'sdk/webrtc-sys/libwebrtc/src';gn=builder.synced_gn(src)
        old=subprocess.run([str(gn),'desc','--format=json',str(src/'out-rh-nf'),'*'],cwd=src,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=240,check=False)
        old_equal=old.returncode==0 and json.loads(old.stdout,object_pairs_hook=collector.no_duplicates)==collector.read_json(root/'evidence/gn-default.json')
        print('RH_CUSTOM_GN_LEGACY_CONTEXT_DIAGNOSTIC '+json.dumps({'exit':old.returncode,'status':'same-actual-graph' if old_equal else 'different-or-failed','stdout_size':len(old.stdout),'stdout_sha256':archive_projection.sha_bytes(old.stdout),'stderr_size':len(old.stderr),'stderr_sha256':archive_projection.sha_bytes(old.stderr)},sort_keys=True),flush=True)
    except (OSError,ValueError,subprocess.SubprocessError,builder.BuildError) as exc:print('RH_CUSTOM_GN_LEGACY_CONTEXT_DIAGNOSTIC '+json.dumps({'status':'blocked','error_class':type(exc).__name__},sort_keys=True),flush=True)
    records={};actual={'hard_blockers':[],'review_decisions':[]}
    reference=collector.read_json(collector.REFERENCE)
    collector.collect_native_graph(source,root,private,notices,root/'evidence/gn-default.json',reference,actual,records,emit=False)
    index=private/'gn-target-source-inventory.json'
    source_index=collector.read_json(index) if index.is_file() else {}
    classification=collector.ordinary_reference_diagnostics(reference,actual,source_index)
    print('RH_CUSTOM_GN_COLLECTOR_RESULT '+json.dumps({'diagnostic':actual.get('native_graph_diagnostic'),'graphs':actual.get('actual_graphs',{}),'source_count':actual.get('gn_source_count',0),'source_index_sha256':actual.get('gn_target_source_inventory_sha256'),'notice_count':len(actual.get('native_notices',[])),'notice_headings':actual.get('generated_notice_headings',[]),'native_notices_sha256':archive_projection.sha_bytes(json.dumps(actual.get('native_notices',[]),sort_keys=True,separators=(',',':')).encode()),'hard_blocker_count':len(actual['hard_blockers']),'blocker_classification':classification,'private_blocker_hashes':[archive_projection.sha_bytes(x.encode()) for x in actual['hard_blockers']]},sort_keys=True),flush=True)
    # The independent old expected-reference differences remain blockers for
    # final rights. This ordinary diagnostic only proves complete factual
    # archive, repeated graph and source/notice construction; no waiver.
    complete=archive['complete'] and actual.get('native_graph_diagnostic',{}).get('status')=='complete' and len(actual.get('actual_graphs',{}))==2 and actual.get('gn_source_count',0)>0 and bool(actual.get('gn_target_source_inventory_sha256')) and bool(actual.get('native_notices')) and classification['only_expected_reference_deltas']
    if complete:print('RH_CUSTOM_ARCHIVE_GRAPH_DIAGNOSTIC_COMPLETE factual_only no_runtime_or_rights_approval',flush=True);return 0
    return 1

if __name__=='__main__':
    try:raise SystemExit(main())
    except (builder.BuildError,archive_projection.ProjectionError,OSError,ValueError,KeyError) as exc:
        print('RH_CUSTOM_ARCHIVE_GRAPH_BLOCKED '+(str(exc) if isinstance(exc,(builder.BuildError,archive_projection.ProjectionError)) else type(exc).__name__),flush=True);raise SystemExit(1)
