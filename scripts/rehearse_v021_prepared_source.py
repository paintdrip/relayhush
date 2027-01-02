#!/usr/bin/env python3
"""Isolated v0.2.1 prepared-source observation only; never seals, approves, builds or distributes."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
SOURCE='85ce38a8c613b4e4df7a5fd1c03fae99a90919b1'
TREE='4137e0c181a0cbb6a9020b163b29b1eb22755fd0'
SOURCE_LOCK='382b321c8c2a58e34e2ad30ba921d98b918049b530563de88516c02e89d239f0'
STAGE_LOCK='99a07cb88dbc3c73d3ec9cdacc87dd3e3e0b117c97dec7dbb627e5bf76ba9495'
STAGE_MANIFEST='6f25aa2e967dd3d7d57bfce135d67b37fab261a192b3a8fefeb6eca465e67163'
RENDERER_TREE='bd0308801dc31273ed0df636257a0f7e8d79b57b847896623b27c9e4362d7b1c'
RENDERER_PROOF='b18099f8f6141c547a7f6023ce8c792db998e63e39c62a3f1bb42afcf5e20346'
MEDIA_PROOF='964b321b9054f5d551f1e7b54fe5a129fb89d1fe592bc484d1278da5cc9cdd32'
MODELED_FILE='647136c83bb002350c447e2454a53ee72c390cd2c49b84e9b63d91c525ce4a19'
MODELED_CANONICAL='1fd15ff7f354bab71e086e92cb08d0289c39c737535123d335b244bf926b863c'
MODEL=ROOT/'tools/native-notices/evidence/v021-prepared-source-model-NONAUTHORIZING.json'
FEATURE='stable-client,voice-vp8-only'
TARGET='x86_64-pc-windows-msvc'
RAW_SCOPE='prepared GPUI source comparison only; not a final model, PE or release clearance'
MODEL_BLOCKERS=[{'reason':'explicit RUSTC override; query-only host modeling or custom compiler is not actual release evidence'},{'reason':'cross-host inventory; actual Windows host required'}]
FIELDS=('target','feature','rust_commit','cargo_lock_sha256','workspace','patched_packages','packages')
PINNED_ARCHIVES={'gpui-0.3.0.crate':'92c8921628e3982138048a3f759d156040a440ca299c99977a8472e4c311035c','libwebrtc-0.5.2.crate':'d5b5ed20500bf16a6b0574153de34bc487f5c50a54a0d8ac84d44c7e8a8f4cea','webrtc-sys-0.4.2.crate':'1b84005da1a0089470a5f3ff18b99ac1166f8feee5bd5d6e802059697befba09'}


def require(c,reason):
    if not c:raise ValueError(reason)


def sha(raw):return hashlib.sha256(raw).hexdigest()


def canonical(value):return sha(json.dumps(value,sort_keys=True,separators=(',',':')).encode())


def git(root,*args):return subprocess.check_output(['git','-C',str(root),*args],text=True,encoding='utf-8').strip()


def load_model(path):
    raw=path.read_bytes();require(sha(raw)==MODELED_FILE,'independent new model bytes changed')
    model=json.loads(raw);require(canonical(model)==MODELED_CANONICAL and model['scope']==RAW_SCOPE and model['host']=='x86_64-unknown-linux-gnu' and model['blockers']==MODEL_BLOCKERS,'modeled source scope or blockers changed')
    require(model['target']==TARGET and model['feature']==FEATURE and model['cargo_lock_sha256']==STAGE_LOCK and len(model['packages'])==433 and len(model['workspace'])==8 and len(model['patched_packages'])==3,'unknown new model graph')
    return model


def source_identity(source):
    require(source.resolve()==source and git(source,'rev-parse','HEAD')==SOURCE and git(source,'rev-parse','HEAD^{tree}')==TREE,'source must be detached exact product preview, not harness checkout')
    require(subprocess.run(['git','-C',str(source),'symbolic-ref','-q','HEAD'],check=False,capture_output=True).returncode==1,'product preview must be detached')
    require(not git(source,'status','--porcelain','--untracked-files=all'),'product input checkout is dirty')
    require(sha((source/'Cargo.lock').read_bytes())==SOURCE_LOCK,'wrong product source lock')


def compare_actual(actual,model):
    require(actual.get('scope')==RAW_SCOPE and actual.get('host')==TARGET and actual.get('blockers')==[],'actual Windows clean source observation missing')
    for key in FIELDS:require(actual.get(key)==model.get(key),'observed prepared source rows differ: '+key)
    return []


def exact_archive_cache():
    home=Path(os.environ.get('CARGO_HOME') or Path.home()/'.cargo')/'registry/cache'
    found=[]
    for candidate in home.iterdir():
        if candidate.is_dir() and not candidate.is_symlink() and all((candidate/name).is_file() and not (candidate/name).is_symlink() and sha((candidate/name).read_bytes())==expected for name,expected in PINNED_ARCHIVES.items()):found.append(candidate.resolve())
    require(len(found)==1,'unique exact public source archive cache required')
    return found[0]


def run(source,work,output):
    # The source tools are imported from the detached exact preview, never
    # the harness branch. There is deliberately no gpui_candidate_sources import.
    source_identity(source)
    require(source!=ROOT and not source.is_relative_to(ROOT) and not ROOT.is_relative_to(source),'distinct detached product and harness checkouts required')
    require(not work.exists() and work.resolve()==work and not work.is_relative_to(source) and not work.is_relative_to(ROOT) and not output.exists() and not output.is_relative_to(source) and not output.is_relative_to(ROOT),'fresh external source-only observation directories required')
    require(sys.platform=='win32' and platform.machine().lower() in ('amd64','x86_64') and not any(os.getenv(v) for v in ('RUSTC','RUSTC_WRAPPER','RUSTC_WORKSPACE_WRAPPER')),'actual Windows compiler without host override required')
    cargo=subprocess.check_output(['cargo','-Vv'],text=True,encoding='utf-8');require(re.search(r'^cargo 1\.101\.0\b',cargo) and f'host: {TARGET}' in cargo.splitlines(),'actual pinned Windows Cargo required')
    harness_commit=git(ROOT,'rev-parse','HEAD');harness_tree=git(ROOT,'rev-parse','HEAD^{tree}')
    require(not git(ROOT,'status','--porcelain','--untracked-files=all'),'runner code checkout is dirty')
    if os.getenv('GITHUB_ACTIONS')=='true':
        require(os.getenv('GITHUB_REPOSITORY')=='paintdrip/relayhush' and os.getenv('GITHUB_EVENT_NAME')=='push' and os.getenv('GITHUB_REF')=='refs/heads/review/v021-prepared-source-observation-20270102' and os.getenv('GITHUB_SHA')==harness_commit,'unexpected hosted diagnostic runner scope')
    model=load_model(MODEL)
    sys.path[0:0]=[str(source/'scripts'),str(source/'tools/native-notices')]
    from prepare_gpui_member_sources import prepare
    import gpui_member_stage_review as verify
    import gpui_prepared_inventory as paired
    import gpui_expected_inventory as evidence
    work.mkdir();stage=work/'prepared';inventory=work/'complete-pair'
    prepared=prepare(source,stage,SOURCE,exact_archive_cache())
    checked=verify.verify(source,stage)
    require(checked['release_clearance'] is False and checked['member_tree_sha256']==RENDERER_TREE and checked['original_source_files']==172 and checked['changed_source_files']==3 and checked['patched_media_crates']==2,'independent exact source readback differs')
    require(sha((prepared/'Cargo.lock').read_bytes())==STAGE_LOCK and sha((prepared/'Cargo.toml').read_bytes())==STAGE_MANIFEST and sha((stage/'gpui-clipboard-prov.json').read_bytes())==RENDERER_PROOF and sha((stage/'stage-prov.json').read_bytes())==MEDIA_PROOF,'stage source proof or expanded manifests differ')
    # Run only the unsealed independent diagnostic inventories. No selection,
    # seal, final model adoption, binary build or distribution endpoint.
    paired.run(source,stage,inventory)
    original=json.loads((inventory/'original.json').read_bytes());actual_bytes=(inventory/'prepared.json').read_bytes();actual=json.loads(actual_bytes)
    delta=evidence.difference_rows(actual,model)
    report={'schema':'relayhush-v021-prepared-source-observation-v1','harness_commit':harness_commit,'harness_tree':harness_tree,'source_commit':SOURCE,'source_tree':TREE,'canonical_source_lock_sha256':SOURCE_LOCK,'expanded_lock_sha256':STAGE_LOCK,'expanded_manifest_sha256':STAGE_MANIFEST,'model_sha256':MODELED_FILE,'model_canonical_sha256':MODELED_CANONICAL,'renderer_source_tree_sha256':RENDERER_TREE,'observed_prepared_inventory_sha256':sha(actual_bytes),'observed_prepared_inventory_canonical_sha256':canonical(actual),'actual_windows_host':actual.get('host')==TARGET,'observed_registry_rows':len(actual['packages']),'original_registry_rows':len(original['packages']),'workspace_rows':len(actual['workspace']),'modified_upstream_rows':len(actual['patched_packages']),'release_clearance':False,'native_release_ready':False,'scope':'New exact-version source comparison only. No SDK, PE, installer, legal approval, package or release evidence.'}
    try:
        compare_actual(actual,model)
    except ValueError:
        report['comparison']='DIFFERENT_SOURCE_MODEL_REVIEW_REQUIRED';report['bounded_differences']=delta[:120]
        code=2
    else:
        report['comparison']='MATCHED_ACTUAL_WINDOWS_PREPARED_SOURCE_ONLY';report['bounded_differences']=[];code=0
    with output.open('x',encoding='utf-8',newline='\n') as f:json.dump(report,f,indent=2,sort_keys=True,ensure_ascii=True);f.write('\n')
    print(report['comparison']+' no_native_release_clearance',flush=True)
    return code


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for n in ('source','work','output'):p.add_argument('--'+n,type=Path,required=True)
    a=p.parse_args()
    try:raise SystemExit(run(a.source.resolve(),a.work.resolve(),a.output.resolve()))
    except (ValueError,OSError,KeyError,subprocess.SubprocessError):raise SystemExit('V021_PREPARED_SOURCE_OBSERVATION_REFUSED_NO_RELEASE_CLEARANCE') from None
