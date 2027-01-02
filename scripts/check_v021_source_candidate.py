#!/usr/bin/env python3
"""Read-only explicit v0.2.1 source candidate rehearsal, never a native release approval."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tomllib

BASE_COMMIT='ff8af076233d7fcd470a70d1c697979b7dbe2102'
BASE_TREE='f1d1c0384635be9ed967792edcbd35ffd6a9f94a'
BASE_LOCK='757c3fc36d60c783c39eca19e9cd1cbd88e3888d987289ffeafbd1015ddd20db'
OLD='0.2.0'
NEW='0.2.1'
TARGET='x86_64-pc-windows-msvc'
PRODUCTS=frozenset({'relayhush-appaudio','relayhush-core','relayhush-desktop','relayhush-media','relayhush-platform','relayhush-server','relayhush-updater'})
DELTA=frozenset({'Cargo.toml','Cargo.lock','tools/voice-setup/Wizard.cs','scripts/check_v021_source_candidate.py','scripts/test_v021_source_candidate.py','docs/V021-SOURCE-CANDIDATE.md'})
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
    require(commit==BASE_COMMIT and tree==BASE_TREE,'baseline commit/tree is not either exact reviewed source root')


def require_direct_parent(parents,tree):
    require(len(parents)==1,'version-only rehearsal must be a single direct child commit')
    require_base_identity(parents[0],tree)


def choose_baseline(root,head):
    parents=git(root,'show','-s','--format=%P',head).decode().split()
    require(len(parents)==1,'candidate must have one exact baseline parent')
    tree=git(root,'rev-parse',parents[0]+'^{tree}').decode().strip()
    require_direct_parent(parents,tree)
    return parents[0]


def check_source(root,*,expected_head=None):
    head=clean_head(root)
    if expected_head is not None:require(head==expected_head,'checkout differs from expected candidate head SHA')
    base=choose_baseline(root,head)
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


def normalize_metadata(doc,root,expected):
    """Project only local product version/identity and known checkout paths."""
    root=root.resolve()
    require(doc['version']==1 and Path(doc['workspace_root']).resolve()==root,'unexpected Cargo metadata root/schema')
    packages=doc['packages']; ids={}; local_names={}
    registry_prefix='registry+https://github.com/rust-lang/crates.io-index'
    path_replacements={}
    for package in packages:
        name,version,source,id_,manifest=(package[k] for k in ('name','version','source','id','manifest_path'))
        require(id_ not in ids,'duplicate Cargo metadata ID')
        manifest=Path(manifest)
        if source is None:
            require(name in PRODUCTS or name=='from_variants','unexpected local package')
            require(name not in local_names,'duplicate local product')
            local_names[name]=version
            directory=root/'crates'/('relayhush-enum-compat' if name=='from_variants' else name.removeprefix('relayhush-'))
            need='1.0.2' if name=='from_variants' else expected
            require(version==need and manifest==directory/'Cargo.toml','unexpected local package version or manifest path')
            require(id_=='path+'+directory.as_uri()+'#'+name+'@'+version,'unexpected local package ID')
            ids[id_]='workspace#'+name+'@'+('1.0.2' if name=='from_variants' else OLD)
        else:
            require(source==registry_prefix and id_==source+'#'+name+'@'+version,'unexpected registry metadata identity')
            ids[id_]=id_
            require(manifest.name=='Cargo.toml' and manifest.parent.name==name+'-'+version,
                    'unexpected registry manifest path')
            path_replacements[str(manifest.parent)]='$registry/'+name+'-'+version
    require(local_names=={**dict.fromkeys(PRODUCTS,expected),'from_variants':'1.0.2'},'observed workspace versions/identities differ')
    path_replacements[str(root)]='$workspace'
    def normalize(value):
        if isinstance(value,str):
            if value in ids:return ids[value]
            for prefix,replacement in sorted(path_replacements.items(),key=lambda row:-len(row[0])):
                if value==prefix or value.startswith(prefix+os.sep):
                    return replacement+value[len(prefix):].replace(os.sep,'/')
            return value
        if isinstance(value,list):return [normalize(v) for v in value]
        if isinstance(value,dict):return {k:normalize(v) for k,v in value.items()}
        return value
    def sort_rows(rows,key):return sorted(rows,key=key)
    projected=[]
    for p in packages:
        row=normalize(p)
        if p['name'] in PRODUCTS and p['source'] is None:row['version']=OLD
        projected.append(row)
    resolve=doc['resolve']
    require(isinstance(resolve,dict) and set(resolve)=={'nodes','root'},'missing or malformed resolve graph')
    nodes=resolve['nodes']
    require(len(nodes)==len(ids) and {n['id'] for n in nodes}==set(ids),'metadata resolve graph does not cover exact packages')
    normalized_nodes=[]
    for node in nodes:
        require(all(p in ids for p in node['dependencies']) and all(p['pkg'] in ids for p in node['deps']),
                'unrecognized resolved dependency ID')
        row=normalize(node)
        row['dependencies']=sorted(row['dependencies'])
        row['deps']=sort_rows(row['deps'],lambda dep:json.dumps(dep,sort_keys=True))
        row['features']=sorted(row['features'])
        normalized_nodes.append(row)
    member_ids={id_ for id_ in ids if ids[id_].startswith('workspace#')}
    require(set(doc['workspace_members'])==member_ids and
            set(doc['workspace_default_members'])<=member_ids,'unexpected workspace member set')
    require(resolve['root'] is None or resolve['root'] in ids,'unrecognized resolved root')
    # Artifact output directories are not dependency/source characteristics.
    # Preserve all package fields, resolved edges/targets and workspace metadata.
    return {'version':doc['version'],'packages':sort_rows(projected,lambda row:row['id']),
            'resolve':{'root':normalize(resolve['root']),'nodes':sort_rows(normalized_nodes,lambda row:row['id'])},
            'workspace_members':sorted(normalize(doc['workspace_members'])),
            'workspace_default_members':sorted(normalize(doc['workspace_default_members'])),
            'metadata':normalize(doc['metadata'])}


def metadata(root,expected):
    command=['cargo','metadata','--locked','--offline','--format-version','1','--filter-platform',TARGET]
    return normalize_metadata(json.loads(subprocess.check_output(command,cwd=root)),root,expected)

def normalize_graph(text,version):
    result=set()
    for line in text.splitlines():
        if line=='':continue # Cargo separates explicitly selected roots with blank lines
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


def graph(root,members,features,version):
    cmd=['cargo','tree','--locked','--offline','--color','never',*[x for member in members for x in ('-p',member)],
         '--target',TARGET,'--edges','normal,build','--prefix','none','--format','{p}|{l}|{f}']+features
    return normalize_graph(subprocess.check_output(cmd,cwd=root,text=True,encoding='utf-8'),version)


def canonical_digest(value):
    return digest(json.dumps(value,separators=(',',':'),ensure_ascii=True,sort_keys=True).encode())


def compare_source_graphs(root,baseline,base):
    actual=clean_head(baseline)
    require(actual==base,'wrong exact baseline checkout')
    require_base_identity(actual,git(baseline,'rev-parse','HEAD^{tree}').decode().strip())
    cargo=subprocess.check_output(['cargo','-Vv'],text=True,encoding='utf-8')
    rustc=subprocess.check_output(['rustc','-Vv'],text=True,encoding='utf-8')
    require(re.search(r'^cargo 1\.101\.0\b',cargo) and re.search(r'^rustc 1\.101\.0\b',rustc),
            'pinned Rust and Cargo 1.101.0 required')
    old_meta=metadata(baseline,OLD);new_meta=metadata(root,NEW)
    meta={'matched':old_meta==new_meta,'previous_packages':len(old_meta['packages']),
          'candidate_packages':len(new_meta['packages']),
          'previous_digest':canonical_digest(old_meta),'candidate_projected_digest':canonical_digest(new_meta)}
    require(meta['matched'],'different full Cargo metadata package/resolve model: '+json.dumps(meta))
    checks={}
    legacy=['relayhush-desktop','relayhush-server','relayhush-updater']
    modes=[
      ('desktop-default',['relayhush-desktop'],[]),
      ('desktop-stable',['relayhush-desktop'],['--features','stable-client']),
      ('server-sfu',['relayhush-server'],['--no-default-features','--features','sfu-gateway']),
      ('legacy',legacy,['--no-default-features']),
      ('legacy-portable',legacy,['--no-default-features','--features','relayhush-desktop/portable-provenance']),
    ]
    for label,members,args in modes:
        old=graph(baseline,members,args,OLD);new=graph(root,members,args,NEW)
        additions=sorted(set(new)-set(old));removals=sorted(set(old)-set(new))
        checks[label]={'matched':old==new,'previous_rows':len(old),'candidate_projected_rows':len(new),
                       'previous_digest':canonical_digest(old),'candidate_projected_digest':canonical_digest(new),
                       'additions':additions,'removals':removals}
    matched=all(row['matched'] for row in checks.values())
    return {'status':'MATCHED_CROSS_TARGET_SOURCE_ONLY' if matched else 'DIFFERENT_SOURCE_MODEL_REVIEW_REQUIRED',
            'metadata':meta,'graphs':checks}


def main():
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument('--root',required=True,type=Path)
    a.add_argument('--baseline-dir',required=True,type=Path)
    a.add_argument('--expected-head')
    opt=a.parse_args()
    require(os.environ.get('GITHUB_ACTIONS')!='true','this is an isolated local preflight, not a workflow')
    result=check_source(opt.root.resolve(),expected_head=opt.expected_head)
    result['source_graph']=compare_source_graphs(opt.root.resolve(),opt.baseline_dir.resolve(),result['baseline_commit'])
    print(json.dumps(result,indent=2,sort_keys=True,ensure_ascii=True))
    if result['source_graph']['status']!='MATCHED_CROSS_TARGET_SOURCE_ONLY':raise SystemExit(2)


if __name__=='__main__':main()
