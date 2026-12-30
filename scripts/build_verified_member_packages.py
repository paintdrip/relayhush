#!/usr/bin/env python3
"""Same-host local member assembly after independently authenticated exact review; no publication."""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import zipfile
import shutil
import stat

import build_noffmpeg_windows as builder
import final_native_candidate as final
import final_native_review_rendezvous as rendezvous
import restricted_member_transfer as transfer

PUBLIC_FILES={'relayhush-0.2.0-windows-x64-client.msi','relayhush-0.2.0-windows-x64-client.zip'}
PROOFS=('review.json','expected-graph.json','proofs/installer-toolchain-review.json','proofs/approved-native-installer.json')
HEX=re.compile(r'[a-f0-9]{64}')

def require(c,msg):
    if not c:raise ValueError(msg)

def regular(path):
    path=Path(path);require(path.is_file() and path.resolve()==path and not getattr(path.lstat(),'st_file_attributes',0)&0x400,'unsafe or missing file')
    return path

def sha(path):
    with regular(path).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def record(path):return {'sha256':sha(path),'size':path.stat().st_size}

def read_json(path):return rendezvous.read_json(regular(path))

def require_host(env,event,expected,actual,platform):
    try:final.validate_push_scope(env,event,expected,actual,platform)
    except final.FinalError as exc:raise ValueError(str(exc)) from exc
    require(env.get('GITHUB_ACTOR')=='paintdrip' and str(event.get('repository',{}).get('id'))==rendezvous.REPO_ID and str(event.get('repository',{}).get('owner',{}).get('id'))==rendezvous.OWNER_ID,'wrong first-party actor/repository')

def bind_installer_inputs(rec,support,candidate,source):
    require(rec['candidate']['commit']==source and rec['candidate']['product_version']=='0.2.0' and rec['inventory_sha256']==sha(candidate),'candidate/version mismatch')
    for name in PROOFS:
        require(name in rec['files'] and record(support/name)==rec['files'][name],'missing or changed signed installer proof: '+name)
    lock=read_json(support/PROOFS[3]);expected={'schema':'relayhush-native-installer-review-v1','source_commit':source,'product_version':'0.2.0','candidate_inventory_sha256':sha(candidate),'native_review_sha256':sha(support/PROOFS[0]),'expected_graph_sha256':sha(support/PROOFS[1]),'installer_toolchain_review_sha256':sha(support/PROOFS[2])}
    require(lock==expected,'signed installer lock mismatch')
    return lock

def member_asset_records(path):
    require(path.is_dir() and path.resolve()==path and set(p.name for p in path.iterdir())==PUBLIC_FILES,'unexpected member export inventory')
    return {name:record(path/name) for name in sorted(PUBLIC_FILES)}

def load_package(project):
    spec=importlib.util.spec_from_file_location('member_package',project/'tools/windows-installer/package.py');module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module

def tool_review(rec,support):
    review=read_json(support/PROOFS[2]);require(set(review)=={'wix_toolchain_lock_sha256','binary_streams','custom_actions','rights_proof'},'missing independently reviewed WiX streams and rights')
    rights=review['rights_proof'];require(set(rights)=={'path','sha256','size'} and rights['path'].startswith('proofs/') and rights['path'] in rec['files'],'WiX rights proof missing')
    require(record(support/rights['path'])==rec['files'][rights['path']]=={k:rights[k] for k in ('sha256','size')},'WiX rights proof changed')
    require(review['binary_streams']=={},'first-party client MSI must contain no embedded Binary streams')
    require(review['custom_actions']==[['LaunchClient','210','clientexe','']],'only explicit first-party launch action may be reviewed')
    return review

def clean_env():
    env=builder.clean_env(os.environ)
    return {k:v for k,v in env.items() if not re.search(r'(?i)TOKEN|SECRET|PASSWORD|CREDENTIAL|API_KEY|^RELAYHUSH_',k)}

