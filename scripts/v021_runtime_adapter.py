"""Inactive, separately admitted same-held v0.2.1 runtime-only adapter.

No CLI, workflow, source builder, transfer, installer or release authority.
A future separate owner-approved exact runtime job must produce fresh custom
candidate link evidence in the same process/run; the link-only lane is refused.
"""
from contextlib import redirect_stdout, redirect_stderr
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import sys
import time
from urllib.parse import urlsplit
from urllib.request import url2pathname

sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools/native-notices'))
import build_noffmpeg_windows as builder
import final_native_candidate as final
import final_windows_media_evidence as media
from final_artifact_root import artifact_root

P='fcde0dd876de8e903a91bff33a4ef3dd608128fb';P_TREE='846c0bb5846abd16cb7798d005db50f0ba755a09'
P_PARENT='ff8af076233d7fcd470a70d1c697979b7dbe2102';HLINK='02c65685ced74a0055c8e01dc381e06b2d7a31ed';P_LOCK='382b321c8c2a58e34e2ad30ba921d98b918049b530563de88516c02e89d239f0'
HS='56b45b264356c5c80011b5db6ae8995d47116869';HS_TREE='b16997eda72708a8a7d4307ef134c4f35a5b173d'
HS_RECEIPT='f0a7d1c09d51c748732b3cb67fd3b61f5183929fa1b429f92fd61368ec0ecff5'
SELECTOR='tools/native-notices/v021_source_selector.py';SELECTOR_SHA='e19172db29b6f7fac788ba331f02fa41af9f16907f7437f0a2bacc39b6dc7dc1'
PREPARED_RAW='155b87517d4d1e8093e61cac7310da0c86d91cfe2bacd63dacdb0b1a889cb601';ORIGINAL_RAW='c5a5ef49040fbdc57687dbb734c9c2c60222a53f1061d9e52a50d336fe9d80fd'
PREPARED_NOTICES='4c91a47b69ac4551ba237d58f096067d9e32657bf83c02b94d5e43f34d9628e0';ORIGINAL_NOTICES='ef936608598e65d6dcf30b1eddeddbbfd55abffa3c6ade311681ab9b224ec491'
REPO='paintdrip/relayhush';OWNER='paintdrip';REPO_ID=1511597455;OWNER_ID=108071652
# A distinct future role only. No such workflow or authorization is supplied.
REF='refs/heads/reserved/v021-private-runtime-fcde0dd-r1';WORKFLOW='.github/workflows/v021-private-runtime-only.yml'
SCOPE='owner-authorized-exact-v021-same-held-runtime-only-not-distribution'
LINK_STATUS='same-process-v021-runtime-candidate-custom-link-only'
LINK_NAME='v021-runtime-candidate-link.json'
FEATURES='stable-client,voice-vp8-only';TARGET=builder.TARGET
HEX40=re.compile(r'[0-9a-f]{40}\Z');HEX64=re.compile(r'[0-9a-f]{64}\Z')
CHECKS={'private-server-auth-text','actual-opus-audio-duplex','actual-vp8-screen-evidence','privacy-revocation','windows-normal-gui-flow'}
EXES={'relayhush-desktop.exe','relayhush-server.exe'}
ATTACHMENT_MARKERS=('WINDOWS_GPUI_ATTACHMENT_SCOPED_CONTROL_NO_LEGACY_REACTIONS','WINDOWS_GPUI_SYNTHETIC_CLIPBOARD_PREVIEW_IMAGE_ROLE','WINDOWS_GPUI_SYNTHETIC_CLIPBOARD_PREVIEW_CAPTION_ROLE','WINDOWS_GPUI_SYNTHETIC_CLIPBOARD_ATTACHMENT_PREVIEW_CANCEL_NO_SEND','WINDOWS_GPUI_PLAIN_CTRL_V_ONCE_EXPLICIT_ENTER','WINDOWS_GPUI_SYNTHETIC_CLIPBOARD_PREVIEW_IMAGE_ROLE','WINDOWS_GPUI_SYNTHETIC_CLIPBOARD_PREVIEW_CAPTION_ROLE','WINDOWS_GPUI_SYNTHETIC_CLIPBOARD_IMAGE_EXPLICIT_SEND_ONE_ROW')

