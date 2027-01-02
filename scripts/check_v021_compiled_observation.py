#!/usr/bin/env python3
"""Ordinary one-host stock SDK release-profile compile: private facts, no package or clearance."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import struct
import subprocess
import sys

from rehearse_v021_prepared_source import (load_model,compare_actual,project_stage_proofs,exact_archive_cache,
    MODEL,MEDIA_PROOF,RENDERER_PROOF,STAGE_LOCK,STAGE_MANIFEST,RENDERER_TREE,SOURCE_LOCK,
    git,sha,require)

ROOT=Path(__file__).resolve().parents[1]
OBSERVATION_TREE='da6686dd89c0aa9e9fda1d9aea72ebcf732007f5'
OBS_LOCAL='c1ec25e8236c86430b91af0f7d13ae2b132d2557'
PRODUCT_LOCAL='c5bc090642780e5910eb2e372523e4c394f0250c'
OBS_PUBLIC='7f619b37b1a903828028110f95a9a7b36ecff156'
PRODUCT_PUBLIC='6ca6c0ee880039ce6dd05b413601ac79380b4017'
PREVIOUS_REPORT_SHA='749df671a37007e9dc4157b9222523be5bda905b3ea7fc0c4a6a59d847a3721b'
PREVIOUS_INVENTORY_SHA='155b87517d4d1e8093e61cac7310da0c86d91cfe2bacd63dacdb0b1a889cb601'
PREVIOUS_CANONICAL_SHA='7eadf84a1531acf44ee19e88cd2aafd42d8c8172ef92b3c88d6323d995325ef0'
PRODUCT_TREE='b516c99532cb2f0e1f218ffd68271497dc458e50'
MAIN_COMMIT='8bae82bc79ce554d7222f5f1e0f613373ba2f5a3'
MAIN_TREE='298e7d366778a62f5d2738ce1714ca0ff0067566'
REF='refs/heads/review/v021-compiled-observation-r3-20270102-8bae82b'
# First observation stopped in fixtures before any source/SDK/compile. Never rerun it.
FAILED_PREDECESSOR_RUN='53242049579'
FAILED_PREDECESSOR_JOB='164879400474'
FAILED_PREDECESSOR_PUBLIC='cb2a1e3aed9d4082f1801e7bb239d1f5b4fb3ff9'
FAILED_R2_RUN='53242628957'
FAILED_R2_PUBLIC='56d76499191195b26c76a9fbed12244388c67c75'
TARGET='x86_64-pc-windows-msvc'
RUST_COMMIT='4fe83d837d4fb63f0c49e9bf5c74ea07cb8ced25'
REG='registry+https://github.com/rust-lang/crates.io-index'
ROOTS=('relayhush-desktop','relayhush-server','relayhush-updater')
FEATURES='relayhush-desktop/stable-client,relayhush-desktop/voice-vp8-only,relayhush-server/sfu-gateway'
BIN_FEATURES={'desktop':('gpui-shell','isolated-media-evidence','portable-provenance','stable-client','voice','voice-vp8-only'),
              'server':('sfu-gateway',)}
SDK_PINS={'zip':(114386732,'464c2aff2ff84f78e08c205a21cff82ef093a2532cf0bd800bb34347a0f0360c'),
          'lib':(89444106,'e689652042882eabab203d3763a2d83095813f9cf62d7cbf0ee0999a431caf86'),
          'notice':(None,'118329b312ed24efd1ae1a7b16c1ce51f7890d30ddc7e7075a04a9cd30c096c2')}


# Fixed public stage names only, never raw exception text or private paths.
PHASES=frozenset(('scope','source','metadata_command','metadata_decode','compile_command',
                  'trace_decode','graph_pe_scope','stock_bundle','shader','self_check','readback','report'))
CURRENT_PHASE='scope'

def phase(name):
    global CURRENT_PHASE
    require(name in PHASES,'ORDINARY_UNKNOWN_PHASE')
    CURRENT_PHASE=name

def failure_receipt(name,exc):
    label=str(exc)
    if not re.fullmatch(r'ORDINARY_[A-Z0-9_]{1,100}',label):
        kind=type(exc).__name__
        label=kind if kind in {'UnicodeDecodeError','JSONDecodeError','ValueError','OSError','FileNotFoundError',
            'PermissionError','KeyError','TypeError','TimeoutExpired','CalledProcessError','ReviewError'} else 'UnexpectedError'
    return 'V021_ORDINARY_STOCK_COMPILE_BLOCKED phase='+ (name if name in PHASES else 'unknown')+' '+label

def read_cargo_text(path,limit,*,trace=False):
    # Cargo emits UTF-8 independently of the Windows ANSI/system locale. Keep
    # actual bytes; accept an optional BOM, reject invalid Unicode and raw controls.
    require(path.is_file() and 0<path.stat().st_size<=limit,'ORDINARY_CARGO_TEXT_BOUND')
    raw=path.read_bytes()
    require(0<len(raw)<=limit,'ORDINARY_CARGO_TEXT_BOUND')
    text=raw.decode('utf-8-sig',errors='strict')
    require(not re.search(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]',text),
            'ORDINARY_CARGO_RAW_CONTROL')
    if trace:
        require(not re.search(r'[\u2028\u2029]',text),'ORDINARY_CARGO_TRACE_LINE_SEPARATOR')
    return text


def require_lineage(harness_parents,obs,obs_tree,obs_parents,product,product_tree,product_parents,main_tree,*,hosted=False):
    pair=(obs,product)
    require(pair==(OBS_PUBLIC,PRODUCT_PUBLIC) if hosted else pair in ((OBS_PUBLIC,PRODUCT_PUBLIC),(OBS_LOCAL,PRODUCT_LOCAL)),
            'ORDINARY_EXACT_OBSERVED_PRODUCT_COMMITS')
    require(harness_parents==[obs] and obs_tree==OBSERVATION_TREE and obs_parents==[product] and
            product_tree==PRODUCT_TREE and product_parents==[MAIN_COMMIT] and main_tree==MAIN_TREE,
            'ORDINARY_EXACT_THREE_GENERATIONS_REQUIRED')


def unique(rows):
    result=dict(rows)
    require(len(result)==len(rows),'ORDINARY_DUPLICATE_JSON_FIELD')
    return result


def expected_rows(model):
    out={}
    for section,kind in (('packages','registry'),('workspace','workspace'),('patched_packages','patched')):
        for p in model[section]:
            identity=p['name']+'@'+p['version']
            require(identity not in out,'ORDINARY_DUPLICATE_COMPONENT')
            instances={tuple(sorted(f.split(','))) if f else () for f in p['features']}
            require(instances and len(instances)==len(p['features']) and
                    all(len(f)==len(set(f)) and all(f) for f in instances),'ORDINARY_BAD_FEATURE_INSTANCE')
            out[identity]=(kind,instances)
    return out


def compare_trace(rows,ids,model):
    observed={};built=set();executed=set();finished=0;artifact_count=0;messages=0;builds=0
    for row in rows:
        reason=row.get('reason')
        if reason=='build-finished':
            require(row.get('success') is True,'ORDINARY_CARGO_FAILED');finished+=1
            continue
        require(finished==0 and reason in ('compiler-artifact','compiler-message','build-script-executed'),
                'ORDINARY_UNKNOWN_CARGO_RECORD')
        identity=ids.get(row.get('package_id'))
        require(identity in model,'ORDINARY_UNMODELED_COMPILER_PACKAGE')
        if reason=='compiler-message':
            messages+=1;continue
        if reason=='build-script-executed':
            executed.add(identity);builds+=1;continue
        artifact_count+=1
        require(row.get('fresh') is False,'ORDINARY_NONFRESH_COMPILER_ARTIFACT')
        flags=row.get('features')
        require(isinstance(flags,list) and all(isinstance(f,str) and f for f in flags) and
                len(flags)==len(set(flags)),'ORDINARY_MALFORMED_COMPILER_FEATURES')
        flags=tuple(sorted(flags))
        require(flags in model[identity][1],'ORDINARY_UNMODELED_FEATURE_INSTANCE')
        observed.setdefault(identity,set()).add(flags)
        if 'custom-build' in row['target']['kind']:built.add(identity)
    require(finished==1 and observed=={k:v[1] for k,v in model.items()},'ORDINARY_INCOMPLETE_COMPILER_SCOPE')
    require(built==executed,'ORDINARY_INCOMPLETE_BUILD_SCRIPT_SCOPE')
    return {'packages':len(observed),'feature_instances':sum(map(len,observed.values())),
            'compiler_artifacts':artifact_count,'compiler_messages':messages,'build_scripts':len(executed),'build_script_executions':builds}


def source_ids(source):
    source=source.resolve()
    require(source!=ROOT and not source.is_relative_to(ROOT) and not ROOT.is_relative_to(source),'ORDINARY_DISTINCT_SOURCE')
    obs=git(ROOT,'rev-parse','HEAD^')
    product=git(source,'rev-parse','HEAD')
    require_lineage(git(ROOT,'show','-s','--format=%P','HEAD').split(),obs,git(ROOT,'rev-parse',obs+'^{tree}'),
                    git(ROOT,'show','-s','--format=%P',obs).split(),product,git(source,'rev-parse','HEAD^{tree}'),
                    git(source,'show','-s','--format=%P','HEAD').split(),git(source,'rev-parse',MAIN_COMMIT+'^{tree}'),hosted=os.environ.get('GITHUB_ACTIONS')=='true')
    require(subprocess.run(['git','-C',str(source),'symbolic-ref','-q','HEAD'],check=False,capture_output=True).returncode==1,
            'ORDINARY_DETACHED_PRODUCT_REQUIRED')
    require(not git(ROOT,'status','--porcelain','--untracked-files=all') and
            not git(source,'status','--porcelain','--untracked-files=all'),'ORDINARY_DIRTY_SOURCE')
    require(sha((source/'Cargo.lock').read_bytes())==SOURCE_LOCK,'ORDINARY_PRODUCT_LOCK')
    return product,obs


def file_pin(path,limit=500_000_000):
    require(path.is_file() and path.resolve()==path and not path.is_symlink() and 0<path.stat().st_size<=limit,
            'ORDINARY_FILE_PATH_OR_SIZE')
    with path.open('rb') as stream:return {'size':path.stat().st_size,'sha256':hashlib.file_digest(stream,'sha256').hexdigest()}


def sdk_pins(archive,sdk):
    result={}
    for kind,path in (('zip',archive),('lib',sdk/'lib/webrtc.lib'),('notice',sdk/'LICENSE.md')):
        pin=file_pin(path);size,digest=SDK_PINS[kind]
        require(pin['sha256']==digest and (size is None or pin['size']==size),'ORDINARY_STOCK_SDK_BYTES')
        result[kind]=pin
    return result


def pe_pin(path):
    pin=file_pin(path)
    with path.open('rb') as stream:
        header=stream.read(64);require(len(header)==64 and header[:2]==b'MZ','ORDINARY_PE_HEADER')
        offset=struct.unpack_from('<I',header,60)[0]
        require(64<=offset<=pin['size']-26,'ORDINARY_PE_OFFSET')
        stream.seek(offset);pe=stream.read(26)
        require(pe[:4]==b'PE\0\0' and pe[4:6]==b'\x64\x86' and pe[24:26]==b'\x0b\x02','ORDINARY_X64_PE32_PLUS')
    return pin


def metadata_ids(metadata,model,project):
    expected=expected_rows(model);ids={};packages={}
    for package in metadata['packages']:
        identity=package['name']+'@'+package['version']
        if identity not in expected:continue
        require(identity not in packages and package['id'] not in ids,'ORDINARY_AMBIGUOUS_METADATA')
        kind,instances=expected[identity]
        manifest=Path(package['manifest_path']).resolve()
        require(manifest.is_file(),'ORDINARY_METADATA_MANIFEST')
        if kind=='registry':
            require(package['source']==REG and package['id']==REG+'#'+identity and
                    manifest.parent.name==package['name']+'-'+package['version'],'ORDINARY_REGISTRY_IDENTITY')
        else:
            name=package['name'];slug=name+'-'+package['version']
            rel=('patched-upstream/'+slug if kind=='patched' else
                 'crates/'+('relayhush-enum-compat' if name=='from_variants' else name.removeprefix('relayhush-')))
            require(package['source'] is None and package['id'].startswith('path+file:') and
                    manifest==project/rel/'Cargo.toml','ORDINARY_LOCAL_MANIFEST')
        require(all(all(f in package['features'] for f in instance) for instance in instances),'ORDINARY_UNDECLARED_FEATURE')
        ids[package['id']]=identity;packages[identity]=package
    require(set(packages)==set(expected),'ORDINARY_INCOMPLETE_METADATA')
    return ids,packages


def exact_targets(rows,ids,packages,target):
    binaries={}
    for row in rows:
        if row.get('reason')!='compiler-artifact':continue
        identity=ids[row['package_id']]
        target_row=row['target'];kind=target_row['kind'];name=target_row['name']
        fields=('name','kind','crate_types','src_path')
        require(any(all(t.get(k)==target_row.get(k) for k in fields) for t in packages[identity]['targets']),
                'ORDINARY_ARTIFACT_TARGET_METADATA_MISMATCH')
        if 'manifest_path' in row:
            require(Path(row['manifest_path']).resolve()==Path(packages[identity]['manifest_path']).resolve(),
                    'ORDINARY_ARTIFACT_MANIFEST_MISMATCH')
        for filename in row['filenames']:
            p=Path(filename)
            require(p.is_absolute() and p.resolve()==p and p.is_relative_to(target) and p.is_file(),
                    'ORDINARY_ARTIFACT_FILENAME_OUTSIDE_FRESH_TARGET')
        for role,features in BIN_FEATURES.items():
            if name=='relayhush-'+role and kind==['bin']:
                require(identity=='relayhush-'+role+'@0.2.1' and tuple(sorted(row['features']))==features and
                        role not in binaries,'ORDINARY_FRESH_PRODUCT_VERSION_OR_FEATURES')
                exe=target/TARGET/'release'/('relayhush-'+role+'.exe')
                require(Path(row['executable']).resolve()==exe and exe.is_file(),'ORDINARY_EXE_LOCATION')
                binaries[role]=exe
    require(set(binaries)==set(BIN_FEATURES),'ORDINARY_TWO_PRODUCT_EXECUTABLES')
    return binaries


def checked_notice_material(root,actual,native,bridge):
    checked={}
    for row in actual['packages']+actual['patched_packages']:
        prefix='rust/'+row['name']+'-'+row['version']+'/'
        for name,digest in list(native.crate_notice_files(row).items())+[
                ('upstream/'+n['revision']+'/'+n['upstream_path'],n['sha256']) for n in row['inherited_notices']]:
            rel=prefix+name
            require(rel not in checked and sha(bridge.path(root,rel).read_bytes())==digest,'ORDINARY_NOTICE_MISMATCH')
            checked[rel]=digest
    require(set(bridge.inventory(root))==set(checked)|{'NOT-FOR-DISTRIBUTION.txt'},'ORDINARY_NOTICE_SET')
    return len(checked),sha(json.dumps(checked,sort_keys=True,separators=(',',':')).encode())


def run_private(cmd,cwd,env,stdout,stderr,timeout):
    require(not stdout.exists() and not stderr.exists(),'ORDINARY_PRIVATE_COMMAND_OUTPUT_NOT_FRESH')
    with stdout.open('xb') as out,stderr.open('xb') as err:
        proc=subprocess.run(cmd,cwd=cwd,env=env,stdout=out,stderr=err,timeout=timeout)
    require(proc.returncode==0,'ORDINARY_PRIVATE_COMMAND_FAILED')


def run(source,work,archive,sdk):
    require(sys.platform=='win32' and platform.machine().lower() in ('amd64','x86_64') and
            all(os.environ.get(k)==v for k,v in {'GITHUB_ACTIONS':'true','RUNNER_ENVIRONMENT':'github-hosted',
                'GITHUB_REPOSITORY':'paintdrip/relayhush','GITHUB_ACTOR':'paintdrip','GITHUB_RUN_ATTEMPT':'1',
                'GITHUB_EVENT_NAME':'push','GITHUB_REF':REF,'GITHUB_SHA':git(ROOT,'rev-parse','HEAD')}.items()) and
            re.fullmatch(r'[1-9][0-9]{0,20}',os.environ.get('GITHUB_RUN_ID','')) and
            os.environ['GITHUB_RUN_ID'] not in (FAILED_PREDECESSOR_RUN,FAILED_R2_RUN) and
            os.environ['GITHUB_SHA'] not in (FAILED_PREDECESSOR_PUBLIC,FAILED_R2_PUBLIC),
            'ORDINARY_ACTUAL_WINDOWS_SCOPE')
    product,obs=source_ids(source);temp=Path(os.environ['RUNNER_TEMP']).resolve()
    harness=git(ROOT,'rev-parse','HEAD')
    require(work==temp/'rh-v021-compiled-private' and not work.exists() and
            sdk==temp/'rh-v021-stock-sdk'/'win-x64-release' and archive==temp/'rh-v021-stock-sdk.zip',
            'ORDINARY_EXACT_PRIVATE_ROOTS')
    require(not any(os.environ.get(k) for k in ('RUSTC','RUSTC_WRAPPER','RUSTC_WORKSPACE_WRAPPER','RUSTFLAGS',
                'CARGO_ENCODED_RUSTFLAGS','CARGO_TARGET_X86_64_PC_WINDOWS_MSVC_LINKER','GPUI_SHADERS_DIR','GPUI_FXC_PATH','LK_CUSTOM_WEBRTC')),
            'ORDINARY_UNEXPECTED_BUILD_OVERRIDE')
    cargo=subprocess.check_output(['cargo','-Vv'],text=True,encoding='utf-8',errors='strict');rustc=subprocess.check_output(['rustc','-Vv'],text=True,encoding='utf-8',errors='strict')
    require(cargo.startswith('cargo 1.101.0 ') and f'host: {TARGET}' in cargo.splitlines() and
            f'host: {TARGET}' in rustc.splitlines() and f'commit-hash: {RUST_COMMIT}' in rustc.splitlines(),
            'ORDINARY_PINNED_WINDOWS_TOOLCHAIN')
    phase('source')
    stock=sdk_pins(archive,sdk);model=load_model(MODEL);selected=expected_rows(model)
    sys.path[0:0]=[str(source/'scripts'),str(source/'tools/native-notices')]
    from prepare_gpui_member_sources import prepare
    import gpui_member_stage_review as verify
    import gpui_prepared_inventory as paired
    import native_package_evidence as native
    import verify_noffmpeg as rlib_proof
    import stock_windows_bundle_diagnostic as stock_diag
    import gpui_embedded_shaders as shaders
    import verify_desktop_icon as icon
    work.mkdir();stage=work/'prepared';pair=work/'source-pair';target=work/'compiler-target'
    env=dict(os.environ,CARGO_TARGET_DIR=str(target),CARGO_BUILD_BUILD_DIR=str(target),CARGO_NET_OFFLINE='true',
             CARGO_PROFILE_RELEASE_DEBUG='0',CARGO_INCREMENTAL='0',RUSTFLAGS='-C target-feature=+crt-static',
             LK_CUSTOM_WEBRTC=str(sdk))
    # Source query uses external output locations; no compiler/SDK overrides.
    os.environ['CARGO_TARGET_DIR']=str(work/'query-target')
    os.environ['CARGO_BUILD_BUILD_DIR']=str(work/'query-build')
    os.environ['CARGO_NET_OFFLINE']='true'
    project=prepare(source,stage,product,exact_archive_cache())
    verified=verify.verify(source,stage)
    require(verified['release_clearance'] is False and verified['member_tree_sha256']==RENDERER_TREE and
            verified['original_source_files']==172 and verified['changed_source_files']==3 and verified['patched_media_crates']==2,
            'ORDINARY_SOURCE_READBACK')
    media=stage/'stage-prov.json';renderer=stage/'gpui-clipboard-prov.json'
    proofs=(file_pin(media),file_pin(renderer))
    require(project_stage_proofs(media.read_bytes(),renderer.read_bytes(),product)==(MEDIA_PROOF,RENDERER_PROOF) and
            sha((project/'Cargo.lock').read_bytes())==STAGE_LOCK and sha((project/'Cargo.toml').read_bytes())==STAGE_MANIFEST,
            'ORDINARY_STAGE_PROOF_MISMATCH')
    paired.run(source,stage,pair)
    actual_path=pair/'prepared.json';actual_raw=actual_path.read_bytes()
    actual=json.loads(actual_raw,object_pairs_hook=unique);compare_actual(actual,model)
    require(sha(actual_raw)==PREVIOUS_INVENTORY_SHA and
            sha(json.dumps(actual,sort_keys=True,separators=(',',':')).encode())==PREVIOUS_CANONICAL_SHA,
            'ORDINARY_FRESH_INVENTORY_DIFFERS_FROM_PRIOR_ACTUAL_HOST')
    notices=pair/'prepared-notices';notice_count,notice_digest=checked_notice_material(notices,actual,native,paired.bridge)
    print(f'V021_ORDINARY_SOURCE_INPUTS_MATCH registry={len(actual["packages"])} workspace={len(actual["workspace"])} modified={len(actual["patched_packages"])} exact_notice_files={notice_count} no_release_clearance',flush=True)
    # The *same* three root/feature selection as inventory.inventory: one fresh
    # Cargo invocation prevents comparing separately unified feature closures.
    common=['--locked','--offline','--no-default-features','--features',FEATURES]
    md=work/'cargo-metadata.json'
    phase('metadata_command')
    run_private(['cargo','metadata',*common,'--format-version','1'],project,env,md,work/'metadata.stderr',120)
    phase('metadata_decode')
    metadata_text=read_cargo_text(md,32*1024*1024)
    ids,packages=metadata_ids(json.loads(metadata_text,object_pairs_hook=unique),actual,project)
    print(f'V021_ORDINARY_METADATA_MATCH selected_packages={len(ids)} strict_utf8',flush=True)
    require(not target.exists() and not (project/'target').exists(),'ORDINARY_FRESH_COMPILER_TARGET')
    trace=work/'compiler-artifacts.jsonl'
    phase('compile_command')
    run_private(['cargo','build',*common,'--release','--target',TARGET,
                 *[arg for p in ROOTS for arg in ('-p',p)],'--message-format','json'],
                project,env,trace,work/'compiler.stderr',2400)
    print('V021_ORDINARY_CARGO_RETURN_ZERO not_artifact_proof',flush=True)
    phase('trace_decode')
    require(trace.stat().st_size<=128*1024*1024,'ORDINARY_TRACE_BOUND')
    trace_text=read_cargo_text(trace,128*1024*1024,trace=True)
    records=[json.loads(line,object_pairs_hook=unique) for line in trace_text.split('\n') if line.strip()]
    phase('graph_pe_scope')
    summary=compare_trace(records,ids,selected)
    binaries=exact_targets(records,ids,packages,target)
    records_pin={role:pe_pin(path) for role,path in binaries.items()}
    require(records_pin['desktop']!=records_pin['server'],'ORDINARY_DISTINCT_PRODUCT_PES')
    old_scope=native.compiler_artifact_inventory(trace)
    require(set(old_scope['registry_ids'])=={k for k,(kind,_) in selected.items() if kind=='registry'} and
            set(old_scope['workspace_ids'])=={k for k,(kind,_) in selected.items() if kind!='registry'},
            'ORDINARY_LEGACY_TRACE_PROJECTION_MISMATCH')
    print(f'V021_ORDINARY_COMPILED_GRAPH_PE_MATCH packages={summary["packages"]} feature_instances={summary["feature_instances"]} x64_pe_count={len(records_pin)} no_release_clearance',flush=True)
    phase('stock_bundle')
    # Exact original stock archive member ↔ actual Rust bundled member, never custom SDK screening.
    ar=Path(os.environ['ProgramFiles'])/'LLVM/bin/llvm-ar.exe'
    require(ar.resolve()==ar and not ar.is_symlink(),'ORDINARY_LLVM_INSPECTOR_PATH')
    ar_pin=pe_pin(ar);v=subprocess.check_output([str(ar),'--version'],text=True,encoding='utf-8',errors='strict',timeout=30)
    require(re.findall(r'^\s*LLVM version (\d+\.\d+\.\d+)\s*$',v,re.M)==['20.1.8'],'ORDINARY_LLVM_INSPECTOR_VERSION')
    package_id=rlib_proof.staged_webrtc_package_id(metadata_text,project)
    rlib=rlib_proof.relayhush_rlib(trace_text,target,package_id=package_id)
    alias,bundled_name,member_sha=stock_diag.prove_stock_bundle_member(ar,sdk/'lib/webrtc.lib',rlib)
    print('V021_ORDINARY_STOCK_BUNDLE_MATCH no_release_clearance',flush=True)
    phase('shader')
    # Genuine x64 PE icon, all named D3D11 renderer objects in readonly mapped PE.
    desktop=binaries['desktop']
    icon_sizes=icon.verify(desktop.read_bytes(),(source/'crates/desktop/assets/relayhush.ico').read_bytes())
    held_shaders=shaders.observe(target,desktop)
    require(held_shaders['profile']=='release','ORDINARY_RELEASE_SHADER_PROFILE')
    held=work/'held-shaders.json';held.write_text(json.dumps(held_shaders,sort_keys=True,indent=2)+'\n',encoding='utf-8',errors='strict')
    # Existing version-neutral independent compiler reproduction, not the protected builder.
    run_private([sys.executable,'-B',str(source/'scripts/shader_compiler_binding.py'),'--target',str(target),
                 '--exe',str(desktop),'--trace',str(trace),'--held',str(held),'--output',str(work/'shader-reproduced.json'),'--release'],
                source,env,work/'shader.stdout',work/'shader.stderr',240)
    print('V021_ORDINARY_SHADER_REPRODUCTION_MATCH no_release_clearance',flush=True)
    phase('self_check')
    check=subprocess.run([str(desktop),'--self-check'],cwd=work,env=env,capture_output=True,timeout=30)
    require(check.returncode==0 and not check.stderr and len(check.stdout)<=8192,'ORDINARY_PRODUCT_SELF_CHECK')
    require('Relayhush 0.2.1 | native voice compiled: true | OS: windows | no devices accessed' in check.stdout.decode().splitlines() and
            'GPUI workbench compiled: true' in check.stdout.decode().splitlines(),'ORDINARY_COMPILED_PRODUCT_SELF_CHECK')
    phase('readback')
    require(verify.verify(source,stage)==verified and (file_pin(media),file_pin(renderer))==proofs and
            sha(actual_path.read_bytes())==sha(actual_raw) and checked_notice_material(notices,actual,native,paired.bridge)==(notice_count,notice_digest),
            'ORDINARY_SOURCE_OR_NOTICE_CHANGED_DURING_COMPILE')
    require(sdk_pins(archive,sdk)==stock and {role:pe_pin(path) for role,path in binaries.items()}==records_pin and
            file_pin(ar)==ar_pin,'ORDINARY_HELD_BYTES_CHANGED')
    shaders.recheck(target,desktop,held_shaders,records_pin['desktop'])
    # Private report is never uploaded. Console emits only these bounded aggregate digests.
    phase('report')
    result={'scope':'actual Windows ordinary stock SDK release-profile compile only','harness_commit':harness,
            'product_commit':product,'product_tree':PRODUCT_TREE,'source_observation_commit':obs,'baseline_commit':MAIN_COMMIT,
            'prior_source_report_sha256':PREVIOUS_REPORT_SHA,'prior_actual_inventory_sha256':PREVIOUS_INVENTORY_SHA,'source_inventory_sha256':sha(actual_raw),'trace':file_pin(trace,128*1024*1024),'trace_counts':summary,
            'notice_count':notice_count,'notice_digest':notice_digest,'sdk':stock,'executables':records_pin,
            'stock_bundled_member_sha256':member_sha,'icon_sizes':icon_sizes,'shader_objects':len(held_shaders['objects']),
            'shader_reproduction_sha256':file_pin(work/'shader-reproduced.json')['sha256'],
            'release_clearance':False,'native_release_ready':False,'physical_wan_verified':False,'raw_artifact_export':False}
    raw=(json.dumps(result,sort_keys=True,ensure_ascii=True)+'\n').encode()
    require(len(raw)<=16384,'ORDINARY_BOUNDED_REPORT')
    (work/'ordinary-compile-private.json').write_bytes(raw)
    print('V021_ORDINARY_STOCK_COMPILE_PASS '+raw.decode().strip(),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for n in ('source','work','archive','sdk'):p.add_argument('--'+n,type=Path,required=True)
    a=p.parse_args()
    try:run(a.source.resolve(),a.work.resolve(),a.archive.resolve(),a.sdk.resolve())
    except Exception as exc:
        # Fixed typed failures only; no private paths, raw compiler/source or SDK logs.
        raise SystemExit(failure_receipt(CURRENT_PHASE,exc)) from None
