#!/usr/bin/env python3
"""One fresh, bounded Windows SDK-only source diagnostic. No RTC, Rust app or release."""
import argparse,hashlib,json,os
from pathlib import Path
import re,subprocess,sys,time

import build_noffmpeg_windows as builder
import final_native_review_rendezvous as typed

REPO='paintdrip/relayhush'
REF=builder.PRELIMINARY_REF
AUDIT_SHA='e30f75dfd1c6963b3ab017c68e7efd58a24d49a7'
AUDITOR_FILE_SHA256='b8b2ca372f5c38a16393c8f29070218c5e8dcdcec4af9f4e513bd115a79c7c97'
AUDIT_URL='https://github.com/paintdrip/relayhush.git'
ARTIFACT='preliminary-native-sdk-evidence-json'

class PreliminaryError(Exception):pass
def require(c,msg):
    if not c:raise PreliminaryError(msg)

def check_scope(env,event,head,expected,platform):
    required={'GITHUB_ACTIONS':'true','RUNNER_OS':'Windows','RUNNER_ENVIRONMENT':'github-hosted','GITHUB_REPOSITORY':REPO,'GITHUB_REF':REF,'GITHUB_EVENT_NAME':'push','GITHUB_RUN_ATTEMPT':'1','GITHUB_ACTOR':'paintdrip'}
    require(platform=='win32' and all(env.get(k)==v for k,v in required.items()),'PRELIMINARY_SCOPE_REFUSED')
    require(re.fullmatch(r'[0-9a-f]{40}',expected) and env.get('GITHUB_SHA')==expected==head,'PRELIMINARY_SHA_MISMATCH')
    require(re.fullmatch(r'\d+',env.get('GITHUB_RUN_ID','')),'PRELIMINARY_RUN_ID')
    require(event.get('ref')==REF and event.get('before')=='0'*40 and event.get('after')==expected and event.get('created') is True and event.get('forced') is False and event.get('deleted') is False and event.get('repository',{}).get('full_name')==REPO,'PRELIMINARY_FIRST_CREATION_ONLY')

def git(project,*args):
    return subprocess.check_output(['git','-C',str(project),*args],env=builder.clean_env(os.environ),timeout=30).decode('utf-8').strip()

def identity(project,expected):
    check_scope(os.environ,json.loads(Path(os.environ['GITHUB_EVENT_PATH']).read_text(encoding='utf-8-sig')),git(project,'rev-parse','HEAD'),expected,sys.platform)
    require(not git(project,'status','--porcelain','--untracked-files=normal'),'PRELIMINARY_SOURCE_DIRTY')
    return {'repository':REPO,'ref':REF,'commit':expected,'tree':git(project,'rev-parse','HEAD^{tree}'),'run_id':os.environ['GITHUB_RUN_ID'],'attempt':'1'}