class RuntimeScopeError(ValueError):pass

def require(c,code):
    if not c:raise RuntimeScopeError(code)

def unique(rows):
    result={}
    for key,value in rows:
        require(key not in result,'V021_RUNTIME_DUPLICATE_JSON');result[key]=value
    return result

def exact_fields(value,keys,code):require(isinstance(value,dict) and set(value)==set(keys),code)
def sha_bytes(raw):return hashlib.sha256(raw).hexdigest()
def safe(path,*,directory=False):
    require(isinstance(path,Path) and path.is_absolute() and path.resolve()==path and (path.is_dir() if directory else path.is_file()),'V021_RUNTIME_PRIVATE_PATH')
    require(not any(p.is_symlink() or getattr(p,'is_junction',lambda:False)() for p in (path,*path.parents)),'V021_RUNTIME_REPARSE_REFUSED')
    return path

def record(path,maximum=512*1024*1024):
    safe(path);size=path.stat().st_size;require(0<size<=maximum,'V021_RUNTIME_FILE_BOUND')
    with path.open('rb') as f:raw=hashlib.file_digest(f,'sha256').hexdigest()
    require(path.stat().st_size==size,'V021_RUNTIME_FILE_CHANGED');return {'size':size,'sha256':raw}

def read_json(path,maximum=16*1024*1024):
    pin=record(path,maximum);raw=path.read_bytes();require(len(raw)==pin['size'] and sha_bytes(raw)==pin['sha256'],'V021_RUNTIME_JSON_CHANGED')
    return json.loads(raw.decode('utf-8-sig'),object_pairs_hook=unique)

def product_pin():return {'commit':P,'tree':P_TREE,'cargo_lock_sha256':P_LOCK,'version':'0.2.1','features':FEATURES}
def hs_pin():return {'commit':HS,'tree':HS_TREE,'receipt_sha256':HS_RECEIPT}


def load_scope(raw,approved_digest):
    # The digest is independently supplied by the future owner authorization;
    # calculating it from a caller-created record is not consent. This module
    # never issues it, writes a scope file or enables a workflow.
    require(type(raw) is bytes and 0<len(raw)<=256*1024 and isinstance(approved_digest,str) and HEX64.fullmatch(approved_digest) and sha_bytes(raw)==approved_digest,'V021_RUNTIME_OWNER_SCOPE_PIN')
    doc=json.loads(raw.decode('utf-8'),object_pairs_hook=unique)
    exact_fields(doc,{'schema','status','product','hs','harness','run_id','ref','release_clearance'},'V021_RUNTIME_OWNER_SCOPE_SCHEMA')
    require(type(doc['schema']) is int and doc['schema']==1 and doc['status']==SCOPE and doc['product']==product_pin() and doc['hs']==hs_pin() and doc['ref']==REF and doc['release_clearance'] is False,'V021_RUNTIME_OWNER_SCOPE_IDENTITY')
    h=doc['harness'];exact_fields(h,{'commit','tree','workflow_sha256'},'V021_RUNTIME_HARNESS_SCHEMA')
    require(all(isinstance(h[k],str) and HEX40.fullmatch(h[k]) for k in ('commit','tree')) and h['commit'] not in {P,P_PARENT,HS,HLINK} and isinstance(h['workflow_sha256'],str) and HEX64.fullmatch(h['workflow_sha256']) and isinstance(doc['run_id'],str) and re.fullmatch(r'[1-9][0-9]{0,19}',doc['run_id']),'V021_RUNTIME_FRESH_HARNESS_PIN')
    return doc


