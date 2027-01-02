#!/usr/bin/env python3
"""Single hosted exact-final source candidate. No uploads, no automatic approval."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import tempfile
import time
import tomllib
from urllib.error import HTTPError, URLError
from urllib.request import build_opener, ProxyHandler, Request

import build_noffmpeg_windows as builder
import final_gpui_contract as gpui_contract
import final_native_review_rendezvous as rendezvous
import rights_review_material as rights
from final_artifact_root import artifact_root
from final_windows_media_evidence import run_exact_contained_media

REPOSITORY='paintdrip/relayhush'
FINAL_REF=builder.FINAL_REF
FINAL_VERSION='0.2.0'
# The GitHub job remains 180 minutes; 'end' is the earlier private-process
# deadline. Retain the same-host approved bytes instead of consuming the
# remaining window waiting for review. These are bounded reserves, never
# permission to skip an incomplete independent review or installer check.
PRIVATE_WINDOW_MINUTES=169
BUILD_AND_INITIAL_EVIDENCE_RESERVE_MINUTES=70
REFERENCE_REVIEW_RESERVE_MINUTES=50
REFERENCE_RECOLLECTION_RESERVE_MINUTES=30
PACKAGE_STAGE_RESERVE_MINUTES=26
FINAL_REVIEW_RESERVE_MINUTES=22

FINAL_SERVER_FEATURES={'sfu-gateway'}
FINAL_FEATURES={'voice','voice-vp8-only','stable-client','gpui-shell','portable-provenance','isolated-media-evidence'}
EXACT_RUNTIME_CHECKS={'private-server-auth-text','actual-opus-audio-duplex','actual-vp8-screen-evidence','privacy-revocation','windows-normal-gui-flow'}
HEX=re.compile(r'[0-9a-f]{40}')

class FinalError(Exception):pass

def require(condition,message):
    if not condition:raise FinalError(message)

def validate_push_scope(env,event,expected_sha,actual_head,platform):
    required={'GITHUB_ACTIONS':'true','RUNNER_OS':'Windows','RUNNER_ENVIRONMENT':'github-hosted','GITHUB_REF':FINAL_REF,'GITHUB_EVENT_NAME':'push','GITHUB_RUN_ATTEMPT':'1','GITHUB_REPOSITORY':REPOSITORY}
    require(platform=='win32' and all(env.get(k)==v for k,v in required.items()),'FINAL_HOST_SCOPE_REFUSED')
    require(HEX.fullmatch(expected_sha) and env.get('GITHUB_SHA')==expected_sha==actual_head,'FINAL_CHECKOUT_SHA_MISMATCH')
    require(re.fullmatch(r'\d+',env.get('GITHUB_RUN_ID','')),'FINAL_RUN_ID_INVALID')
    require(isinstance(event,dict) and event.get('ref')==FINAL_REF and event.get('before')=='0'*40 and event.get('after')==expected_sha and event.get('created') is True and event.get('deleted') is False and event.get('forced') is False and event.get('repository',{}).get('full_name')==REPOSITORY,'FINAL_EXPLICIT_FIRST_REF_CREATION_REQUIRED')

def sha(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def regular(path):
    require(path.is_file() and path.resolve()==path,'FINAL_ARTIFACT_MISSING_OR_REDIRECTED')
    return path

def file_record(path):
    path=regular(path);require(path.stat().st_size>0,'FINAL_ARTIFACT_EMPTY')
    return {'size':path.stat().st_size,'sha256':sha(path)}

def executable_records(desktop,server):
    require(desktop.name=='relayhush-desktop.exe' and server.name=='relayhush-server.exe','FINAL_EXECUTABLE_NAMES')
    return {path.name:file_record(path) for path in (desktop,server)}

def require_same_bytes(pins,desktop,server):
    require(executable_records(desktop,server)==pins,'FINAL_EXECUTABLE_BYTES_CHANGED')

def check_compiled_artifact(trace,exe,role,features):
    matched=0;finished=0
    for line in trace.splitlines():
        if not line.strip():continue
        try:item=json.loads(line)
        except (ValueError,TypeError):raise FinalError('FINAL_NON_JSON_COMPILER_ARTIFACT')
        require(isinstance(item,dict),'FINAL_INVALID_COMPILER_ARTIFACT')
        if item.get('reason')=='build-finished':
            require(item.get('success') is True,'FINAL_CARGO_BUILD_FAILED');finished+=1
        if item.get('reason')!='compiler-artifact':continue
        target=item.get('target',{})
        if target.get('name')!='relayhush-'+role or target.get('kind')!=['bin']:continue
        require(item.get('package_id','').startswith('path+file:') and item['package_id'].endswith('#relayhush-'+role+'@'+FINAL_VERSION),'FINAL_PRODUCT_VERSION_OR_SOURCE_MISMATCH')
        require(set(item.get('features',[]))==set(features) and item.get('fresh') is False,'FINAL_PRODUCT_FEATURE_OR_FRESHNESS_MISMATCH')
        require(Path(item.get('executable') or '').resolve()==exe and exe.is_file(),'FINAL_COMPILER_EXECUTABLE_MISMATCH')
        matched+=1
    require(matched==1 and finished==1,'FINAL_SINGLE_FRESH_EXECUTABLE_REQUIRED')

def runtime_acceptance(pins,checks):
    exact=EXACT_RUNTIME_CHECKS<=set(checks) and all(v.get('status')=='passed' and v.get('evidence') for v in checks.values())
    return {'status':'actual-exact-candidate-passed' if exact else 'partial-not-approved','executables':pins,'checks':checks}

def package_authorized(runtime,independent_review,*,independently_verified=False):
    # This is deliberately not a legal authorization function. The independently
    # reviewed collector must bind the raw inventory, proof files and package stage
    # before a separate release builder may receive a handoff. No review present
    # in a candidate job can manufacture an approval solely from its own outputs.
    return bool(independently_verified and isinstance(independent_review,dict) and independent_review.get('status')=='independently-reviewed-exact-candidate' and runtime.get('status')=='actual-exact-candidate-passed' and EXACT_RUNTIME_CHECKS<=set(runtime.get('checks',{})) and all(value.get('status')=='passed' and value.get('evidence') for value in runtime['checks'].values()))

def write_json(path,value):
    with path.open('x',encoding='utf-8',newline='\n') as f:json.dump(value,f,sort_keys=True,indent=2);f.write('\n')

def git(project,*args):
    p=subprocess.run(['git','-C',str(project),*args],capture_output=True,check=True,timeout=60,env=builder.clean_env(os.environ))
    return p.stdout.decode('utf-8',errors='strict').strip()

def exact_checkout(project,expected):
    require(project.is_dir() and project.resolve()==project,'FINAL_CHECKOUT_PATH_REFUSED')
    validate_push_scope(os.environ,json.loads(Path(os.environ['GITHUB_EVENT_PATH']).read_text(encoding='utf-8-sig')),expected,git(project,'rev-parse','HEAD'),sys.platform)
    require(not git(project,'status','--porcelain','--untracked-files=no'),'FINAL_TRACKED_SOURCE_DIRTY')
    require(tomllib.loads((project/'Cargo.toml').read_text(encoding='utf-8'))['workspace']['package']['version']==FINAL_VERSION,'FINAL_WORKSPACE_VERSION_MISMATCH')
    return {'commit':expected,'tree':git(project,'rev-parse','HEAD^{tree}'),'cargo_lock_sha256':sha(project/'Cargo.lock'),'feature_args':builder.FINAL_FEATURE_ARGS,'product_version':FINAL_VERSION}

def auth_text_smoke(desktop,server,root,expected_pins):
    return _auth_text_smoke(desktop,server,root,expected_pins,builder.check_final_self_check)

def _auth_text_smoke(desktop,server,root,expected_pins,check_self,*,self_check_receipt=None):
    require_same_bytes(expected_pins,desktop,server)
    env={k:v for k,v in builder.clean_env(os.environ).items() if not k.upper().startswith('RELAYHUSH_')}
    proc=subprocess.run([desktop,'--self-check'],cwd=root,env=env,capture_output=True,check=True,timeout=30)
    check_self(proc.stdout.decode('utf-8-sig',errors='strict'))
    if self_check_receipt is not None:
        require(self_check_receipt==root/'evidence/desktop_self_check.stdout' and self_check_receipt.resolve()==self_check_receipt,'V021_HELD_SELF_CHECK_RECEIPT_PATH')
        with self_check_receipt.open('xb') as f:f.write(proc.stdout)
    # Fresh process and DB, private ephemeral loopback only; no external service,
    # credentials, production account, microphone or screen permission.
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
    endpoint='http://127.0.0.1:'+str(port);opener=build_opener(ProxyHandler({}))
    def call(method,path,body=None,token=None,expect=200):
        headers={'Content-Type':'application/json'}
        if token:headers['Authorization']='Bearer '+token
        data=None if body is None else json.dumps(body).encode()
        request=Request(endpoint+path,data=data,headers=headers,method=method)
        try:
            with opener.open(request,timeout=3) as response:
                require(response.status==expect,'FINAL_PRIVATE_HTTP_STATUS');return json.load(response)
        except HTTPError as e:
            require(e.code==expect,'FINAL_PRIVATE_HTTP_STATUS');return None
    with tempfile.TemporaryDirectory(prefix='private-auth-',dir=root) as folder:
        env.update(RELAYHUSH_BIND='127.0.0.1:'+str(port),RELAYHUSH_DB=str(Path(folder)/'smoke.sqlite'))
        child=subprocess.Popen([server],cwd=folder,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        try:
            deadline=time.monotonic()+20
            while True:
                require(child.poll() is None,'FINAL_PRIVATE_SERVER_EXITED')
                try:
                    require(call('GET','/health')['status']=='ok','FINAL_PRIVATE_HEALTH_INVALID');break
                except (URLError,TimeoutError,ConnectionError):
                    require(time.monotonic()<deadline,'FINAL_PRIVATE_HEALTH_TIMEOUT');time.sleep(.25)
            alice=call('POST','/api/register',{'name':'Candidate Alice'})['token']
            bob=call('POST','/api/register',{'name':'Candidate Bob'})['token']
            space=call('POST','/api/spaces',{'name':'Candidate Private Room'},alice)['id'];base='/api/spaces/'+str(space)
            call('GET',base+'/messages',token=bob,expect=403)
            invite=call('POST',base+'/invite',{},alice)['code'];call('POST','/api/join',{'code':invite},bob)
            call('POST',base+'/messages',{'text':'Final candidate private smoke'},alice)
            messages=call('GET',base+'/messages',token=bob)
            require(len(messages)==1 and messages[0]['text']=='Final candidate private smoke','FINAL_PRIVATE_TEXT_ROUNDTRIP_FAILED')
        finally:
            child.terminate()
            try:child.wait(timeout=5)
            except subprocess.TimeoutExpired:child.kill();child.wait(timeout=5)
    require_same_bytes(expected_pins,desktop,server)
    return {'status':'passed','evidence':'actual exact versioned desktop self-check and separate private server EXE health, two ephemeral identities, outsider denied, invite/join and text roundtrip; no physical devices'}

def remaining(end,seconds):
    available=min(seconds,end-time.monotonic())
    require(available>0,'FINAL_PRIVATE_DEADLINE')
    return available

def run_private_gui(project,staged,root,desktop,server,pins,end):
    return _run_private_gui(project,root,desktop,server,pins,end,attachment_check=None)

def _run_private_gui(project,root,desktop,server,pins,end,*,attachment_check):
    # The egui/DX12 witness is history, never evidence for this GPUI/D3D11 PE.
    # Check the held PEs again inside the child before first launch and after restart.
    try:
        regular(project/'scripts/smoke_gpui_windows.ps1')
        regular(project/'scripts/windows_gpui_owned_pattern.cs')
        require_same_bytes(pins,desktop,server)
        build=sys.getwindowsversion().build
        d=pins[desktop.name]['sha256'];s=pins[server.name]['sha256']
        r=builder.Runner(root,Path(os.environ['RUNNER_TEMP']).resolve(),builder.clean_env(os.environ));r.end=end
        argv=['pwsh','-NoLogo','-NoProfile','-File',project/'scripts/smoke_gpui_windows.ps1','-Executable',desktop,'-ServerExecutable',server,'-RequireVoice','-RequireGain','-VerifyUnicodeClipboard','-CheckOwnedWgc','-VerifyShortcutEditor','-VerifyUnavailableUpdates','-ExpectedDesktopSha256',d,'-ExpectedServerSha256',s]
        if build<26100:argv.append('-ExpectLegacyWindowRefusal')
        if attachment_check is not None:
            argv.insert(argv.index('-File'),'-Sta');argv.append('-VerifyChatAttachments')
        log=r.run('final_normal_gui',argv,cwd=project,seconds=remaining(end,5*60))
        require(gpui_contract.held_report(log,desktop,server,d,s,build),'FINAL_GPUI_MEMBER_ROUTE_INCOMPLETE')
        if attachment_check is not None:require(attachment_check(log.read_text(encoding='utf-8-sig')),'V021_HELD_ATTACHMENT_ROUTE_INCOMPLETE')
        require_same_bytes(pins,desktop,server)
        capture=('pre-26100 OS: isolated-window selection correctly refused, no pixels, publishing or wider fallback' if build<26100 else 'owned synthetic WGC selected in normal UI, both expected colors inside actual preview, gone after source close')
        extra='; synthetic attachment preview/cancel/explicit send and one plain Ctrl+V receipt' if attachment_check is not None else ''
        return {'status':'passed','evidence':'held GPUI desktop/server: invite, server-confirmed Unicode paste, both palettes, normal close, persisted language and rebound shortcuts, MSI/ZIP idle update channels; '+capture+extra+'; private log SHA-256 '+sha(log)}
    except (FinalError,builder.BuildError,OSError,ValueError,subprocess.SubprocessError):
        return {'status':'failed','evidence':'same-byte normal Windows GPUI member flow failed; private log retained where available'}

def public_stage_error(result):
    from prepare_gpui_candidate_sources import PREFLIGHT_CODES
    base='FINAL_VERIFIED_GPUI_SOURCE_AND_SEPARATE_WINDOWS_EXPECTATION_REQUIRED'
    if result.returncode!=0 and isinstance(result.stderr,bytes):
        lines=result.stderr.splitlines()
        if len(lines)==1:
            for code in PREFLIGHT_CODES:
                if lines[0]==b'GPUI_SOURCE_PREFLIGHT_REFUSED '+code.encode('ascii'):
                    return base+'_'+code
    return base


def stage_member_source(project,root,expected_source,end):
    stage=root.parent/(root.name+'-source-stage');work=root.parent/(root.name+'-source-only-inventory')
    require(not stage.exists() and not work.exists(),'FINAL_FRESH_MEMBER_SOURCE_REQUIRED')
    script=regular(project/'scripts/prepare_gpui_candidate_sources.py')
    require(not git(project,'status','--porcelain','--untracked-files=normal'),'FINAL_ORIGINAL_SOURCE_NOT_CLEAN')
    result=subprocess.run([sys.executable,'-B',str(script),'prepare-and-check-native','--source',str(project),'--outer',str(stage),
        '--commit',expected_source['commit'],'--work',str(work)],cwd=project,env=builder.clean_env(os.environ),stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=remaining(end,13*60))
    require(result.returncode==0 and result.stdout.splitlines().count(b'GPUI_FROZEN_THREE_SOURCE_INPUT_VERIFIED only source, no PE, package or distribution clearance')==1,
            public_stage_error(result))
    return verify_staged_source(project,stage,expected_source)

def source_tree_hashes(directory):
    require(directory.is_dir() and directory.resolve()==directory,'FINAL_STAGED_SOURCE_DIRECTORY')
    result={}
    for path in sorted(directory.rglob('*')):
        require(not path.is_symlink() and not getattr(path,'is_junction',lambda:False)(),'FINAL_STAGED_SOURCE_REPARSE_POINT')
        if path.is_file():
            require(path.resolve()==path and len(result)<20000,'FINAL_STAGED_SOURCE_FILE_LIMIT')
            result[path.relative_to(directory).as_posix()]=sha(path)
        else:require(path.is_dir(),'FINAL_STAGED_SOURCE_SPECIAL_FILE')
    return result

def verify_staged_source(project,stage,expected_source):
    # No legacy fallback. The untouched original two-crate verifier is run on its
    # actual baseline first. A distinct second proof reconstructs all GPUI sources.
    import prepare_gpui_candidate_sources as member
    try:
        actual,record=member.selected.open_selection(project,stage,expected_source['commit'])
        verified=member.selected.read_json(record.read_bytes())
        require(verified['source_tree']==expected_source['tree'] and verified['release_clearance'] is False,
                'FINAL_GPUI_SOURCE_TREE_OR_SCOPE_CHANGED')
        return actual,record
    except (OSError,ValueError,KeyError,subprocess.SubprocessError) as exc:
        raise FinalError('FINAL_SEPARATE_THREE_SOURCE_INPUT_REFUSED') from exc

def independent_diagnostic(project,staged,stage_provenance,root,end,*,reference=None,prior_inventory=None):
    tool=regular(project/'tools/native-notices/native_package_evidence.py')
    evidence=root/'evidence'
    # Existing collector requires a fresh external directory; the no-upload
    # diagnostic remains private sibling of build root, never the tracked repo.
    inventory=root.parent/(root.name+('-private-review-reference' if reference else '-private-review'))
    require(not inventory.exists(),'FINAL_PRIVATE_REVIEW_PATH_EXISTED')
    r=builder.Runner(root,Path(os.environ['RUNNER_TEMP']).resolve(),builder.clean_env(os.environ));r.end=end
    r.env.update(RUSTUP_TOOLCHAIN=builder.RUST,LK_CUSTOM_WEBRTC=str((root/'custom-sdk').resolve()),CARGO_TARGET_DIR=str(root/'cargo-target'),CARGO_BUILD_BUILD_DIR=str(root/'cargo-target'),RUSTFLAGS='-C target-feature=+crt-static',CARGO_PROFILE_RELEASE_DEBUG='0',CARGO_INCREMENTAL='0')
    argv=[sys.executable,tool,'collect','--source-project',project,'--project',staged,'--stage-provenance',stage_provenance,'--build-root',root,'--output',inventory,'--gn-json',evidence/'gn-default.json','--features',builder.FINAL_FEATURE_ARGS,'--emit-public-source-summary']
    if reference:
        require(prior_inventory is not None,'FINAL_NATIVE_REFERENCE_INITIAL_INVENTORY_REQUIRED')
        delta=regular(reference['delta']);argv+=['--native-reference-review',delta,'--native-reference-review-sha256',sha(delta),'--native-reference-review-record-commit',reference['commit'],'--prior-inventory',regular(prior_inventory)]
    label='final_independent_collect_reference' if reference else 'final_independent_collect'
    log=r.run(label,argv,cwd=project,seconds=remaining(end,20*60),ok=(0,1))
    # Only independently emitted, bounded upstream metadata. No program output,
    # credentials, executable, DLL, SDK archive or private decision proof body.
    lines=log.read_text(encoding='utf-8-sig').splitlines()
    for line in lines:
        if line.startswith(('NATIVE_REVIEW_NATIVE_GRAPH_STAGE ','NATIVE_REVIEW_GRAPH_SUMMARY ','NATIVE_REVIEW_HEADINGS ','NATIVE_REVIEW_NOTICE ','NATIVE_REVIEW_GN_LABEL ','NATIVE_REVIEW_GN_SOURCE ','NATIVE_REVIEW_EVIDENCE_HASHES ','NATIVE_DISTRIBUTION_DIAGNOSTIC ')):print(line,flush=True)
    require(any(line.startswith('NATIVE_DISTRIBUTION_DIAGNOSTIC ') for line in lines),'FINAL_INDEPENDENT_DIAGNOSTIC_NOT_OBSERVED')
    return regular(inventory/'candidate-inventory.json')

def verify_private_handoff(project,root,expected_source,stage,inventory,review,expected_graph,review_support,review_expected_sha):
    # Called only directly by this process after cryptographic rendezvous.
    # No public/manual CLI accepts an editable local receipt as authority.
    # No release network call or public artifact is part of this phase.
    evidence=root/'evidence'
    keyless=json.loads(regular(evidence/'final_keyless_review.json').read_text(encoding='utf-8-sig'))
    require(keyless.get('review_sha256')==sha(regular(review)) and keyless.get('candidate',{}).get('commit')==expected_source['commit'] and keyless.get('record_sha256')==sha(regular(root/'independent-reviewed-source'/rendezvous.RECORD)),'FINAL_HANDOFF_KEYLESS_LOCK_BINDING_MISMATCH')
    require(json.loads(regular(evidence/'final_project_identity.json').read_text(encoding='utf-8-sig'))==expected_source,'FINAL_HANDOFF_SOURCE_IDENTITY_MISMATCH')
    desktop=root/'cargo-target'/builder.TARGET/'release/relayhush-desktop.exe';server=root/'server-cargo-target'/builder.TARGET/'release/relayhush-server.exe'
    runtime=json.loads(regular(evidence/'package_runtime_acceptance.json').read_text(encoding='utf-8-sig'))
    require(runtime.get('executables')==executable_records(desktop,server) and runtime.get('status')=='actual-exact-candidate-passed','FINAL_HANDOFF_EXACT_RUNTIME_INCOMPLETE')
    inventory=regular(inventory);require(keyless.get('inventory_sha256')==sha(inventory),'FINAL_HANDOFF_KEYLESS_INVENTORY_MISMATCH')
    actual=json.loads(inventory.read_text(encoding='utf-8-sig'))
    require(not actual.get('hard_blockers') and actual.get('executables')==runtime['executables'] and actual.get('checkout')==expected_source['commit'],'FINAL_HANDOFF_INDEPENDENT_INVENTORY_BLOCKED')
    require(regular(review) and re.fullmatch(r'[0-9a-f]{64}',review_expected_sha) and sha(review)==review_expected_sha,'FINAL_HANDOFF_EXTERNAL_REVIEW_HASH_MISMATCH')
    independent=json.loads(review.read_text(encoding='utf-8-sig'))
    require(independent.get('inventory_sha256')==sha(inventory),'FINAL_HANDOFF_REVIEW_INVENTORY_SHA_MISMATCH')
    require(stage.is_dir() and stage.resolve()==stage and stage.is_relative_to(root.parent) and not stage.is_relative_to(project),'FINAL_HANDOFF_PRIVATE_STAGE_REFUSED')
    require(review_support.is_dir() and review_support.resolve()==review_support,'FINAL_HANDOFF_REVIEW_SUPPORT_REQUIRED')
    tool=regular(project/'tools/native-notices/native_package_evidence.py')
    approved_zip=root/'approved-private-native.zip';require(not approved_zip.exists(),'FINAL_PRIVATE_APPROVED_ZIP_ALREADY_EXISTS')
    p=subprocess.run([sys.executable,str(tool),'verify-private-package','--stage',str(stage),'--inventory',str(inventory),'--review',str(review),'--expected-graph',str(regular(expected_graph)),'--review-support',str(review_support),'--zip',str(approved_zip)],cwd=project,env=builder.clean_env(os.environ),stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=300)
    require(p.returncode==0 and package_authorized(runtime,independent,independently_verified=True),'FINAL_HANDOFF_INDEPENDENT_PACKAGE_VERIFICATION_FAILED')
    require_same_bytes(runtime['executables'],desktop,server)
    # Private receipt consumed only by separate authorized release builder.
    # Stage manifest/evidence bytes lock; no ZIP, upload or publication.
    receipt={'status':'independently-verified-local-package-only','installer_and_physical_gate':'separate actual exact-byte proof required before restricted draft or release','source':expected_source,'runtime':runtime['executables'],'inventory_sha256':sha(inventory),'review_sha256':sha(review),'installer_review_documents':{name:sha(regular(review_support/name)) for name in ('proofs/installer-toolchain-review.json','proofs/approved-native-installer.json')},'expected_graph_sha256':sha(expected_graph),'stage_manifest_sha256':sha(regular(stage/'PACKAGE-MANIFEST.json')),'approved_zip':file_record(approved_zip)}
    write_json(evidence/'private_release_handoff.json',receipt)
    print('FINAL_LOCAL_PACKAGE_VERIFIED: local reviewed package bytes only; no installer/physical/transfer/publication authorization',flush=True)
    require(bool(os.environ.get('GITHUB_OUTPUT')),'FINAL_LOCAL_PACKAGE_STEP_OUTPUT_MISSING')
    with Path(os.environ['GITHUB_OUTPUT']).open('a',encoding='utf-8',newline='\n') as output:output.write('local_reviewed_package_ready=true\n')
    return 0

def prepare_private_stage(project,staged,stage_provenance,root,inventory,end,*,dispositions=None):
    actual=json.loads(inventory.read_text(encoding='utf-8-sig'))
    if actual.get('hard_blockers') or actual.get('runtime_acceptance',{}).get('status')!='actual-exact-candidate-passed':return None
    # A proposed/checked-in source-only map is not the actual component review.
    # The exact data must arrive in the separately attested factual reference lane.
    if dispositions is None or not dispositions.is_file():return None
    stage=root/'private-package-stage';require(not stage.exists(),'FINAL_STAGE_EXISTED')
    r=builder.Runner(root,Path(os.environ['RUNNER_TEMP']).resolve(),builder.clean_env(os.environ));r.end=end
    r.run('final_prepare_private_stage',[sys.executable,regular(project/'tools/native-notices/native_package_evidence.py'),'prepare-private-stage','--source-project',project,'--project',staged,'--stage-provenance',stage_provenance,'--build-root',root,'--inventory',inventory,'--component-dispositions',regular(dispositions),'--stage',stage,'--emit-package-manifest'],cwd=project,seconds=remaining(end,10*60))
    require((stage/'PACKAGE-MANIFEST.json').is_file(),'FINAL_STAGE_MANIFEST_MISSING')
    return stage

def public_review_output(project,root,source,inventory,stage):
    export_dir=root/'public-review';require(not export_dir.exists(),'FINAL_PUBLIC_REVIEW_DIR_EXISTED');export_dir.mkdir()
    path=export_dir/'review-evidence.json'
    try:
        value=rendezvous.make_public_review(root,inventory,source,os.environ['GITHUB_RUN_ID'],os.environ['GITHUB_RUN_ATTEMPT'],stage,source_project=project)
        print('PUBLIC_REVIEW_PROJECTION_STAGE serialize-and-validate',flush=True)
        digest=rendezvous.write_json(path,value);require(rendezvous.validate_public_json(path)==value,'FINAL_PUBLIC_REVIEW_VALIDATION_MISMATCH')
    except (FinalError,rendezvous.RendezvousError,builder.BuildError,OSError,ValueError,TypeError,KeyError) as exc:
        # Never print the raw exception (may contain an absolute path or a raw
        # private field); fixed exception class + reason pin and safe code only.
        reason=str(exc);facts={'class':type(exc).__name__,'private_reason_sha256':hashlib.sha256(reason.encode()).hexdigest()}
        if re.fullmatch(r'[A-Z0-9_]{1,120}',reason):facts['code']=reason
        print('PUBLIC_REVIEW_PROJECTION_BLOCKED '+json.dumps(facts,sort_keys=True),flush=True)
        raise FinalError('FINAL_PUBLIC_PROJECTION_FAILED') from None
    require(list(export_dir.iterdir())==[path],'FINAL_PUBLIC_REVIEW_EXTRA_FILE')
    write_json(root/'evidence/public_review_export.json',{'size':path.stat().st_size,'sha256':digest})
    if os.environ.get('GITHUB_OUTPUT'):
        # No path/wildcard from external data: fixed path under isolated runner.
        with Path(os.environ['GITHUB_OUTPUT']).open('a',encoding='utf-8',newline='\n') as output:output.write('public_evidence_ready=true\n')
    print('FINAL_PUBLIC_FACTUAL_EVIDENCE_READY sha256='+digest+' bytes='+str(path.stat().st_size)+'; only one JSON file, no native binary or approval',flush=True)

def material_output(root,inventory):
    public=rendezvous.validate_public_json(root/'public-review/review-evidence.json')
    pin=rights.prepare_held_text_bundle(root,inventory,public)
    write_json(root/'evidence/public_review_material_export.json',pin)
    with Path(os.environ['GITHUB_OUTPUT']).open('a',encoding='utf-8',newline='\n') as output:
        output.write('material_ready=true\n')
    print('FINAL_COMPLETE_SOURCE_TEXT_REVIEW_MATERIAL_READY sha256='+pin['sha256']+'; source/text only, not rights approval',flush=True)


def validate_material(root):
    public=rendezvous.validate_public_json(root/'public-review/review-evidence.json')
    inventory=regular(root.parent/(root.name+'-private-review')/'candidate-inventory.json')
    expected=json.loads(regular(root/'evidence/public_review_material_export.json').read_text(encoding='utf-8-sig'))
    candidate=rights.candidate_from_public(public)
    initial=file_record(inventory)
    require(rights.verify_bundle(root/'rights-review-material',candidate,initial)==expected,'FINAL_COMPLETE_MATERIAL_HASH_CHANGED')
    # Fresh independent projection from actual held raw inputs before upload.
    recheck=root/'rights-review-material-recheck'
    import shutil
    fresh=rights.prepare_held_text_bundle(root,inventory,public,out=recheck)
    require(fresh==expected,'FINAL_COMPLETE_MATERIAL_RECONSTRUCTION_MISMATCH')
    shutil.rmtree(recheck)
    print('FINAL_SOURCE_TEXT_MATERIAL_RECONSTRUCTED_SAME_INPUTS no_binary',flush=True)
    return expected


def await_review(project,root,source):
    evidence=root/'evidence';public=root/'public-review/review-evidence.json';export=json.loads(regular(evidence/'public_review_export.json').read_text(encoding='utf-8-sig'))
    require(file_record(public)==export,'FINAL_PUBLIC_REVIEW_EVIDENCE_CHANGED')
    value=rendezvous.validate_public_json(public)
    staged,stage_provenance=verify_staged_source(project,root.parent/(root.name+'-source-stage'),source)
    require(value['candidate']['commit']==source['commit'] and value['candidate']['tree']==source['tree'] and value['candidate']['run_id']==os.environ['GITHUB_RUN_ID'],'FINAL_REVIEW_EXACT_CANDIDATE_MISMATCH')
    if set(value['candidate_executables'])!={'relayhush-desktop.exe','relayhush-server.exe'} or 'sdk/lib/webrtc.lib' not in value['raw_evidence_records']:
        print('FINAL_PRIVATE_NOT_APPROVED: actual exact PE/SDK pair unavailable; factual metadata only, no review/transfer',flush=True);return 1
    end=json.loads(regular(evidence/'final_runner_deadline.json').read_text(encoding='utf-8-sig'))['monotonic_deadline'];require(isinstance(end,(float,int)),'FINAL_DEADLINE_SCHEMA')
    desktop=root/'cargo-target'/builder.TARGET/'release/relayhush-desktop.exe';server=root/'server-cargo-target'/builder.TARGET/'release/relayhush-server.exe'
    require_same_bytes(value['candidate_executables'],desktop,server)
    inventory=regular(root.parent/(root.name+'-private-review')/'candidate-inventory.json')
    require(sha(inventory)==value['inventory_sha256'],'FINAL_INITIAL_INVENTORY_CHANGED')
    material_pin=json.loads(regular(evidence/'public_review_material_export.json').read_text(encoding='utf-8-sig'))
    require(rights.verify_bundle(root/'rights-review-material',rights.candidate_from_public(value),file_record(inventory))==material_pin,
            'FINAL_COMPLETE_REVIEW_MATERIAL_CHANGED')
    dispositions=None
    updated=None
    if value['hard_blocker_count']:
        # A first factual reference delta may only update the independently
        # reviewed old noG722 reference against actual same-runner artifacts.
        # It cannot override any unrelated runtime, source, CRT or rights gate.
        require(bool(value['native_reference']),'FINAL_NATIVE_REFERENCE_FACTS_INCOMPLETE')
        deadline=min(end-REFERENCE_REVIEW_RESERVE_MINUTES*60,time.monotonic()+40*60);require(deadline>time.monotonic(),'FINAL_REFERENCE_WINDOW_UNAVAILABLE')
        reference=rendezvous.wait_for_reference_review(project,public,root/'independent-native-reference-source',deadline,material_pin['sha256'])
        # The independent record must approve the exact full review material
        # and all of the original live input bytes, not just unchanged PEs.
        require(validate_material(root)==material_pin,'FINAL_COMPLETE_MATERIAL_CHANGED_DURING_REFERENCE_REVIEW')
        rights.install_authenticated_toolchain_review(root,reference['toolchain_root'],value,material_pin,inventory)
        require_same_bytes(value['candidate_executables'],desktop,server)
        inventory=independent_diagnostic(project,staged,stage_provenance,root,end-REFERENCE_RECOLLECTION_RESERVE_MINUTES*60,reference=reference,prior_inventory=inventory)
        require_same_bytes(value['candidate_executables'],desktop,server)
        if reference.get('dispositions') is not None:dispositions=reference['dispositions']
        actual=json.loads(regular(inventory).read_text(encoding='utf-8-sig'))
        require(actual.get('native_reference_review'),'FINAL_INDEPENDENT_REFERENCE_RESULT_MISSING')
        stage=prepare_private_stage(project,staged,stage_provenance,root,inventory,end-PACKAGE_STAGE_RESERVE_MINUTES*60,dispositions=dispositions)
        updated=rendezvous.make_public_review(root,inventory,source,os.environ['GITHUB_RUN_ID'],os.environ['GITHUB_RUN_ATTEMPT'],stage,source_project=project)
        require(updated['candidate_executables']==value['candidate_executables'] and updated['candidate']==value['candidate'],'FINAL_REFERENCE_REVIEW_CHANGED_CANDIDATE')
        summary=evidence/'post_reference_review_summary.json'
        digest=rendezvous.write_json(summary,updated);rendezvous.validate_public_json(summary)
        # Second DERIVATIVE metadata stays local. Only bounded typed source-only
        # rows/digests appear in stdout to aid the independent reviewer; never
        # another artifact or raw map, PE, SDK, private proof or error body.
        print('FINAL_NATIVE_REFERENCE_FACTS '+json.dumps({'initial_inventory_sha256':value['inventory_sha256'],'new_inventory_sha256':updated['inventory_sha256'],'reference_record_commit':reference['commit'],'delta_sha256':sha(reference['delta']),'post_reference_summary_sha256':digest,'candidate_executables':updated['candidate_executables'],'hard_blocker_count':updated['hard_blocker_count'],'hard_blocker_rows':updated['hard_blocker_rows']},sort_keys=True),flush=True)
        for name,row in sorted(updated['private_stage_manifest'].items()):
            print('FINAL_REFERENCE_PRIVATE_STAGE_FILE '+json.dumps({'path':name,**row},sort_keys=True),flush=True)
        if updated['hard_blocker_count'] or updated['runtime'].get('status')!='actual-exact-candidate-passed' or not updated['private_stage_manifest']:
            print('FINAL_PRIVATE_NOT_APPROVED: reference review verified only factual pins; actual independent runtime/source/rights/stage blockers remain',flush=True);return 1
    elif value['runtime'].get('status')!='actual-exact-candidate-passed' or not value['private_stage_manifest']:
        print('FINAL_PRIVATE_NOT_APPROVED: independently authored exact stage disposition/material absent',flush=True);return 1
    require(dispositions is not None and dispositions.is_file(),'FINAL_STAGE_INDEPENDENT_DISPOSITIONS_MISSING')
    deadline=min(end-FINAL_REVIEW_RESERVE_MINUTES*60,time.monotonic()+25*60);require(deadline>time.monotonic(),'FINAL_REVIEW_WINDOW_UNAVAILABLE')
    private=root/'independent-reviewed-source';reviewed=rendezvous.wait_for_review(project,public,private,deadline,updated_public=updated)
    require(validate_material(root)==material_pin,'FINAL_COMPLETE_MATERIAL_CHANGED_DURING_PACKAGE_REVIEW')
    require(sha(regular(private/'component-dispositions.json'))==sha(regular(dispositions)),'FINAL_STAGE_DISPOSITION_CHANGED')
    write_json(evidence/'final_keyless_review.json',{'record_sha256':sha(regular(private/rendezvous.RECORD)),'inventory_sha256':reviewed['inventory_sha256'],'candidate':reviewed['candidate'],'review_sha256':sha(regular(private/'review.json'))})
    # Explicit same-host stage/lock verification creates only a local approved ZIP
    # and digest receipt. No artifact/draft/public Release upload is in this job.
    return verify_private_handoff(project,root,source,root/'private-package-stage',inventory,private/'review.json',private/'expected-graph.json',private,sha(private/'review.json'))

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--expected-project-sha',required=True)
    parser.add_argument('--await-review',action='store_true',help='bounded same-host read-only authenticated review-record wait; no publication')
    parser.add_argument('--validate-material',action='store_true',help='reconstruct exact source/text bundle; no upload')
    args=parser.parse_args()
    root=None
    try:
        # The authenticated push event's first creation SHA and actual exact
        # checkout together identify the expressly approved candidate build.
        project=Path(os.environ['GITHUB_WORKSPACE']).resolve()
        source=exact_checkout(project,args.expected_project_sha)
        root=artifact_root(project,os.environ['GITHUB_RUN_ID'])
        if args.validate_material:
            validate_material(root);return 0
        if args.await_review:
            return await_review(project,root,source)
        require(not root.exists(),'FINAL_PRIVATE_BUILD_ROOT_EXISTED')
        end=time.monotonic()+PRIVATE_WINDOW_MINUTES*60
        import final_evidence_preflight as prerequisites
        prerequisites.early_final_prerequisites(project,end)
        # Reserve a bounded same-host acceptance/inventory and review window.
        staged,stage_provenance=stage_member_source(project,root,source,end)
        code=builder.main(final_mode=True,absolute_deadline=end-BUILD_AND_INITIAL_EVIDENCE_RESERVE_MINUTES*60,staged_project=staged)
        verify_staged_source(project,stage_provenance.parent,source)
        evidence=root/'evidence'
        if evidence.is_dir():
            write_json(evidence/'final_project_identity.json',source)
            write_json(evidence/'final_runner_deadline.json',{'monotonic_deadline':end})
        desktop=root/'cargo-target'/builder.TARGET/'release/relayhush-desktop.exe';server=root/'server-cargo-target'/builder.TARGET/'release/relayhush-server.exe'
        if desktop.is_file() and server.is_file():
            pins=executable_records(desktop,server);checks={}
            exact_features=False
            try:
                check_compiled_artifact(regular(evidence/'desktop_artifacts.jsonl').read_text(encoding='utf-8-sig'),desktop,'desktop',FINAL_FEATURES)
                check_compiled_artifact(regular(evidence/'server_artifacts.jsonl').read_text(encoding='utf-8-sig'),server,'server',FINAL_SERVER_FEATURES)
                exact_features=True
            except (FinalError,OSError,ValueError,KeyError):
                print('FINAL_ACTUAL_COMPILER_ARTIFACT_IDENTITY_BLOCKED',flush=True)
            if code==0 and exact_features:
                try:checks['private-server-auth-text']=auth_text_smoke(desktop,server,root,pins)
                except (FinalError,builder.BuildError,OSError,TimeoutError,subprocess.SubprocessError,KeyError,ValueError):checks['private-server-auth-text']={'status':'failed','evidence':'exact candidate private auth/text smoke failed'}
            else:checks['private-server-auth-text']={'status':'blocked','evidence':'native build/verification failed; did not run candidate executables'}
            if code==0 and exact_features:
                # The subordinate verifier rechecks the held binaries, image, isolation and actual
                # independently decoded media. A previous diagnostic run is not accepted.
                checks.update(run_exact_contained_media(project,root,desktop,server,pins,end))
            else:
                for key in ('actual-opus-audio-duplex','actual-vp8-screen-evidence','privacy-revocation'):
                    checks[key]={'status':'blocked','evidence':'native compiler/identity gate failed; did not run candidate executables'}
            checks['windows-normal-gui-flow']=run_private_gui(project,staged,root,desktop,server,pins,end) if code==0 and exact_features else {'status':'blocked','evidence':'native build/verification failed'}
            require_same_bytes(pins,desktop,server)
            write_json(evidence/'package_runtime_acceptance.json',runtime_acceptance(pins,checks))
            print('FINAL_PRIVATE_RUNTIME_STATUS '+json.dumps({key:value['status'] for key,value in checks.items()},sort_keys=True),flush=True)
        require(not git(project,'status','--porcelain','--untracked-files=no') and git(project,'rev-parse','HEAD')==args.expected_project_sha,'FINAL_CHECKOUT_CHANGED_DURING_RUN')
        require((root/'custom-sdk/lib/webrtc.lib').is_file() and (evidence/'gn-default.json').is_file(),'FINAL_SOURCE_NATIVE_EVIDENCE_NOT_AVAILABLE')
        inventory=independent_diagnostic(project,staged,stage_provenance,root,end)
        observed=json.loads(inventory.read_text(encoding='utf-8-sig'))
        print('FINAL_PRIVATE_INVENTORY_SHA256 '+sha(inventory)+' hard_blockers='+str(len(observed.get('hard_blockers',[]))),flush=True)
        print('FINAL_PRIVATE_INVENTORY_BLOCKER_FACTS '+json.dumps(rendezvous.blocker_rows(observed.get('hard_blockers',[])),sort_keys=True),flush=True)
        stage=prepare_private_stage(project,staged,stage_provenance,root,inventory,end)
        public_review_output(project,root,source,inventory,stage)
        try:
            material_output(root,inventory)
        except (rights.ReviewMaterialError,OSError,ValueError,TypeError,KeyError):
            print('FINAL_COMPLETE_SOURCE_TEXT_MATERIAL_BLOCKED; bounded initial facts only, no approval or binary',flush=True)
        # Separate workflow step uploads only the one verified factual JSON.
        # The next same-host step independently blocks or verifies the review.
        return 0
    except (FinalError,builder.BuildError,rendezvous.RendezvousError,OSError,ValueError,KeyError,subprocess.SubprocessError):
        print('FINAL_PRIVATE_BLOCKED: scope/build/runtime/inventory evidence failed; no upload or release',flush=True);return 1
if __name__=='__main__':raise SystemExit(main())
