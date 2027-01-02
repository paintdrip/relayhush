#!/usr/bin/env python3
"""One separately authorized exact private linked-byte observation; no application execution/export."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import sys
import time

import build_noffmpeg_windows as builder
import check_v021_compiled_observation as source_checks
from final_artifact_root import artifact_root

ROOT=Path(__file__).resolve().parents[1]
PRODUCT='fcde0dd876de8e903a91bff33a4ef3dd608128fb'
PRODUCT_TREE='846c0bb5846abd16cb7798d005db50f0ba755a09'
MAIN='ff8af076233d7fcd470a70d1c697979b7dbe2102'
MAIN_TREE='f1d1c0384635be9ed967792edcbd35ffd6a9f94a'
HS='56b45b264356c5c80011b5db6ae8995d47116869'
HS_TREE='b16997eda72708a8a7d4307ef134c4f35a5b173d'
REF='refs/heads/reserved/v021-private-link-fcde0dd-r3'
HS_SELECTOR='tools/native-notices/v021_source_selector.py'
STOCK_SOURCE='scripts/check_v021_compiled_observation.py'
SELECTOR_SHA='e19172db29b6f7fac788ba331f02fa41af9f16907f7437f0a2bacc39b6dc7dc1'
STOCK_CHECK_SHA='7f0113f053944f0f3fb328f7602a7708271bdd69558d431ccb4a191355039180'
ALLOWED={'scripts/build_noffmpeg_windows.py','scripts/v021_private_link.py','scripts/test_v021_private_link.py',HS_SELECTOR,STOCK_SOURCE,'.github/workflows/v021-private-link-only.yml','docs/V021-PRIVATE-LINK-ONLY.md','AGENTS.md','README.md'}
PE_FEATURES=source_checks.BIN_FEATURES
TARGET=builder.TARGET
HEX40=re.compile(r'[0-9a-f]{40}\Z')
HEX64=re.compile(r'[0-9a-f]{64}\Z')
class PrivateLinkError(ValueError):pass

def require(c,r):
    if not c:raise PrivateLinkError(r)
def git(root,*args):return subprocess.check_output(['git','-C',str(root),*args],stderr=subprocess.DEVNULL,encoding='utf-8',errors='strict',timeout=60).strip()
def sha(raw):return hashlib.sha256(raw).hexdigest()
def digest(path):
    require(path.is_file() and path.resolve()==path and not path.is_symlink() and 0<path.stat().st_size<=512*1024*1024,'PRIVATE_LINK_FILE')
    with path.open('rb') as f:return {'bytes':path.stat().st_size,'sha256':hashlib.file_digest(f,'sha256').hexdigest()}

def check_scope(env,event,head,system,windows_build):
    expected={'GITHUB_ACTIONS':'true','RUNNER_OS':'Windows','RUNNER_ENVIRONMENT':'github-hosted','GITHUB_REPOSITORY':'paintdrip/relayhush','GITHUB_REPOSITORY_ID':'1511597455','GITHUB_REPOSITORY_OWNER':'paintdrip','GITHUB_REPOSITORY_OWNER_ID':'108071652','GITHUB_ACTOR':'paintdrip','GITHUB_ACTOR_ID':'108071652','GITHUB_TRIGGERING_ACTOR':'paintdrip','GITHUB_EVENT_NAME':'push','GITHUB_RUN_ATTEMPT':'1','GITHUB_REF':REF,'GITHUB_SHA':head,'GITHUB_WORKFLOW_SHA':head,'GITHUB_WORKFLOW_REF':'paintdrip/relayhush/.github/workflows/v021-private-link-only.yml@'+REF,'ImageOS':'win22'}
    require(system=='win32' and windows_build==20348 and all(env.get(k)==v for k,v in expected.items()) and HEX40.fullmatch(head) and re.fullmatch(r'[1-9][0-9]{0,20}',env.get('GITHUB_RUN_ID','')),'PRIVATE_LINK_HOST')
    require(isinstance(event,dict) and event.get('ref')==REF and event.get('after')==head and event.get('before')=='0'*40 and event.get('created') is True and event.get('deleted') is False and event.get('forced') is False,'PRIVATE_LINK_EVENT')
    require(not any(env.get(k) for k in ('GH_TOKEN','GITHUB_TOKEN','GH_ENTERPRISE_TOKEN','GITHUB_ENTERPRISE_TOKEN','ACTIONS_ID_TOKEN_REQUEST_URL','ACTIONS_ID_TOKEN_REQUEST_TOKEN')),'PRIVATE_LINK_NO_API_OR_OIDC_TOKEN')
    repo=event.get('repository',{});sender=event.get('sender',{})
    require(repo.get('private') is False and repo.get('id')==1511597455 and repo.get('full_name')=='paintdrip/relayhush' and repo.get('owner',{}).get('id')==108071652 and repo.get('owner',{}).get('login')=='paintdrip' and sender.get('id')==108071652 and sender.get('login')=='paintdrip','PRIVATE_LINK_OWNER')

def exact_tracked_bytes(root,commit):
    require(git(root,'rev-parse','HEAD')==commit and not git(root,'status','--porcelain','--ignored','--untracked-files=all'),'PRIVATE_LINK_TRACKED_ONLY')
    raw=subprocess.check_output(['git','-C',str(root),'ls-tree','-r','-z',commit],stderr=subprocess.DEVNULL,timeout=60);require(0<len(raw)<=2*1024*1024,'PRIVATE_LINK_TREE_BOUND');rows=raw.split(b'\0');require(rows[-1]==b'','PRIVATE_LINK_TREE_FORMAT')
    for row in rows[:-1]:
        meta,name=row.split(b'\t',1);mode,kind,oid=meta.decode('ascii').split();name=name.decode('utf-8');f=root/name
        require(mode in ('100644','100755') and kind=='blob' and f.is_file() and f.resolve()==f and not f.is_symlink(),'PRIVATE_LINK_TREE_FILE')
        content=f.read_bytes()
        if name=='SETUP-VOICE-WINDOWS.cmd':
            # Sole explicit checkout CRLF transformation in .gitattributes.
            require(b'\r\n' in content and b'\n' not in content.replace(b'\r\n',b''),'PRIVATE_LINK_CMD_EOL')
            content=content.replace(b'\r\n',b'\n')
        calculated=hashlib.sha1(b'blob '+str(len(content)).encode()+b'\0'+content).hexdigest()
        require(calculated==oid,'PRIVATE_LINK_TRACKED_BLOB_BYTES')

def clean_worker_env(env):
    out=builder.clean_env(env);out['GITHUB_EVENT_PATH']=env['GITHUB_EVENT_PATH']
    for key in list(out):
        upper=key.upper()
        if upper.startswith(('CARGO_','RUSTC_','ACTIONS_RUNTIME_','ACTIONS_CACHE_','ACTIONS_RESULTS_','ACTIONS_ID_TOKEN','GIT_CONFIG_')) or upper in {'RUSTC','RUSTUP_TOOLCHAIN','GH_ENTERPRISE_TOKEN','GITHUB_ENTERPRISE_TOKEN','GITHUB_TOKEN','GH_TOKEN','GIT_ASKPASS','SSH_ASKPASS','GIT_SSH_COMMAND','HTTP_PROXY','HTTPS_PROXY','ALL_PROXY','NO_PROXY','GITHUB_OUTPUT','GITHUB_ENV','GITHUB_PATH','GITHUB_STEP_SUMMARY','DEPOT_TOOLS_REPORT_BUILD'}:out.pop(key,None)
    out.update(GIT_CONFIG_COUNT='3',GIT_CONFIG_KEY_0='core.longpaths',GIT_CONFIG_VALUE_0='true',GIT_CONFIG_KEY_1='core.autocrlf',GIT_CONFIG_VALUE_1='false',GIT_CONFIG_KEY_2='credential.helper',GIT_CONFIG_VALUE_2='',GIT_CONFIG_GLOBAL='NUL',GIT_CONFIG_SYSTEM='NUL',GIT_CONFIG_NOSYSTEM='1',GIT_TERMINAL_PROMPT='0',RUSTUP_TOOLCHAIN=builder.RUST,PYTHONDONTWRITEBYTECODE='1',CARGO_TERM_COLOR='never',CARGO_BUILD_JOBS='4',DEPOT_TOOLS_METRICS='0',DEPOT_TOOLS_COLLECT_METRICS='0')
    return out

def private_builder_env(env):
    out=clean_worker_env(env)
    out.pop('GITHUB_EVENT_PATH',None)
    out.update(CARGO_HOME=env['CARGO_HOME'],CARGO_NET_OFFLINE='true')
    return out

def require_no_cargo_override(path):
    for ancestor in (path,*path.parents):
        require(not (ancestor/'.cargo/config').exists() and not (ancestor/'.cargo/config.toml').exists(),'PRIVATE_LINK_CARGO_CONFIG')


def validate_host():
    root=ROOT.resolve();head=git(root,'rev-parse','HEAD');event_path=Path(os.environ['GITHUB_EVENT_PATH']);require(0<event_path.stat().st_size<=2*1024*1024,'PRIVATE_LINK_EVENT_BOUND');event=json.loads(event_path.read_bytes())
    check_scope(os.environ,event,head,sys.platform,sys.getwindowsversion().build if sys.platform=='win32' else 0)
    require(platform.machine().lower() in ('amd64','x86_64') and Path(os.environ['GITHUB_WORKSPACE']).resolve()==root,'PRIVATE_LINK_ROOT')
    require(git(root,'show','-s','--format=%P',head)==PRODUCT and git(root,'rev-parse',PRODUCT+'^{tree}')==PRODUCT_TREE and git(root,'show','-s','--format=%P',PRODUCT)==MAIN and git(root,'rev-parse',MAIN+'^{tree}')==MAIN_TREE,'PRIVATE_LINK_ANCESTRY')
    exact_tracked_bytes(root,head)
    require(git(root,'remote','get-url','origin') in ('https://github.com/paintdrip/relayhush','https://github.com/paintdrip/relayhush.git'),'PRIVATE_LINK_PUBLIC_ORIGIN')
    cfg=subprocess.run(['git','-C',str(root),'config','--local','--get-regexp',r'(^credential\.|^http\..*extraheader$)'],capture_output=True,timeout=30)
    require(cfg.returncode==1 and not cfg.stdout,'PRIVATE_LINK_NO_CHECKOUT_CREDENTIAL')
    require(set(git(root,'diff','--name-only',PRODUCT,head).splitlines())==ALLOWED and not git(root,'status','--porcelain','--untracked-files=all'),'PRIVATE_LINK_DIRTY_OR_DELTA')
    require(sha((root/HS_SELECTOR).read_bytes())==SELECTOR_SHA and sha((root/STOCK_SOURCE).read_bytes())==STOCK_CHECK_SHA,'PRIVATE_LINK_REVIEWED_TOOLS')
    require(source_checks.PRODUCT_PUBLIC==PRODUCT and source_checks.OBS_PUBLIC==HS and source_checks.OBSERVATION_TREE==HS_TREE and source_checks.HS_RUN==53247244743 and source_checks.HS_JOB==164896056857,'PRIVATE_LINK_HS_IDENTITY')
    require(not any(os.environ.get(k) for k in ('RUSTC','RUSTC_WRAPPER','RUSTC_WORKSPACE_WRAPPER','RUSTFLAGS','CARGO_ENCODED_RUSTFLAGS','CARGO_TARGET_X86_64_PC_WINDOWS_MSVC_LINKER','LK_CUSTOM_WEBRTC','LK_DEBUG_WEBRTC','GPUI_SHADERS_DIR','GPUI_FXC_PATH')),'PRIVATE_LINK_COMPILER_OVERRIDE')
    return head

def paths():
    run=os.environ['GITHUB_RUN_ID'];base=ROOT.parent
    require(re.fullmatch(r'[1-9][0-9]{0,20}',run),'PRIVATE_LINK_RUN')
    return base/('rh-v021-private-product-'+run),base/('rh-v021-private-source-'+run),base/('rh-v021-private-log-'+run)

def actual_toolchain():
    locations=[Path(subprocess.check_output(['rustup','which','--toolchain',builder.RUST,n],encoding='utf-8',errors='strict',timeout=30).strip()) for n in ('rustc','cargo')]
    require(all(x.is_file() and x.resolve()==x and x.name.lower()==n+'.exe' for x,n in zip(locations,('rustc','cargo'))) and locations[0].parent==locations[1].parent,'PRIVATE_LINK_RUSTUP_TOOLS')
    rust=subprocess.check_output([str(locations[0]),'-Vv'],encoding='utf-8',errors='strict',timeout=30)
    cargo=subprocess.check_output([str(locations[1]),'-Vv'],encoding='utf-8',errors='strict',timeout=30)
    require(subprocess.check_output(['rustc','-Vv'],encoding='utf-8',errors='strict',timeout=30)==rust and subprocess.check_output(['cargo','-Vv'],encoding='utf-8',errors='strict',timeout=30)==cargo,'PRIVATE_LINK_ACTUAL_PATH_TOOLS')
    require('host: '+TARGET in rust.splitlines() and 'host: '+TARGET in cargo.splitlines() and 'commit-hash: '+builder.RUST_COMMIT in rust.splitlines() and cargo.startswith('cargo 1.101.0 '),'PRIVATE_LINK_PINNED_RUST')

def verify_hs_object():
    # Fetch only the previously authenticated exact source observation object.
    # No new refs, no credentials, no historical release branch.
    subprocess.run(['git','-C',str(ROOT),'fetch','--no-tags','--no-write-fetch-head','--depth=3','origin',HS],check=True,timeout=120,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    require(git(ROOT,'rev-parse',HS+'^{tree}')==HS_TREE and git(ROOT,'show','-s','--format=%P',HS)==PRODUCT,'PRIVATE_LINK_EXACT_HS_TREE')
    raw=subprocess.check_output(['git','-C',str(ROOT),'show',HS+':'+HS_SELECTOR],timeout=30)
    require(raw==(ROOT/HS_SELECTOR).read_bytes(),'PRIVATE_LINK_HS_SELECTOR_BYTES')

def prepare_source():
    validate_host();actual_toolchain();source,work,_=paths();require(not source.exists() and not work.exists(),'PRIVATE_LINK_FRESH_SOURCE')
    verify_hs_object()
    subprocess.run(['git','-C',str(ROOT),'worktree','add','--detach','--quiet',str(source),PRODUCT],check=True,timeout=60)
    exact_tracked_bytes(source,PRODUCT);require_no_cargo_override(source);require_no_cargo_override(work)
    work.mkdir();os.environ['CARGO_HOME']=str(work/'cargo-home');os.environ['CARGO_TARGET_DIR']=str(work/'query-target');os.environ['CARGO_BUILD_BUILD_DIR']=str(work/'query-build')
    require(not (work/'cargo-home').exists(),'PRIVATE_LINK_FRESH_CARGO_HOME')
    require(os.environ.get('CARGO_TERM_COLOR')=='never' and os.environ.get('RUSTUP_TOOLCHAIN')==builder.RUST,'PRIVATE_LINK_CLEAN_TOOLCHAIN_ENV')
    require(source_checks.selector.source_identity(source)['commit']==PRODUCT,'PRIVATE_LINK_SOURCE_PIN')
    subprocess.run(['cargo','fetch','--locked'],cwd=source,check=True,timeout=300,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    os.environ['CARGO_NET_OFFLINE']='true'
    from prepare_gpui_member_sources import prepare
    import gpui_prepared_inventory as paired
    project=prepare(source,work/'prepared',PRODUCT,source_checks.archive_cache())
    source_checks.selector.stage_identity(source,work/'prepared')
    paired.run(source,work/'prepared',work/'pair')
    actual,_,_=source_checks.checked_source_pair(work/'pair')
    metadata=subprocess.check_output(['cargo','metadata','--locked','--offline','--no-default-features','--features',source_checks.FEATURES,'--format-version','1'],cwd=project,timeout=120)
    require(0<len(metadata)<=32*1024*1024,'PRIVATE_LINK_METADATA_BOUND');(work/'metadata.json').write_bytes(metadata)
    source_checks.metadata_ids(json.loads(metadata.decode('utf-8',errors='strict'),object_pairs_hook=source_checks.unique),actual,project)
    return source,project

def verify_build_handoff():
    require_worker_capture();validate_host();actual_toolchain();source,work,_=paths();stage=work/'prepared'
    require(source.is_dir() and stage.is_dir() and source.resolve()==source and stage.resolve()==stage and os.environ.get('CARGO_HOME')==str(work/'cargo-home') and os.environ.get('CARGO_NET_OFFLINE')=='true','PRIVATE_LINK_HANDOFF')
    require(subprocess.run(['git','-C',str(source),'symbolic-ref','-q','HEAD'],capture_output=True).returncode==1,'PRIVATE_LINK_PRODUCT_NOT_DETACHED')
    exact_tracked_bytes(source,PRODUCT);require_no_cargo_override(stage/'source')
    require(not any((work/'cargo-home'/name).exists() for name in ('config','config.toml','credentials','credentials.toml')),'PRIVATE_LINK_NO_CARGO_CREDENTIAL_OR_CONFIG')
    require(source_checks.selector.source_identity(source)['commit']==PRODUCT,'PRIVATE_LINK_SOURCE_RECHECK')
    source_checks.selector.stage_identity(source,stage);source_checks.checked_source_pair(work/'pair')
    return source,stage/'source'

def check_trace(trace,exe,role,ids,packages,target):
    # Exact .1 per-role compiler-artifact and fresh successful build; the
    # common independently checked source graph is distinct from split link traces.
    text=source_checks.read_cargo_text(trace,128*1024*1024,trace=True);records=[json.loads(line,object_pairs_hook=source_checks.unique) for line in text.split('\n') if line.strip()]
    finished=[r for r in records if r.get('reason')=='build-finished'];require(len(finished)==1 and finished[0].get('success') is True and records[-1]==finished[0],'PRIVATE_LINK_TRACE_FINISHED')
    matches=[r for r in records if r.get('reason')=='compiler-artifact' and r.get('target',{}).get('name')=='relayhush-'+role and r['target'].get('kind')==['bin']]
    require(len(matches)==1,'PRIVATE_LINK_TRACE_EXE_COUNT');r=matches[0]
    require(r['package_id'].startswith('path+file:') and r['package_id'].endswith('#relayhush-'+role+'@0.2.1') and r.get('fresh') is False and tuple(sorted(r['features']))==PE_FEATURES[role] and Path(r['executable']).resolve()==exe,'PRIVATE_LINK_TRACE_EXE_IDENTITY')
    built=set();executed=set()
    for r in records:
        require(r.get('reason') in ('compiler-artifact','compiler-message','build-script-executed','build-finished'),'PRIVATE_LINK_TRACE_REASON')
        if r.get('reason')=='build-script-executed':
            require(r.get('package_id') in ids,'PRIVATE_LINK_TRACE_SCRIPT_ID');executed.add(r['package_id'])
        if r.get('reason')!='compiler-artifact':continue
        require(r.get('fresh') is False and r.get('package_id') in ids,'PRIVATE_LINK_TRACE_NONFRESH_OR_ID')
        pkg=packages[ids[r['package_id']]];tr=r['target']
        if 'custom-build' in tr['kind']:built.add(r['package_id'])
        fields=('name','kind','crate_types','src_path')
        require(any(all(t.get(k)==tr.get(k) for k in fields) for t in pkg['targets']),'PRIVATE_LINK_TRACE_TARGET_METADATA')
        if 'manifest_path' in r:require(Path(r['manifest_path']).resolve()==Path(pkg['manifest_path']).resolve(),'PRIVATE_LINK_TRACE_MANIFEST')
        for name in r['filenames']:
            f=Path(name);require(f.is_absolute() and f.resolve()==f and f.is_relative_to(target) and f.is_file(),'PRIVATE_LINK_TRACE_OUTPUT')
    require(built==executed,'PRIVATE_LINK_TRACE_BUILD_SCRIPT_SCOPE')
    return len([r for r in records if r.get('reason')=='compiler-artifact'])

def check_split_artifact_scope(desktop_trace,server_trace,actual):
    # The source oracle is the independently verified three-root closure.
    # Split linking unifies features per invocation; never pretend the exact
    # combined instance structure is a split trace. Bind complete package IDs
    # and the full observed feature-token union to that independent model.
    import native_package_evidence as evidence
    expected=source_checks.expected_rows(actual);observed={}
    for path in (desktop_trace,server_trace):
        rows=evidence.compiler_artifact_inventory(path)
        for row in rows['artifacts']:
            identity=row['id'];require(identity in expected,'PRIVATE_LINK_UNMODELED_COMPONENT')
            flags=set(row['features']);require(any(flags<=set(instance) for instance in expected[identity][1]),'PRIVATE_LINK_UNMODELED_FEATURES')
            observed.setdefault(identity,set()).update(flags)
    require(set(observed)==set(expected) and all(observed[k]==set().union(*map(set,v[1])) for k,v in expected.items()),'PRIVATE_LINK_INCOMPLETE_SPLIT_TRACE')
    return len(observed)


# Finite fixed paths; raw bytes never transferred. This record binds actual
# same-process proof outputs, not the independent approval of any legal terms.
def manifest_paths(root):
    ev=root/'evidence';return {'sdk':root/'custom-sdk/lib/webrtc.lib','sdk_notice':root/'custom-sdk/LICENSE.md','gn':ev/'gn-default.json','desktop':root/'cargo-target'/TARGET/'release/relayhush-desktop.exe','server':root/'server-cargo-target'/TARGET/'release/relayhush-server.exe','desktop_map':ev/'relayhush-desktop.map','server_map':ev/'server.map','desktop_trace':ev/'desktop_artifacts.jsonl','server_trace':ev/'server_artifacts.jsonl','desktop_rsp':ev/'desktop_link_inputs.rsp','server_rsp':ev/'server_link_inputs.rsp','desktop_imports':ev/'pe-imports-and-dependents.txt','server_imports':ev/'server_imports.stdout','server_dependents':ev/'server_dependents.stdout','shaders':ev/'gpui-linked-shaders.json','fxc':ev/'gpui-shader-compiler-binding.json','screen':ev/'final_evidence_screen.stdout'}

def check_desktop_crt(dependents,imports):
    # Only the GPUI desktop imports the four separately inspected OS libraries.
    # The server and text-only import policies are deliberately unchanged.
    import verify_pe_imports as pe
    extra={'dwrite.dll','icuuc.dll','msdmo.dll','uiautomationcore.dll'}
    try:
        direct=pe.dlls(dependents)
        imported=pe.dlls(imports)
    except ValueError:
        raise PrivateLinkError('PRIVATE_LINK_DESKTOP_EMPTY_REPORT') from None
    require(direct==imported,'PRIVATE_LINK_DESKTOP_IMPORT_DISAGREEMENT')
    require({'dwrite.dll','uiautomationcore.dll'}<=direct,'PRIVATE_LINK_DESKTOP_GPUI_DLLS')
    require(not any(n[:-4] in pe.CRT or n.startswith(('api-ms-win-crt-','ext-ms-win-crt-'))
                    for n in direct),'PRIVATE_LINK_DESKTOP_DYNAMIC_CRT')
    for name in sorted(direct):
        if name not in extra:
            try:
                builder.check_server_crt(name,name)
            except ValueError:
                raise PrivateLinkError('PRIVATE_LINK_DESKTOP_UNREVIEWED_DLL') from None


def check_held_server_crt(files):
    # The desktop and server have distinct link/import evidence. Re-read the
    # actual server files, not the differently named desktop dumpbin output.
    builder.check_server_crt(files['server_dependents'].read_text(encoding='utf-8-sig'),
                             files['server_imports'].read_text(encoding='utf-8-sig'))

def finish_link_only(r,root,source,project,held_inputs,archive_sha,notice_sha):
    try:
        return _finish_link_only(r,root,source,project,held_inputs,archive_sha,notice_sha)
    except Exception as exc:
        # Worker output stays private. Only this fixed classification can be
        # subsequently surfaced by the parent; neither str(exc) nor a path.
        _,_,logs=paths()
        with (logs/'inspection_failure.txt').open('x',encoding='ascii') as f:
            f.write(inspection_error_label(exc))
        raise

def _finish_link_only(r,root,source,project,held_inputs,archive_sha,notice_sha):
    mark_phase('INSPECT_LINK_INPUTS')
    require(set(held_inputs)=={'desktop','server'} and all(isinstance(v,dict) and v.get('rsp_input_path_count',0)>0 and v.get('verbose_search_count',0)>0 for v in held_inputs.values()),'PRIVATE_LINK_LINK_INPUT_OBSERVATIONS')
    mark_phase('INSPECT_SOURCE_RECHECK')
    require((source,project)==verify_build_handoff(),'PRIVATE_LINK_POST_LINK_SOURCE')
    import verify_desktop_icon as icon
    import gpui_embedded_shaders as shaders
    mark_phase('INSPECT_MANIFEST')
    files=manifest_paths(root);records={label:digest(path) for label,path in files.items()}
    mark_phase('INSPECT_SDK_ORIGIN')
    built=root/'sdk/webrtc-sys/libwebrtc/src/out-rh-nf/obj/webrtc.lib'
    require(records['sdk']['sha256']==archive_sha and digest(built)==records['sdk'] and digest(built.parents[1]/'LICENSE.md')==records['sdk_notice'] and records['sdk_notice']['sha256']==notice_sha,'PRIVATE_LINK_SDK_ORIGIN_BYTES')
    mark_phase('INSPECT_METADATA')
    actual,_,_=source_checks.checked_source_pair(paths()[1]/'pair')
    metadata=source_checks.read_cargo_text(paths()[1]/'metadata.json',32*1024*1024)
    ids,packages=source_checks.metadata_ids(json.loads(metadata,object_pairs_hook=source_checks.unique),actual,project)
    mark_phase('INSPECT_DESKTOP_TRACE')
    check_trace(files['desktop_trace'],files['desktop'],'desktop',ids,packages,root/'cargo-target')
    mark_phase('INSPECT_SERVER_TRACE')
    check_trace(files['server_trace'],files['server'],'server',ids,packages,root/'server-cargo-target')
    mark_phase('INSPECT_PE_CRT')
    require(records['desktop']!=records['server'],'PRIVATE_LINK_DISTINCT_PES')
    check_held_server_crt(files)
    mark_phase('INSPECT_DESKTOP_CRT')
    deps=(root/'evidence/pe_dependents.stdout').read_bytes()
    imports=(root/'evidence/pe_imports.stdout').read_bytes()
    require(deps+b'\n'+imports==files['desktop_imports'].read_bytes(),'PRIVATE_LINK_DESKTOP_IMPORT_BYTES')
    check_desktop_crt(deps.decode('utf-8-sig'),imports.decode('utf-8-sig'))
    mark_phase('INSPECT_SPLIT_SCOPE')
    require(check_split_artifact_scope(files['desktop_trace'],files['server_trace'],actual)==444,'PRIVATE_LINK_SPLIT_SCOPE')
    mark_phase('INSPECT_PE_HEADERS')
    for role in ('desktop','server'):source_checks.pe_pin(files[role])
    mark_phase('INSPECT_ICON')
    require(icon.verify(files['desktop'].read_bytes(),(source/'crates/desktop/assets/relayhush.ico').read_bytes())==15,'PRIVATE_LINK_ICON')
    mark_phase('INSPECT_SHADERS')
    held=json.loads(files['shaders'].read_text(encoding='utf-8-sig'));shaders.recheck(root/'cargo-target',files['desktop'],held,source_checks.pe_pin(files['desktop']))
    require(held['profile']=='release' and len(held['objects'])==16,'PRIVATE_LINK_SHADER_COUNT')
    mark_phase('INSPECT_SCREEN')
    require('SCREENING PASSED:' in files['screen'].read_text(encoding='utf-8-sig'),'PRIVATE_LINK_NO_H26X_SCREEN')
    mark_phase('INSPECT_READBACK')
    require({label:digest(path) for label,path in files.items()}==records,'PRIVATE_LINK_BYTES_CHANGED')
    mark_phase('INSPECT_SUMMARY')
    value={'schema':1,'scope':'private_exact_link_and_inspection_only','product':PRODUCT,'harness':git(ROOT,'rev-parse','HEAD'),'hs':HS,'hs_receipt_sha256':source_checks.HS_RECEIPT_SHA,'checks':{'source_pair':True,'desktop_link_screen':True,'server_static_crt_screen':True,'link_inputs':True,'split_trace_source_union':True,'shader_binding':True,'application_execution':False,'runtime':False,'rights_clearance':False,'package':False,'distribution':False},'files':records}
    raw=(json.dumps(value,ensure_ascii=True,sort_keys=True,separators=(',',':'))+'\n').encode();require(len(raw)<=8192,'PRIVATE_LINK_SUMMARY_BOUND')
    with (root/'evidence/private-link-summary.json').open('xb') as f:f.write(raw)

STAGES={'SOURCE','SDK','LINK_DESKTOP','LINK_SERVER','INSPECT',
        'INSPECT_LINK_INPUTS','INSPECT_SOURCE_RECHECK','INSPECT_MANIFEST',
        'INSPECT_SDK_ORIGIN','INSPECT_METADATA','INSPECT_DESKTOP_TRACE',
        'INSPECT_SERVER_TRACE','INSPECT_PE_CRT','INSPECT_DESKTOP_CRT','INSPECT_SPLIT_SCOPE',
        'INSPECT_PE_HEADERS','INSPECT_ICON','INSPECT_SHADERS',
        'INSPECT_SCREEN','INSPECT_READBACK','INSPECT_SUMMARY',
        'INSPECT_LAUNCHER_READBACK'}

# Literal finite set of source-authored diagnostics; no arbitrary prefix or
# user/compiler text is ever copied to a public Actions log.
INSPECTION_ERROR_CODES=frozenset({
    'PRIVATE_LINK_LINK_INPUT_OBSERVATIONS','PRIVATE_LINK_POST_LINK_SOURCE',
    'PRIVATE_LINK_FILE','PRIVATE_LINK_SDK_ORIGIN_BYTES','PRIVATE_LINK_TRACE_FINISHED',
    'PRIVATE_LINK_TRACE_EXE_COUNT','PRIVATE_LINK_TRACE_EXE_IDENTITY','PRIVATE_LINK_TRACE_REASON',
    'PRIVATE_LINK_TRACE_SCRIPT_ID','PRIVATE_LINK_TRACE_NONFRESH_OR_ID','PRIVATE_LINK_TRACE_TARGET_METADATA',
    'PRIVATE_LINK_TRACE_MANIFEST','PRIVATE_LINK_TRACE_OUTPUT','PRIVATE_LINK_TRACE_BUILD_SCRIPT_SCOPE',
    'PRIVATE_LINK_UNMODELED_COMPONENT','PRIVATE_LINK_UNMODELED_FEATURES','PRIVATE_LINK_INCOMPLETE_SPLIT_TRACE',
    'PRIVATE_LINK_DISTINCT_PES','PRIVATE_LINK_SPLIT_SCOPE','PRIVATE_LINK_ICON',
    'PRIVATE_LINK_SHADER_COUNT','PRIVATE_LINK_NO_H26X_SCREEN','PRIVATE_LINK_BYTES_CHANGED',
    'PRIVATE_LINK_DESKTOP_IMPORT_BYTES','PRIVATE_LINK_DESKTOP_EMPTY_REPORT','PRIVATE_LINK_DESKTOP_IMPORT_DISAGREEMENT',
    'PRIVATE_LINK_DESKTOP_GPUI_DLLS','PRIVATE_LINK_DESKTOP_DYNAMIC_CRT','PRIVATE_LINK_DESKTOP_UNREVIEWED_DLL',
    'PRIVATE_LINK_SUMMARY_BOUND','SERVER_DYNAMIC_CRT_IMPORT','ORDINARY_CARGO_RAW_CONTROL',
    'ORDINARY_CARGO_TRACE_LINE_SEPARATOR','ORDINARY_CARGO_TEXT_BOUND','ORDINARY_DUPLICATE_JSON_FIELD',
    'ORDINARY_AMBIGUOUS_METADATA','ORDINARY_METADATA_MANIFEST','ORDINARY_REGISTRY_IDENTITY',
    'ORDINARY_LOCAL_MANIFEST','ORDINARY_UNDECLARED_FEATURE','ORDINARY_INCOMPLETE_METADATA',
    'ORDINARY_DUPLICATE_COMPONENT','ORDINARY_BAD_FEATURE_INSTANCE','ORDINARY_PE_HEADER',
    'ORDINARY_PE_OFFSET','ORDINARY_X64_PE32_PLUS','ORDINARY_FILE_PATH_OR_SIZE',
    'ORDINARY_BOUNDED_SOURCE_PAIR','ORDINARY_INDEPENDENT_CANONICAL_SOURCE_MODEL',
    'ORDINARY_FRESH_RAW_PAIR_DIFFERS_FROM_ACTUAL_HS','ORDINARY_FRESH_NOTICE_PAIR_DIFFERS_FROM_ACTUAL_HS',
    'ORDINARY_EXACT_SOURCE_SCOPE','PRIVATE_LINK_HANDOFF','PRIVATE_LINK_PRODUCT_NOT_DETACHED',
    'PRIVATE_LINK_NO_CARGO_CREDENTIAL_OR_CONFIG','PRIVATE_LINK_SOURCE_RECHECK','PRIVATE_LINK_TRACKED_ONLY',
    'PRIVATE_LINK_TRACKED_BLOB_BYTES','PRIVATE_LINK_TREE_FILE','PRIVATE_LINK_CARGO_CONFIG'})
INSPECTION_ERROR_TYPES=frozenset({'ValueError','PrivateLinkError','BuildError','ReviewError',
    'OSError','FileNotFoundError','PermissionError','UnicodeDecodeError','JSONDecodeError',
    'KeyError','TypeError','TimeoutExpired','CalledProcessError','UnexpectedError'})

def inspection_error_label(exc):
    if isinstance(exc, (ValueError,builder.BuildError)) and len(exc.args)==1 and type(exc.args[0]) is str and exc.args[0] in INSPECTION_ERROR_CODES:
        return exc.args[0]
    kind=type(exc).__name__
    return kind if kind in INSPECTION_ERROR_TYPES else 'UnexpectedError'


def mark_phase(phase):
    require(phase in STAGES,'PRIVATE_LINK_PHASE')
    _,_,logs=paths();require(logs.is_dir() and logs.resolve()==logs,'PRIVATE_LINK_LOG_ROOT')
    (logs/'phase.txt').write_text(phase,encoding='ascii')

def require_worker_capture():
    _,_,logs=paths()
    for fd,name in ((1,'worker.stdout'),(2,'worker.stderr')):
        require((logs/name).is_file() and os.path.samestat(os.fstat(fd),(logs/name).stat()),'PRIVATE_LINK_UNCAPTURED_WORKER')

def worker():
    validate_host();require_worker_capture()
    deadline=float(os.environ['RH_PRIVATE_LINK_DEADLINE']);require(time.monotonic()<deadline<=time.monotonic()+169*60,'PRIVATE_LINK_DEADLINE')
    mark_phase('SOURCE');prepare_source()
    return builder.main(private_link=True,absolute_deadline=deadline)

def launcher():
    deadline=time.monotonic()+169*60
    head=validate_host();source,work,logs=paths();require(not logs.exists(),'PRIVATE_LINK_LOG_ROOT');logs.mkdir()
    env=clean_worker_env(os.environ);env['RH_PRIVATE_LINK_DEADLINE']=str(deadline)
    # Capture the *entire* child process, including legacy builder diagnostics.
    with (logs/'worker.stdout').open('xb') as out,(logs/'worker.stderr').open('xb') as err:
        child=subprocess.Popen([sys.executable,'-B',str(Path(__file__).resolve()),'--worker'],cwd=ROOT,env=env,stdin=subprocess.DEVNULL,stdout=out,stderr=err,creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
        try:result=child.wait(timeout=max(1,deadline-time.monotonic()-15))
        finally:
            if child.poll() is None:
                subprocess.run(['taskkill.exe','/PID',str(child.pid),'/T','/F'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=10,check=False)
                try:child.wait(timeout=3)
                except subprocess.TimeoutExpired:child.kill();child.wait(timeout=2)
    require(result==0,'PRIVATE_LINK_WORKER_FAILED')
    mark_phase('INSPECT_LAUNCHER_READBACK')
    root=artifact_root(source,os.environ['GITHUB_RUN_ID']);raw=(root/'evidence/private-link-summary.json').read_bytes();require(0<len(raw)<=8192,'PRIVATE_LINK_SUMMARY_MISSING')
    d=json.loads(raw,object_pairs_hook=source_checks.unique)
    require(set(d)=={'schema','scope','product','harness','hs','hs_receipt_sha256','checks','files'} and (d['schema'],d['scope'],d['product'],d['harness'],d['hs'],d['hs_receipt_sha256'])==(1,'private_exact_link_and_inspection_only',PRODUCT,head,HS,source_checks.HS_RECEIPT_SHA),'PRIVATE_LINK_SUMMARY_IDENTITY')
    require(d['checks']=={'source_pair':True,'desktop_link_screen':True,'server_static_crt_screen':True,'link_inputs':True,'split_trace_source_union':True,'shader_binding':True,'application_execution':False,'runtime':False,'rights_clearance':False,'package':False,'distribution':False},'PRIVATE_LINK_SUMMARY_SCOPE')
    require(d['files']=={label:digest(path) for label,path in manifest_paths(root).items()},'PRIVATE_LINK_SUMMARY_READBACK')
    print('V021_PRIVATE_LINK_ONLY_PASS '+json.dumps(d,sort_keys=True,separators=(',',':')),flush=True)

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--worker',action='store_true');args=parser.parse_args()
    try:
        if args.worker:raise SystemExit(worker())
        launcher()
    except Exception:
        # Only a fixed stage marker, never child error/exception detail or raw paths.
        stage='SCOPE'
        if not args.worker:
            try:
                value=(paths()[2]/'phase.txt').read_text(encoding='ascii')
                if value in STAGES:stage=value
            except Exception:pass
        detail=''
        if not args.worker and stage.startswith('INSPECT'):
            try:
                failure=paths()[2]/'inspection_failure.txt'
                if failure.is_file() and failure.stat().st_size<=100:
                    value=failure.read_text(encoding='ascii')
                    if value in INSPECTION_ERROR_CODES|INSPECTION_ERROR_TYPES:
                        detail=' code='+value
            except Exception:pass
        raise SystemExit('V021_PRIVATE_LINK_ONLY_BLOCKED stage='+stage+detail+' no_runtime_or_distribution_clearance') from None