def check_event(doc,env,event,system,machine,build):
    h=doc['harness'];head=h['commit'];run=doc['run_id']
    expected={'GITHUB_ACTIONS':'true','RUNNER_OS':'Windows','RUNNER_ENVIRONMENT':'github-hosted','ImageOS':'win22','GITHUB_REPOSITORY':REPO,'GITHUB_REPOSITORY_ID':str(REPO_ID),'GITHUB_REPOSITORY_OWNER':OWNER,'GITHUB_REPOSITORY_OWNER_ID':str(OWNER_ID),'GITHUB_ACTOR':OWNER,'GITHUB_TRIGGERING_ACTOR':OWNER,'GITHUB_ACTOR_ID':str(OWNER_ID),'GITHUB_REF':REF,'GITHUB_EVENT_NAME':'push','GITHUB_RUN_ATTEMPT':'1','GITHUB_SHA':head,'GITHUB_WORKFLOW_SHA':head,'GITHUB_WORKFLOW_REF':REPO+'/'+WORKFLOW+'@'+REF,'GITHUB_RUN_ID':run}
    require(system=='win32' and machine.lower() in ('amd64','x86_64') and build==20348 and all(env.get(k)==v for k,v in expected.items()),'V021_RUNTIME_ACTUAL_HOST_SCOPE')
    require(isinstance(event,dict) and event.get('ref')==REF and event.get('before')=='0'*40 and event.get('after')==head and event.get('created') is True and event.get('deleted') is False and event.get('forced') is False,'V021_RUNTIME_FIRST_OWNER_PUSH')
    repo=event.get('repository',{});owner=repo.get('owner',{});sender=event.get('sender',{})
    require(repo.get('private') is False and repo.get('id')==REPO_ID and repo.get('full_name')==REPO and owner.get('id')==OWNER_ID and owner.get('login')==OWNER and sender.get('id')==OWNER_ID and sender.get('login')==OWNER,'V021_RUNTIME_ACTUAL_OWNER_REPO')
    refused={'GH_TOKEN','GITHUB_TOKEN','GH_ENTERPRISE_TOKEN','GITHUB_ENTERPRISE_TOKEN','ACTIONS_ID_TOKEN_REQUEST_TOKEN','ACTIONS_ID_TOKEN_REQUEST_URL','LK_CUSTOM_WEBRTC','LK_DEBUG_WEBRTC','RUSTC','RUSTC_WRAPPER','RUSTC_WORKSPACE_WRAPPER','RUSTFLAGS','CARGO_ENCODED_RUSTFLAGS'}
    require(not any(k.upper() in refused and v for k,v in env.items()),'V021_RUNTIME_TOKEN_OR_OVERRIDE_REFUSED')


def git(path,*args,raw=False):
    result=subprocess.check_output(['git','--no-replace-objects','-C',str(path),*args],stderr=subprocess.DEVNULL,timeout=60,env=builder.clean_env(os.environ))
    return result if raw else result.decode('utf-8').strip()


@dataclass(frozen=True)
class Admission:
    scope_raw:bytes
    owner_scope_sha256:str
    harness:Path
    source:Path
    work:Path
    root:Path
    # Same in-process producer supplies the real freshly written link record
    # hash/size; not a transferable Hlink summary or an external PE receipt.
    fresh_link_pin:dict
    end:float


def check_paths(admission,run):
    a=admission;parent=a.harness.parent
    require(a.harness==ROOT and a.source==parent/('rh-v021-runtime-product-'+run) and a.work==parent/('rh-v021-runtime-source-'+run),'V021_RUNTIME_EXACT_SAME_JOB_SOURCE_ROOTS')
    require(a.root==artifact_root(a.source,run),'V021_RUNTIME_EXACT_SAME_JOB_HELD_ROOT')
    for path in (a.harness,a.source,a.work,a.root):safe(path,directory=True)
    require(all(not x.is_relative_to(y) and not y.is_relative_to(x) for i,x in enumerate((a.harness,a.source,a.work,a.root)) for y in (a.harness,a.source,a.work,a.root)[i+1:]),'V021_RUNTIME_ROOT_OVERLAP')
    require(type(a.end) in (float,int) and 0<a.end-time.monotonic()<=169*60,'V021_RUNTIME_PRIVATE_DEADLINE')