def evidence_summary(root,source,inventory,screen_pass):
    actual=typed.read_json(inventory)
    require(actual.get('checkout')==source['commit'],'PRELIMINARY_AUDIT_SOURCE_MISMATCH')
    ev=root/'evidence';sdk=root/'custom-sdk'
    headings=re.findall(r'^# ([A-Za-z0-9_.-]+)\s*$',typed.regular(sdk/'LICENSE.md').read_text(encoding='utf-8-sig'),re.M)
    require(bool(headings),'PRELIMINARY_GENERATED_NOTICE_HEADINGS')
    actual_headings=actual.get('generated_notice_headings')
    if actual_headings:require(actual_headings==headings,'PRELIMINARY_NOTICE_HEADING_DISAGREEMENT')
    graphs={typed.relative(k):{'sha256':typed.hex64(v['sha256']),'targets':typed.count(v['targets'])} for k,v in actual.get('actual_graphs',{}).items()}
    gn={}
    source_index=inventory.parent/'gn-target-source-inventory.json'
    if source_index.is_file():gn=typed.gn_rows(typed.read_json(ev/'gn-default.json'),typed.read_json(source_index))
    if screen_pass:require('g722' not in [x.lower() for x in headings],'PRELIMINARY_G722_NOTICE_AFTER_SCREEN')
    return {'schema':1,'status':'preliminary-sdk-diagnostic-not-final-not-approved','candidate':source,
      'compiled_native_archive_screen':'passed' if screen_pass else 'blocked',
      'sdk_archive':typed.file_record(sdk/'lib/webrtc.lib'),'generated_license':typed.file_record(sdk/'LICENSE.md'),'generated_notice_headings':[typed.token(x) for x in headings],
      'graphs':graphs,'gn':gn,'native_notices':typed.native_notices(actual.get('native_notices',[])),
      'native_notices_canonical_sha256':typed.sha_bytes(json.dumps(actual.get('native_notices',[]),sort_keys=True,separators=(',',':')).encode()),
      'gn_target_source_inventory_sha256':typed.hex64(actual['gn_target_source_inventory_sha256']) if actual.get('gn_target_source_inventory_sha256') else None,
      'source_pins':{'sdk':builder.SDK_SHA,'webrtc':builder.WEBRTC_SHA,'depot_tools':builder.DEPOT_SHA,'gn':builder.GN_REV,'no_g722_patch_sha256':builder.G722_PATCH_SHA,'deps':{typed.relative(k):typed.hex40(v) for k,v in builder.PINNED_DEPS.items()}},
      'archive':typed.native_members(root),'g722_protocol_metadata':typed.actual_g722_protocol_metadata(ev),'scoped_symbols':{kind:typed.scoped_symbols(ev/file,kind) for kind,file in [('defined','archive_symbols.stdout'),('undefined','archive_undefined_symbols.stdout'),('demangled','archive_demangled_symbols.stdout')]},
      'raw_evidence_records':{typed.relative(k):typed.record(v) for k,v in actual.get('evidence',{}).items()},
      'independent_diagnostic_inventory_sha256':typed.sha(inventory),'independent_audit_source_sha':AUDIT_SHA,
      'hard_blocker_count':len(actual.get('hard_blockers',[])),'hard_blocker_rows':typed.blocker_rows(actual.get('hard_blockers',[])),
      'runtime_scope':'not-run-no-rust-exe-no-rtc-no-device-no-legal-approval'}

