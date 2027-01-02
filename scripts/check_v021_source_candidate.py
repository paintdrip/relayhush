#!/usr/bin/env python3
"""Read-only explicit v0.2.1 source candidate rehearsal, never a native release approval."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import sys
import tempfile
import tomllib

BASE_LOCAL='e9957196cde73d46ea423809f87742d39ed626f9'
BASE_REMOTE='9d18834926306ba70aa3b061d1b69ff4c4198ada'
BASE_TREE='12dd72e4121b1e70b4798da89c54a5170ac24667'
BASE_LOCK='757c3fc36d60c783c39eca19e9cd1cbd88e3888d987289ffeafbd1015ddd20db'
OLD='0.2.0'
NEW='0.2.1'
TARGET='x86_64-pc-windows-msvc'
PRODUCTS=frozenset({'relayhush-appaudio','relayhush-core','relayhush-desktop','relayhush-media','relayhush-platform','relayhush-server','relayhush-updater'})
DELTA=frozenset({'Cargo.toml','Cargo.lock','tools/voice-setup/Wizard.cs','scripts/check_v021_source_candidate.py','scripts/test_v021_source_candidate.py','.github/workflows/v021-source-candidate-rehearsal.yml','docs/V021-SOURCE-CANDIDATE.md','README.md','AGENTS.md'})
BLOCKERS=('NEW_INDEPENDENT_EXACT_CANDIDATE_SOURCE_RIGHTS_GRAPH', 'NEW_REVIEWED_NATIVE_SDK_PE_LINK_OBJECT_AND_NOTICE_EVIDENCE', 'NEW_OWNER_AUTHORIZED_DISTINCT_FROZEN_REFERENCE_REVIEW_SCOPE', 'EXACT_WINDOWED_NATIVE_MEDIA_PRIVACY_AND_INSTALLER_MIGRATION_ROLLBACK', 'PHYSICAL_WINDOWS_WAN_HEADSET_SCREEN_GAME_AND_LOAD_ACCEPTANCE', 'NEW_SAME_BYTES_PACKAGE_PROVENANCE_AND_PUBLICATION_VERIFICATION')
ASSET_NAMES=('relayhush-0.2.1-windows-x64-client.msi','relayhush-0.2.1-windows-x64-client.zip')


def require(condition,reason):
    if not condition:raise ValueError(reason)


def digest(raw):return hashlib.sha256(raw).hexdigest()


def project_lock(raw):
    parts=raw.split(b'[[package]]\n')
    for name in sorted(PRODUCTS):
        name_anchor=f'name = "{name}"\n'.encode()
        found=[i for i,chunk in enumerate(parts) if chunk.startswith(name_anchor)]
        require(len(found)==1,'first-party lock package anchor differs: '+name)
        n=found[0];new=name_anchor+f'version = "{NEW}"\n'.encode();old=name_anchor+f'version = "{OLD}"\n'.encode()
        require(parts[n].startswith(new),'first-party lock version differs: '+name)
        require(b'\nsource = ' not in parts[n],'first-party lock source unexpectedly external: '+name)
        parts[n]=old+parts[n][len(new):]
    return b'[[package]]\n'.join(parts)


def exact_replacement(original,current,before,after):
    require(original.count(before)==1 and current==original.replace(before,after,1),'unexpected candidate version-only file delta')


def git(root,*args):return subprocess.check_output(['git','-C',str(root),*args])


def clean_head(root):
    require(not git(root,'status','--porcelain','--untracked-files=all').strip(),'candidate or baseline worktree is dirty')
    head=git(root,'rev-parse','HEAD').decode().strip()
    require(re.fullmatch('[a-f0-9]{40}',head),'missing exact source commit')
    return head


def require_base_identity(commit,tree):
    require(commit in (BASE_LOCAL,BASE_REMOTE) and tree==BASE_TREE,'baseline commit/tree is not either exact reviewed source root')


def require_hosted_head(head,event_name,event,github_sha):
    require(re.fullmatch('[a-f0-9]{40}',head),'invalid hosted head commit')
    if event_name=='pull_request':
        pull=event.get('pull_request',{}); source=pull.get('head',{})
        require(source.get('repo',{}).get('full_name')=='paintdrip/relayhush' and source.get('sha')==head,'hosted checkout is not the exact same-repository PR head (merge SHA refused)')
    elif event_name=='workflow_dispatch':
        require(github_sha==head,'hosted dispatch checkout differs from the selected commit')
    else:
        raise ValueError('unsupported hosted source rehearsal event')


def choose_baseline(root,head,hosted):
    valid=[]
    for commit in (BASE_LOCAL,BASE_REMOTE):
        result=subprocess.run(['git','-C',str(root),'rev-parse','--verify',commit+'^{commit}'],capture_output=True,check=False,text=True)
        if result.returncode!=0:continue
        require(result.stdout.strip()==commit,'baseline commit ID changed')
        require_base_identity(commit,git(root,'rev-parse',commit+'^{tree}').decode().strip())
        if subprocess.run(['git','-C',str(root),'merge-base','--is-ancestor',commit,head],check=False,capture_output=True).returncode==0:valid.append(commit)
    require(len(valid)==1,'candidate must descend from exactly one accepted byte-identical baseline')
    require(not hosted or valid==[BASE_REMOTE],'hosted rehearsal requires the exact GitHub baseline commit')
    return valid[0]


def check_source(root,*,hosted=False,expected_head=None):
    head=clean_head(root)
    if expected_head is not None:require(head==expected_head,'checkout differs from expected candidate head SHA')
    if hosted:
        require(expected_head is not None,'expected hosted head SHA is required')
        with Path(os.environ['GITHUB_EVENT_PATH']).open(encoding='utf-8') as f:event=json.load(f)
        require_hosted_head(head,os.environ.get('GITHUB_EVENT_NAME'),event,os.environ.get('GITHUB_SHA'))
    base=choose_baseline(root,head,hosted)
    changed=set(git(root,'diff','--name-only',base,head).decode().splitlines())
    require(changed==DELTA,'candidate has an unexpected/missing source delta or changes a protected historical file: '+','.join(sorted(changed^DELTA)))
    blob=lambda rev,path:git(root,'show',rev+':'+path)
    old_lock=blob(base,'Cargo.lock');new_lock=blob(head,'Cargo.lock')
    require(digest(old_lock)==BASE_LOCK and project_lock(new_lock)==old_lock,'new Cargo.lock is not an exact product-version-only projection')
    exact_replacement(blob(base,'Cargo.toml'),blob(head,'Cargo.toml'),b'[workspace.package]\nversion = "0.2.0"',b'[workspace.package]\nversion = "0.2.1"')
    before='Relayhush 0.2.0 собирается на этом компьютере'.encode();after='Relayhush 0.2.1 собирается на этом компьютере'.encode()
    exact_replacement(blob(base,'tools/voice-setup/Wizard.cs'),blob(head,'tools/voice-setup/Wizard.cs'),before,after)
    require(tomllib.loads(blob(head,'Cargo.toml').decode())['workspace']['package']['version']==NEW,'manifest product version differs')
    require(b'const CURRENT_VERSION: &str = env!("CARGO_PKG_VERSION")' in blob(head,'crates/desktop/src/update_ui.rs'),'desktop updater version source is not the package version')
    require(b'env!("CARGO_PKG_VERSION")' in blob(head,'crates/desktop/src/main.rs'),'desktop self-check version source is missing')
    updater=blob(head,'crates/updater/src/lib.rs')
    require(b'format!("relayhush-{version}-windows-x64-client.msi")' in updater and b'format!("relayhush-{version}-windows-x64-{}.zip", self.suffix())' in updater and b'Self::StablePortable | Self::StableInstaller => "client"' in updater,'stable asset naming contract differs')
    # The protected historical version/ref/filename scope remains read-only.
    legacy={
      'scripts/build_noffmpeg_windows.py':b"FINAL_REF='refs/heads/media-native-rights-final-20261231-r4'",
      'scripts/final_native_candidate.py':b"FINAL_VERSION='0.2.0'",
      'scripts/final_native_review_rendezvous.py':b"REVIEW_REF='refs/heads/media-native-rights-review-20261231-r4'",
      'scripts/build_verified_member_packages.py':b"PUBLIC_FILES={'relayhush-0.2.0-windows-x64-client.msi','relayhush-0.2.0-windows-x64-client.zip'}",
    }
    for path,marker in legacy.items():
        require(blob(head,path)==blob(base,path) and marker in blob(head,path),'historical protected scope was changed')
    return {'schema':'relayhush-v021-source-preflight-v1','source_commit':head,'baseline_commit':base,'baseline_tree':BASE_TREE,'baseline_lock_sha256':BASE_LOCK,'candidate_lock_sha256':digest(new_lock),'projected_lock_sha256':digest(project_lock(new_lock)),'product_version':NEW,'publisher_asset_names_expected_only':list(ASSET_NAMES),'historical_gate_unchanged':True,'native_release_ready':False,'native_release_blockers':list(BLOCKERS),'source_graph':{'status':'NOT_RUN'}}


def metadata(root,expected,offline):
    command=['cargo','metadata','--locked','--no-deps','--format-version','1']+(['--offline'] if offline else [])
    doc=json.loads(subprocess.check_output(command,cwd=root))
    packages={p['name']:p['version'] for p in doc['packages'] if p.get('source') is None}
    require(packages=={**dict.fromkeys(PRODUCTS,expected),'from_variants':'1.0.2'},'observed workspace versions/identities differ')
    return packages


def normalize_graph(text,version):
    result=set()
    for line in text.splitlines():
        require(not any(ord(c)<32 for c in line),'nonplain Cargo graph')
        fields=line.removesuffix(' (*)').split('|')
        require(len(fields)==3,'unexpected Cargo graph format')
        namever,license,features=fields
        match=re.fullmatch(r'([A-Za-z0-9_-]+) v([A-Za-z0-9.+-]+)(?: \(([^\r\n]*)\))?',namever)
        require(match is not None,'unexpected package identity')
        name,ver,local=match.groups()
        if name in PRODUCTS:
            require(ver==version and local is not None,'product graph not local expected version')
            ver=OLD
        result.add((name,ver,license,features,local is not None))
    require(result,'empty source feature graph')
    return sorted(result)


def graph(root,member,features,version,offline):
    cmd=['cargo','tree','--locked','--color','never','-p',member,'--target',TARGET,'--edges','normal,build','--prefix','none','--format','{p}|{l}|{f}']+features+(['--offline'] if offline else [])
    return normalize_graph(subprocess.check_output(cmd,cwd=root,text=True,encoding='utf-8'),version)


def compare_source_graphs(root,baseline,mode,offline,base):
    actual=clean_head(baseline)
    require(actual==base,'wrong exact baseline checkout')
    require_base_identity(actual,git(baseline,'rev-parse','HEAD^{tree}').decode().strip())
    cargo=subprocess.check_output(['cargo','-Vv'],text=True,encoding='utf-8')
    require(re.search(r'^cargo 1\.101\.0\b',cargo),'pinned Cargo 1.101.0 required')
    if mode=='windows-host':
        require(sys.platform=='win32' and platform.machine().lower() in ('amd64','x86_64') and f'host: {TARGET}' in cargo.splitlines(),'actual Windows x64 MSVC host required')
    old_meta=metadata(baseline,OLD,offline);new_meta=metadata(root,NEW,offline)
    checks={}
    for member,args in [('relayhush-desktop',['--features','stable-client']),('relayhush-server',['--no-default-features','--features','sfu-gateway'])]:
        old=graph(baseline,member,args,OLD,offline);new=graph(root,member,args,NEW,offline)
        additions=sorted(set(new)-set(old));removals=sorted(set(old)-set(new))
        checks[member]={'matched':old==new,'previous_rows':len(old),'candidate_projected_rows':len(new),'previous_digest':digest(json.dumps(old,separators=(',',':'),ensure_ascii=True).encode()),'candidate_projected_digest':digest(json.dumps(new,separators=(',',':'),ensure_ascii=True).encode()),'additions':additions,'removals':removals}
    result={'status':'MATCHED_ACTUAL_WINDOWS_SOURCE_ONLY' if mode=='windows-host' else 'MATCHED_CROSS_TARGET_SOURCE_ONLY','workspace_previous':old_meta,'workspace_candidate':new_meta,'graphs':checks}
    if not all(row['matched'] for row in checks.values()):result['status']='DIFFERENT_SOURCE_MODEL_REVIEW_REQUIRED';return result
    if mode=='windows-host':
        # The unchanged ordinary baseline gate must independently validate the
        # old locked Windows package/feature record. It is not a new rights lane.
        with tempfile.TemporaryDirectory() as tmp:
            report=Path(tmp)/'baseline-source-only.json'
            subprocess.run([sys.executable,'-B',str(baseline/'tools/native-notices/gpui_host_evidence.py'),'--root',str(baseline),'--output',str(report)],check=True,cwd=baseline)
            result['unchanged_baseline_actual_windows_source_record_sha256']=digest(report.read_bytes())
    return result


def main():
    a=argparse.ArgumentParser(description=__doc__);a.add_argument('--root',type=Path,required=True);a.add_argument('--mode',choices=('manifest','cross','windows-host'),default='manifest');a.add_argument('--baseline-dir',type=Path);a.add_argument('--offline',action='store_true');a.add_argument('--expected-head');a.add_argument('--output',type=Path);opt=a.parse_args()
    result=check_source(opt.root.resolve(),hosted=os.environ.get('GITHUB_ACTIONS')=='true',expected_head=opt.expected_head)
    if opt.mode!='manifest':
        require(opt.baseline_dir is not None,'exact baseline checkout path required');result['source_graph']=compare_source_graphs(opt.root.resolve(),opt.baseline_dir.resolve(),opt.mode,opt.offline,result['baseline_commit'])
    text=json.dumps(result,indent=2,sort_keys=True,ensure_ascii=True)+'\n'
    if opt.output:
        with opt.output.open('x',encoding='utf-8') as f:f.write(text)
    else:print(text,end='')
    if result['source_graph']['status']=='DIFFERENT_SOURCE_MODEL_REVIEW_REQUIRED':raise SystemExit(2)


if __name__=='__main__':main()