def verify_admission(a):
    require(type(a) is Admission and sys.platform=='win32','V021_RUNTIME_ACTUAL_ADMISSION_REQUIRED')
    doc=load_scope(a.scope_raw,a.owner_scope_sha256);h=doc['harness'];run=doc['run_id']
    event=read_json(Path(os.environ['GITHUB_EVENT_PATH']).resolve(),2*1024*1024)
    check_event(doc,os.environ,event,sys.platform,platform.machine(),sys.getwindowsversion().build)
    require(Path(os.environ['GITHUB_WORKSPACE']).resolve()==a.harness,'V021_RUNTIME_WORKSPACE')
    check_paths(a,run)
    require(git(a.harness,'rev-list','--parents','-n','1','HEAD').split()==[h['commit'],P] and git(a.harness,'rev-parse','HEAD^{tree}')==h['tree'] and not git(a.harness,'status','--porcelain','--untracked-files=normal'),'V021_RUNTIME_ACTUAL_HARNESS_TREE')
    require(git(a.harness,'rev-parse',HS+'^{tree}')==HS_TREE and git(a.harness,'show','-s','--format=%P',HS)==P and record(a.harness/WORKFLOW)['sha256']==h['workflow_sha256'],'V021_RUNTIME_HS_AND_WORKFLOW')
    protected=('Cargo.toml','Cargo.lock','crates','LICENSE','tools/native-notices/notice-sources','tools/native-sdk','tools/windows-installer','tools/voice-setup')
    require(not git(a.harness,'diff','--name-only',P,h['commit'],'--',*protected),'V021_RUNTIME_HARNESS_CHANGED_PRODUCT')
    require(git(a.source,'rev-parse','HEAD')==P and git(a.source,'rev-parse','HEAD^{tree}')==P_TREE and git(a.source,'show','-s','--format=%P',P)==P_PARENT and not git(a.source,'status','--porcelain','--untracked-files=normal') and record(a.source/'Cargo.lock')['sha256']==P_LOCK,'V021_RUNTIME_ACTUAL_PRODUCT_TREE')
    require(record(a.harness/SELECTOR)['sha256']==SELECTOR_SHA and git(a.harness,'show',HS+':'+SELECTOR,raw=True)==(a.harness/SELECTOR).read_bytes(),'V021_RUNTIME_REVIEWED_HS_SELECTOR')
    return doc


def verify_source(a):
    # Future harness must carry the exact independently authenticated Hs tool
    # bytes; absent on this source-only branch and no network fallback.
    import v021_source_selector as selector
    require(selector.SOURCE_PIN['source_commit']==P and selector.SOURCE_PIN['source_tree']==P_TREE and selector.source_identity(a.source)['lock_sha256']==P_LOCK,'V021_RUNTIME_SOURCE_SELECTOR_PIN')
    stage=a.work/'prepared';stage_pin=selector.stage_identity(a.source,stage)
    pair=a.work/'pair';prepared=pair/'prepared.json';original=pair/'original.json'
    require(record(prepared)['sha256']==PREPARED_RAW and record(original)['sha256']==ORIGINAL_RAW,'V021_RUNTIME_FRESH_NATIVE_SOURCE_OBSERVATIONS')
    selected=read_json(prepared);prior=read_json(original)
    selector.compare_native(selected,prior)
    require(selector.verify_notice_matrix(selected,pair/'prepared-notices')==PREPARED_NOTICES and selector.verify_notice_matrix(prior,pair/'original-notices')==ORIGINAL_NOTICES,'V021_RUNTIME_FRESH_SOURCE_NOTICES')
    return stage/'source',stage_pin,selected


