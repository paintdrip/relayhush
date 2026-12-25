#!/usr/bin/env python3
"""Separate managed text-preview notice gate; base portable audit is unchanged."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import tomllib
import collect_notices as base

SNAP_KEY=('snap','1.1.1')
CHECKSUM='1b6b67fb9a61334225b5b790716f609cd58395f895b3fe8b328786812a40bc3b'
NOTICE_SHA='7ca1297d23644e30bd489193a82a33f324e5fe33f25df4195649b91b883df967'
MANAGED_PACKAGES=('relayhush-desktop','relayhush-server','relayhush-manager','relayhush-updater')
MANAGED_WORKSPACE={*MANAGED_PACKAGES,'relayhush-platform','relayhush-managed-protocol'}


def managed_graph(project):
    out=subprocess.check_output(['cargo','tree','--locked','--offline','--target',base.TEXT_TARGET,*[arg for p in MANAGED_PACKAGES for arg in ('-p',p)],'--features','relayhush-desktop/managed','--no-default-features','-e','normal,build','--prefix','none','--format','{p}'],cwd=project,text=True)
    graph={m.groups() for line in out.splitlines() if (m:=re.match(r'^([^ ]+) v([^ ]+)',line.strip()))}
    if not graph:raise ValueError('empty managed dependency graph')
    return graph


def check_delta(portable,managed):
    actual_workspace={name for name,_ in managed if name.startswith('relayhush-')}
    if actual_workspace!=MANAGED_WORKSPACE:raise ValueError('unexpected managed workspace scope')
    portable_external={key for key in portable if not key[0].startswith('relayhush-')}
    managed_external={key for key in managed if key[0] not in MANAGED_WORKSPACE}
    if managed_external!=portable_external|{SNAP_KEY}:raise ValueError(f'unreviewed managed graph delta: added={sorted(managed_external-portable_external)}, removed={sorted(portable_external-managed_external)}')
    base.validate_scope('text',base.TEXT_TARGET,managed)


def collect(project,destination):
    portable=base.text_graph(project,base.TEXT_TARGET)
    managed=managed_graph(project);check_delta(portable,managed)
    metadata=base.cargo_json(['metadata','--locked','--offline','--no-default-features','--features','relayhush-desktop/managed','--format-version','1','--filter-platform',base.TEXT_TARGET],project)
    snap=[p for p in metadata['packages'] if (p['name'],p['version'])==SNAP_KEY]
    checks=[p for p in tomllib.loads((project/'Cargo.lock').read_text())['package'] if (p['name'],p['version'])==SNAP_KEY]
    if len(snap)!=1 or len(checks)!=1 or checks[0].get('checksum')!=CHECKSUM:raise ValueError('unexpected snap package lock')
    entry={'name':'snap','version':'1.1.1','checksum':CHECKSUM,'license':'BSD-3-Clause','repository':'https://github.com/BurntSushi/rust-snappy','crate_download_url':'https://static.crates.io/crates/snap/snap-1.1.1.crate','crate_revision':'742c9cdad8b70c7e982035bc2c6471f90f86fc0d','path_in_vcs':'','files':[{'crate_path':'COPYING','local_path':'notice-sources/registry-managed/snap-1.1.1/COPYING','sha256':NOTICE_SHA}]}
    script_dir=Path(__file__).resolve().parent
    proof=base.verify_registry_snapshot(snap[0],CHECKSUM,entry,script_dir)
    destination=Path(destination).resolve();stage=destination.with_name(destination.name+'.managed-review')
    if destination.exists() or stage.exists():raise ValueError('managed collector requires fresh destination/stage')
    try:
        base.collect(project,stage,'text',base.TEXT_TARGET)
        index_path=stage/'crate-notice-index.json';index=json.loads(index_path.read_text())
        if {(p['name'],p['version']) for p in index['packages']}!={key for key in portable if key[0] not in base.TEXT_WORKSPACE}:raise ValueError('portable collector inventory mismatch')
        row=base.collect_crate_notices(snap[0],stage/'rust/snap-1.1.1',[],script_dir)
        if row['notice_files']!=[{'path':'COPYING','sha256':NOTICE_SHA}]:raise ValueError('unexpected snap notice set')
        row.update({'crate_checksum':CHECKSUM,'registry_snapshot':proof});index['packages']=sorted(index['packages']+[row],key=lambda p:(p['name'],p['version']))
        index['scope']='Managed Windows x64 desktop/server/manager text preview only; exact reviewed portable graph plus snap 1.1.1; no native WebRTC or redistributed GH CLI. Separate PE and release provenance gates required.'
        index_path.write_text(json.dumps(index,indent=2)+'\n',encoding='utf-8');stage.rename(destination)
    except BaseException:
        if stage.exists():shutil.rmtree(stage)
        raise
    print(f'MANAGED_NOTICE_GRAPH_VERIFIED {len(index["packages"])} external packages')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('destination',type=Path);p.add_argument('--project',type=Path,default=Path.cwd());a=p.parse_args()
    try:collect(a.project.resolve(),a.destination)
    except (ValueError,OSError,subprocess.CalledProcessError,KeyError) as exc:raise SystemExit('MANAGED_NOTICE_PACK_BLOCKED: '+str(exc))