def emit_factual_log(summary,digest):
    # No Actions artifact, file upload, screenshots, raw paths, or library
    # bytes. Export only already independently reconstructed allowlisted public
    # metadata rows into bounded informational logs.
    omitted={'gn','native_notices','archive','scoped_symbols','raw_evidence_records'}
    headline={k:v for k,v in summary.items() if k not in omitted}
    headline['local_metadata_sha256']=typed.hex64(digest)
    lines=[('PRELIMINARY_SOURCE_FACTS',headline)]
    for target in summary.get('gn',{}).get('targets',[]):
        lines.append(('PRELIMINARY_GN_TARGET',{'label':target['label'],'type':target['type'],'direct_deps':target['deps'],'source_count':len(target['sources'])}))
    for row in summary.get('gn',{}).get('sources',[]):lines.append(('PRELIMINARY_GN_SOURCE',row))
    for row in summary.get('gn',{}).get('adjacent',[]):lines.append(('PRELIMINARY_GN_ADJACENT_NOTICE',row))
    for row in summary['native_notices']:lines.append(('PRELIMINARY_NATIVE_NOTICE',row))
    for row in summary['archive']['rows']:lines.append(('PRELIMINARY_ARCHIVE_MEMBER',row))
    lines.append(('PRELIMINARY_SCOPED_SYMBOLS',summary['scoped_symbols']))
    lines.append(('PRELIMINARY_RAW_EVIDENCE_DIGESTS',summary['raw_evidence_records']))
    require(len(lines)<=40000,'PRELIMINARY_FACTUAL_LOG_ROW_LIMIT')
    total=0
    for marker,row in lines:
        encoded=typed.json_bytes(row).decode('ascii').strip()
        require(len(encoded)<=1024*1024,'PRELIMINARY_FACTUAL_LOG_ROW_SIZE')
        total+=len(encoded)
        require(total<=16*1024*1024,'PRELIMINARY_FACTUAL_LOG_TOTAL_LIMIT')
        print(marker+' '+encoded,flush=True)

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--expected-project-sha',required=True);p.add_argument('--validate-export',action='store_true');args=p.parse_args()
    try:
        project=Path(os.environ['GITHUB_WORKSPACE']).resolve();source=identity(project,args.expected_project_sha)
        root=project.parent/('rh-nf-'+source['run_id']);export=root/'public-preliminary/preliminary-evidence.json'
        audit_output=root.parent/(root.name+'-preliminary-review');inventory=audit_output/'candidate-inventory.json'
        if args.validate_export:
            require(export.is_file() and export.resolve()==export and list(export.parent.iterdir())==[export],'PRELIMINARY_EXPORT_SINGLE_FILE')
            status=typed.read_json(root/'evidence/preliminary_build_status.json')
            summary=evidence_summary(root,source,inventory,status['archive_screen_pass'])
            require(export.read_bytes()==typed.json_bytes(summary),'PRELIMINARY_EXPORT_RECONSTRUCTION_MISMATCH')
            require(typed.file_record(export)==typed.read_json(root/'evidence/preliminary_export_digest.json'),'PRELIMINARY_EXPORT_DIGEST_MISMATCH')
            emit_factual_log(summary,typed.sha(export))
            return 0
        require(not root.exists() and not audit_output.exists(),'PRELIMINARY_PRIVATE_ROOT_EXISTS')
        end=time.monotonic()+126*60
        code=builder.main(preliminary_mode=True,absolute_deadline=end-12*60)
        require(not (root/'cargo-target').exists() and not (root/'server-cargo-target').exists(),'PRELIMINARY_RUST_OR_APP_BUILD_REFUSED')
        evidence=root/'evidence';require((root/'custom-sdk/lib/webrtc.lib').is_file() and (evidence/'gn-default.json').is_file(),'PRELIMINARY_ACTUAL_NATIVE_ARCHIVE_NOT_OBSERVED')
        r=builder.Runner(root,Path(os.environ['RUNNER_TEMP']).resolve(),builder.clean_env(os.environ));r.end=end
        audit=root/'independent-preliminary-auditor';builder.checkout(r,audit,AUDIT_URL,AUDIT_SHA,'preliminary_independent_audit')
        require(typed.sha(typed.regular(audit/'tools/native-notices/native_package_evidence.py'))==AUDITOR_FILE_SHA256,'PRELIMINARY_INDEPENDENT_AUDITOR_SOURCE_SHA_MISMATCH')
        # No LK_CUSTOM_WEBRTC or Rust compiler override is provided. Independent
        # collector records source/graph/notice facts and missing app/runtime
        # inputs as hard blockers; never build/execute Rust or media here.
        log=r.run('preliminary_independent_notice_collect',[sys.executable,audit/'tools/native-notices/native_package_evidence.py','collect','--project',project,'--build-root',root,'--output',audit_output,'--gn-json',evidence/'gn-default.json','--features','voice-vp8-only','--emit-public-source-summary'],cwd=audit,seconds=12*60,ok=(0,1))
        require(inventory.is_file(),'PRELIMINARY_INDEPENDENT_INVENTORY_MISSING')
        for line in log.read_text(encoding='utf-8-sig').splitlines():
            if line.startswith(('NATIVE_REVIEW_GRAPH_SUMMARY ','NATIVE_REVIEW_HEADINGS ','NATIVE_DISTRIBUTION_DIAGNOSTIC ')):print(line,flush=True)
        status={'archive_screen_pass':code==0,'source':source};typed.write_json(evidence/'preliminary_build_status.json',status)
        export.parent.mkdir();digest=typed.write_json(export,evidence_summary(root,source,inventory,code==0))
        typed.write_json(evidence/'preliminary_export_digest.json',typed.file_record(export))
        require(export.read_bytes()==typed.json_bytes(evidence_summary(root,source,inventory,code==0)) and list(export.parent.iterdir())==[export],'PRELIMINARY_TYPED_EXPORT_VALIDATION')
        require(git(project,'rev-parse','HEAD')==source['commit'] and not git(project,'status','--porcelain','--untracked-files=normal'),'PRELIMINARY_ORIGINAL_SOURCE_CHANGED')
        require(bool(os.environ.get('GITHUB_OUTPUT')),'PRELIMINARY_STEP_OUTPUT_REQUIRED')
        with Path(os.environ['GITHUB_OUTPUT']).open('a',encoding='utf-8',newline='\n') as f:f.write('metadata_ready=true\narchive_screen_pass='+('true' if code==0 else 'false')+'\n')
        print('PRELIMINARY_TYPED_METADATA_READY sha256='+digest+'; no app/RTC/legal approval, no native asset',flush=True)
        return 0
    except (PreliminaryError,builder.BuildError,typed.RendezvousError,OSError,ValueError,KeyError,subprocess.SubprocessError):
        print('PRELIMINARY_SDK_DIAGNOSTIC_BLOCKED; no native binary upload or approval',flush=True);return 1
if __name__=='__main__':raise SystemExit(main())