def manifest_paths(root,work):
    evidence=root/'evidence';return {'desktop':root/'cargo-target'/TARGET/'release/relayhush-desktop.exe','server':root/'server-cargo-target'/TARGET/'release/relayhush-server.exe','sdk':root/'custom-sdk/lib/webrtc.lib','sdk_notice':root/'custom-sdk/LICENSE.md','desktop_trace':evidence/'desktop_artifacts.jsonl','server_trace':evidence/'server_artifacts.jsonl','desktop_map':evidence/'relayhush-desktop.map','server_map':evidence/'server.map','desktop_rsp':evidence/'desktop_link_inputs.rsp','server_rsp':evidence/'server_link_inputs.rsp','desktop_imports':evidence/'pe_imports.stdout','desktop_dependents':evidence/'pe_dependents.stdout','server_imports':evidence/'server_imports.stdout','server_dependents':evidence/'server_dependents.stdout','screen':evidence/'final_evidence_screen.stdout','shaders':evidence/'gpui-linked-shaders.json','fxc':evidence/'gpui-shader-compiler-binding.json','gn':evidence/'gn-default.json','source_original_proof':work/'prepared/gain-baseline/stage-prov.json','source_renderer_proof':work/'prepared/gpui-clipboard-prov.json','prepared_graph':work/'pair/prepared.json','original_graph':work/'pair/original.json'}


def check_link_receipt(receipt,doc,records,stage_pin):
    exact_fields(receipt,{'schema','status','product','hs','harness','run_id','ref','stage','files','checks','release_clearance'},'V021_RUNTIME_LINK_RECORD_SCHEMA')
    require(type(receipt['schema']) is int and receipt['schema']==1 and receipt['status']==LINK_STATUS and receipt['product']==product_pin() and receipt['hs']==hs_pin() and receipt['harness']==doc['harness'] and receipt['run_id']==doc['run_id'] and receipt['ref']==REF and receipt['stage']==stage_pin and receipt['files']==records and receipt['release_clearance'] is False,'V021_RUNTIME_SAME_RUN_LINK_RECORD')
    checks={'source_pair':True,'desktop_link_screen':True,'server_static_crt_screen':True,'link_inputs':True,'split_trace_source_union':True,'shader_binding':True,'application_execution':False,'runtime':False,'rights_clearance':False,'package':False,'distribution':False}
    require(receipt['checks']==checks and all(type(value) is bool for value in receipt['checks'].values()),'V021_RUNTIME_LINK_CHECK_SCOPE')


def pe_x64(path):
    safe(path)
    with path.open('rb') as stream:
        dos=stream.read(64);require(len(dos)==64 and dos[:2]==b'MZ','V021_RUNTIME_PE_DOS_HEADER')
        offset=int.from_bytes(dos[60:64],'little');require(64<=offset<=1024*1024,'V021_RUNTIME_PE_HEADER_BOUND')
        stream.seek(offset);require(stream.read(6)==b'PE\x00\x00\x64\x86','V021_RUNTIME_PE_X64')


def trace_role(path,exe,role,stage):
    record(path,128*1024*1024);rows=[json.loads(line,object_pairs_hook=unique) for line in path.read_text(encoding='utf-8-sig').splitlines() if line.strip()]
    require(rows and rows[-1].get('reason')=='build-finished' and rows[-1].get('success') is True and sum(x.get('reason')=='build-finished' for x in rows)==1,'V021_RUNTIME_FRESH_TRACE_FINISHED')
    name='relayhush-'+role;matched=[row for row in rows if row.get('reason')=='compiler-artifact' and row.get('target',{}).get('name')==name and row['target'].get('kind')==['bin']]
    require(len(matched)==1 and all(row.get('fresh') is False for row in rows if row.get('reason')=='compiler-artifact'),'V021_RUNTIME_FRESH_TRACE_ARTIFACTS')
    row=matched[0];pid=row.get('package_id','');suffix='#'+name+'@0.2.1';manifest=stage/'crates'/role/'Cargo.toml'
    require(pid.startswith('path+file:') and pid.endswith(suffix),'V021_RUNTIME_TRACE_VERSION')
    uri=urlsplit(pid[5:-len(suffix)]);require(uri.scheme=='file' and not uri.netloc and not uri.query and not uri.fragment and Path(url2pathname(uri.path)).resolve()==manifest.parent and Path(row.get('manifest_path') or '').resolve()==manifest and Path(row.get('executable') or '').resolve()==exe,'V021_RUNTIME_TRACE_REAL_SOURCE_OR_EXE')
    features=final.FINAL_FEATURES if role=='desktop' else final.FINAL_SERVER_FEATURES
    require(isinstance(row.get('features'),list) and len(row['features'])==len(features) and set(row['features'])==features,'V021_RUNTIME_TRACE_EXACT_FEATURES')