def unpack_exact(archive,dest,expected):
    dest.mkdir();seen=set()
    with zipfile.ZipFile(archive) as z:
        require(len(z.infolist())==len(expected),'portable ZIP count mismatch')
        for entry in z.infolist():
            name=entry.filename;require(name in expected and name not in seen and not entry.is_dir() and not entry.flag_bits&1 and stat.S_IFMT(entry.external_attr>>16) in (0,stat.S_IFREG),'unexpected portable ZIP entry')
            seen.add(name);require(entry.file_size==expected[name]['size'],'portable ZIP size mismatch')
            path=dest/name;path.parent.mkdir(parents=True,exist_ok=True)
            with z.open(entry) as inp,path.open('xb') as out:shutil.copyfileobj(inp,out)
            require(record(path)==expected[name],'portable ZIP decoded byte mismatch')
    require(seen==set(expected),'portable ZIP missing payload')

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--expected-project-sha',required=True);p.add_argument('--build-root',type=Path,required=True);args=p.parse_args()
    project=Path(__file__).resolve().parents[1];root=args.build_root.resolve();env=clean_env();source=args.expected_project_sha
    require_host(os.environ,read_json(Path(os.environ['GITHUB_EVENT_PATH']).resolve()),source,final.git(project,'rev-parse','HEAD'),sys.platform)
    require(project==Path(os.environ['GITHUB_WORKSPACE']).resolve() and root==project.parent/('rh-nf-'+os.environ['GITHUB_RUN_ID']) and args.build_root.absolute()==root and root.is_dir(),'fixed original hosted build root required')
    exact=final.exact_checkout(project,source);final.verify_staged_source(project,root.parent/(root.name+'-source-stage'),exact)
    evidence=root/'evidence';public=root/'public-review/review-evidence.json';original=rendezvous.validate_public_json(public)
    require(original['candidate']['commit']==source and original['candidate']['run_id']==os.environ['GITHUB_RUN_ID'],'public evidence wrong original candidate')
    updated=evidence/'post_reference_review_summary.json';has_delta=updated.exists();summary=rendezvous.validate_public_json(updated) if has_delta else original
    candidate=root.parent/(root.name+('-private-review-reference' if has_delta else '-private-review'))/'candidate-inventory.json'
    support=root/'member-independent-reviewed-source'
    kw={'updated_public':summary} if has_delta else {}
    rec=rendezvous.wait_for_review(project,public,support,time.monotonic()+240,**kw)
    lock=bind_installer_inputs(rec,support,candidate,source);wix=tool_review(rec,support)
    require(rec['candidate']==summary['candidate'] and rec['candidate_executables']==summary['candidate_executables'] and rec['package_manifest']==summary['private_stage_manifest'],'review differs from exact current stage')
    desktop=root/'cargo-target'/builder.TARGET/'release/relayhush-desktop.exe';server=root/'server-cargo-target'/builder.TARGET/'release/relayhush-server.exe'
    final.require_same_bytes(rec['candidate_executables'],desktop,server)
    stage=root/'private-package-stage';module=load_package(project)
    require(module.validate_payload(stage,rec['package_manifest'])==sorted(rec['package_manifest']),'exact reviewed stage mismatch')
    paths=module._validate_locked_native_paths(stage,candidate,support/'review.json',support/'expected-graph.json',support,'0.2.0',lock,support/PROOFS[2],env=env)
    work=root/'member-local-work';work.mkdir();export=root/'member-local-assets';export.mkdir()
    payloads={}
    for flavor in ('msi','portable'):
        dest=work/flavor;files=module.derive_payload(stage,paths,rec['package_manifest'],dest,'native',flavor)
        payloads[flavor]={name:record(dest/name) for name in files};require(payloads[flavor]['relayhush-desktop.exe']==rec['candidate_executables']['relayhush-desktop.exe'],'member executable mismatch')
    msi=export/'relayhush-0.2.0-windows-x64-client.msi';portable=export/'relayhush-0.2.0-windows-x64-client.zip';wxs=work/'member.wxs'
    wxs.write_text(module.render_wix(work/'msi',sorted(payloads['msi']),'0.2.0','native'),encoding='utf-8')
    subprocess.run(['pwsh','-NoProfile','-File',str(project/'tools/windows-installer/build-msi.ps1'),'-Source',str(wxs),'-Output',str(msi)],check=True,env=env,timeout=180)
    module.write_portable(work/'portable',sorted(payloads['portable']),portable)
    unpack_exact(portable,work/'decoded portable',payloads['portable'])
    proof=evidence/'member-msi-inspection.json'
    subprocess.run([sys.executable,str(project/'scripts/inspect_member_msi.py'),'--msi',str(msi),'--proof',str(support/PROOFS[2]),'--output',str(proof)],check=True,env=env,timeout=60)
    smoke=evidence/'member-install-smoke.json';manifest=work/'payload-records.json';manifest.write_text(json.dumps(payloads),encoding='utf-8')
    assets=member_asset_records(export)
    subprocess.run(['pwsh','-NoProfile','-File',str(project/'scripts/smoke_verified_member_packages.ps1'),'-Msi',str(msi),'-Portable',str(portable),'-Records',str(manifest),'-Output',str(smoke)],check=True,env=env,timeout=480)
    require(member_asset_records(export)==assets and read_json(smoke)['status']=='actual-member-launch-restart-uninstall-passed' and read_json(smoke).get('binary_terms')=='MSI refused without assent; portable actual decline, affirmative acceptance and persisted restart','member smoke, exact binary terms acceptance or local assets changed')
    final.require_same_bytes(rec['candidate_executables'],desktop,server)
    final.write_json(evidence/'member-release-receipt.json',{'status':'exact-local-member-packages-only','source':exact,'review_record_sha256':sha(support/rendezvous.RECORD),'inventory_sha256':sha(candidate),'assets':assets,'executables':rec['candidate_executables'],'msi_inspection':record(proof),'smoke':record(smoke)})
    # Hash/size identities only. This does not authorize transporting the
    # actual bytes; separate user confirmation must bind these exact assets.
    print('MEMBER_LOCAL_REVIEWED_PACKAGE_IDENTITIES '+json.dumps({
        'source_commit':exact['commit'],'source_tree':exact['tree'],
        'run_id':os.environ['GITHUB_RUN_ID'],'assets':assets,
        'receipt_sha256':sha(evidence/'member-release-receipt.json'),
        'status':'exact-local-member-packages-only-not-distributed'},sort_keys=True),flush=True)
    print('MEMBER_WINDOWS_MSI_AND_PORTABLE_EXACT_LOCAL_PASS (no upload, release, or physical claim)',flush=True)
    encrypted=transfer.prepare_restricted_transfer(root=root,record=rec,support=support,assets=assets,
                receipt=evidence/'member-release-receipt.json',summary=summary,env=env)
    if encrypted is not None:
        require(member_asset_records(export)==assets,'member assets changed after restricted preparation')
        final.require_same_bytes(rec['candidate_executables'],desktop,server)
        require(bool(os.environ.get('GITHUB_OUTPUT')),'requisite explicit GitHub output unavailable')
        with Path(os.environ['GITHUB_OUTPUT']).open('a',encoding='utf-8',newline='\n') as output:
            output.write('encrypted_assets_ready=true\n')

if __name__=='__main__':
    try:main()
    except Exception as exc:
        print('MEMBER_WINDOWS_LOCAL_BLOCKED: '+type(exc).__name__,file=sys.stderr);sys.exit(1)