def split_graph(files,actual):
    import native_package_evidence as native
    expected={row['name']+'@'+row['version']:[set(instance.split(','))-{''} for instance in row['features']] for list_name in ('packages','workspace','patched_packages') for row in actual[list_name]}
    require(len(expected)==444,'V021_RUNTIME_FULL_SOURCE_GRAPH_SCOPE')
    observed={}
    for role in ('desktop','server'):
        rows=native.compiler_artifact_inventory(files[role+'_trace'])
        for row in rows['artifacts']:
            key=row['id'];flags=set(row['features']);require(key in expected and any(flags<=instance for instance in expected[key]),'V021_RUNTIME_TRACE_UNMODELED_COMPONENT_OR_FEATURE')
            observed.setdefault(key,set()).update(flags)
    require(set(observed)==set(expected) and all(observed[key]==set().union(*values) for key,values in expected.items()),'V021_RUNTIME_TRACE_INCOMPLETE_SOURCE_UNION')


def verify_held(a):
    doc=verify_admission(a);stage,stage_pin,actual=verify_source(a);files=manifest_paths(a.root,a.work);pins={key:record(path) for key,path in files.items()}
    link=a.root/'evidence'/LINK_NAME
    require(record(link,64*1024)==a.fresh_link_pin,'V021_RUNTIME_SAME_PROCESS_LINK_PIN')
    check_link_receipt(read_json(link,64*1024),doc,pins,stage_pin)
    require(pins['desktop']!=pins['server'] and pins['sdk']['size']>1000000,'V021_RUNTIME_ACTUAL_CUSTOM_CANDIDATE')
    built=a.root/'sdk/webrtc-sys/libwebrtc/src/out-rh-nf/obj/webrtc.lib'
    require(record(built)==pins['sdk'] and record(built.parents[1]/'LICENSE.md')==pins['sdk_notice'],'V021_RUNTIME_CUSTOM_SDK_ORIGIN')
    for role in ('desktop','server'):pe_x64(files[role]);trace_role(files[role+'_trace'],files[role],role,stage)
    split_graph(files,actual)
    builder.check_server_crt(files['server_dependents'].read_text(encoding='utf-8-sig'),files['server_imports'].read_text(encoding='utf-8-sig'))
    import verify_pe_imports as pe
    imports=pe.dlls(files['desktop_dependents'].read_text(encoding='utf-8-sig'))|pe.dlls(files['desktop_imports'].read_text(encoding='utf-8-sig'))
    require(not any(x[:-4] in pe.CRT or x.startswith(('api-ms-win-crt-','ext-ms-win-crt-')) for x in imports),'V021_RUNTIME_DESKTOP_DYNAMIC_CRT')
    require('SCREENING PASSED:' in files['screen'].read_text(encoding='utf-8-sig'),'V021_RUNTIME_CUSTOM_NATIVE_SCREEN')
    import gpui_embedded_shaders as shaders
    shader=read_json(files['shaders'],16384);shaders.recheck(a.root/'cargo-target',files['desktop'],shader,pins['desktop'])
    fxc=read_json(files['fxc']);require(fxc['status']=='exact-16-renderer-objects-reproduced-not-rights-approval' and fxc['profile']=='release' and fxc['executable']==pins['desktop'] and fxc['held_shader_receipt']==pins['shaders'] and fxc['objects']==shader['objects'] and fxc['unique_objects']==shader['unique_objects'] and fxc['duplicate_groups']==shader['duplicate_groups'],'V021_RUNTIME_EXACT_SHADER_BINDING')
    require({key:record(path) for key,path in files.items()}==pins and record(link,64*1024)==a.fresh_link_pin,'V021_RUNTIME_HELD_BYTES_CHANGED')
    return (files['desktop'],files['server'],{'relayhush-desktop.exe':pins['desktop'],'relayhush-server.exe':pins['server']})


def self_check(text):return builder._check_exact_self_check(text,'0.2.1')
def attachment_check(text):return tuple(line for line in text.splitlines() if line in set(ATTACHMENT_MARKERS))==ATTACHMENT_MARKERS

def exact_checks(checks):
    return isinstance(checks,dict) and set(checks)==CHECKS and all(isinstance(row,dict) and set(row)=={'status','evidence'} and row['status']=='passed' and isinstance(row['evidence'],str) and row['evidence'].strip() for row in checks.values())


def run(a):
    """Future explicit same-process admission only; five existing real scenarios."""
    desktop,server,pins=verify_held(a)
    out=a.root/'evidence/package_runtime_acceptance.json';receipt=a.root/'evidence/v021-runtime-only-receipt.json'
    log=a.root/'evidence/v021-private-runtime.log'
    selfcheck=a.root/'evidence/desktop_self_check.stdout'
    require(all(not os.path.lexists(p) for p in (out,receipt,log,selfcheck)) and a.end-time.monotonic()>=15*60,'V021_RUNTIME_FRESH_RESULT_AND_BUDGET')
    checks={}
    def same():require(verify_held(a)==(desktop,server,pins),'V021_RUNTIME_HELD_PAIR_CHANGED')
    try:
        with log.open('x',encoding='utf-8',newline='\n') as private,redirect_stdout(private),redirect_stderr(private):
            checks['private-server-auth-text']=final._auth_text_smoke(desktop,server,a.root,pins,self_check,self_check_receipt=selfcheck)
            same();require(checks['private-server-auth-text']['status']=='passed','V021_RUNTIME_AUTH_FAILED')
            contained=media._run_contained_media_worker(a.source,a.root,desktop,server,pins,a.end,ordinary=False)
            require(set(contained)==set(media.RUNTIME_KEYS),'V021_RUNTIME_CONTAINED_CHECK_SET');checks.update(contained)
            same();require(all(row['status']=='passed' for row in contained.values()),'V021_RUNTIME_CONTAINED_FAILED')
            checks['windows-normal-gui-flow']=final._run_private_gui(a.source,a.root,desktop,server,pins,a.end,attachment_check=attachment_check)
            same();require(exact_checks(checks),'V021_RUNTIME_EXACT_FIVE_CHECKS_REQUIRED')
    except (ValueError,TypeError,KeyError,OSError,RuntimeScopeError,final.FinalError,builder.BuildError,media.MediaEvidenceError,subprocess.SubprocessError):
        # Do not silently erase the actually attempted rows or turn failures
        # into success. This is not a fabricated complete runtime receipt.
        if not out.exists():final.write_json(out,{'status':'partial-not-approved','executables':pins,'checks':checks})
        raise RuntimeScopeError('V021_RUNTIME_INCOMPLETE_NO_CLEARANCE') from None
    same();accepted_scope=verify_admission(a);self_pin=record(selfcheck,1024*1024)
    acceptance=final.runtime_acceptance(pins,checks);require(acceptance['status']=='actual-exact-candidate-passed','V021_RUNTIME_FIVE_CHECKS_FAILED')
    final.write_json(out,acceptance)
    # The acceptance file alone cannot qualify a future .1 collector; the
    # following separate same-held receipt is mandatory. Never overwrite an
    # observed result if final readback fails.
    same();require(record(selfcheck,1024*1024)==self_pin,'V021_RUNTIME_SELF_CHECK_CHANGED')
    value={'schema':1,'scope':'same-held-v021-five-runtime-checks-only-not-distribution','product':product_pin(),'hs':hs_pin(),'harness':accepted_scope['harness'],'run_id':accepted_scope['run_id'],'link_record':a.fresh_link_pin,'self_check':self_pin,'runtime_record':record(out),'release_clearance':False}
    final.write_json(receipt,value)
    return value
