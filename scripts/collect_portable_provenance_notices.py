#!/usr/bin/env python3
"""Independent optional publisher-verifier notice gate; never widen default text/native scope."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import tomllib

import collect_notices as base

BASE_SHA='3cc6d3b9f5d82df91214c37483b850a5c96a2b52b38cdd02399c873772adbf53'
SNAP=('snap','1.1.1')
CHECKSUM='1b6b67fb9a61334225b5b790716f609cd58395f895b3fe8b328786812a40bc3b'
NOTICE_SHA='7ca1297d23644e30bd489193a82a33f324e5fe33f25df4195649b91b883df967'
SNAP_ENTRY={'name':'snap','version':'1.1.1','checksum':CHECKSUM,'license':'BSD-3-Clause',
            'repository':'https://github.com/BurntSushi/rust-snappy',
            'crate_download_url':'https://static.crates.io/crates/snap/snap-1.1.1.crate',
            'crate_revision':'742c9cdad8b70c7e982035bc2c6471f90f86fc0d','path_in_vcs':'',
            'files':[{'crate_path':'COPYING','local_path':'notice-sources/registry-portable-provenance/snap-1.1.1/COPYING','sha256':NOTICE_SHA}]}

def graph(project):
    raw=subprocess.check_output(['cargo','tree','--locked','--offline','--target',base.TEXT_TARGET,
        *[arg for p in base.TEXT_PACKAGES for arg in ('-p',p)],'--features','relayhush-desktop/portable-provenance',
        '--no-default-features','-e','normal,build','--prefix','none','--format','{p}'],cwd=project,text=True)
    parsed=set()
    for line in raw.splitlines():
        if line.strip() in ('','[build-dependencies]'):continue
        match=re.match(r'^([^ ]+) v([^ ]+)',line.strip())
        if not match:raise ValueError('unexpected Cargo graph output')
        parsed.add(match.groups())
    if not parsed:raise ValueError('empty provenance dependency graph')
    return parsed

def check_delta(portable,enabled):
    if {name for name,_ in enabled if name.startswith('relayhush-')}!=base.TEXT_WORKSPACE:
        raise ValueError('unexpected workspace scope')
    if SNAP in portable or enabled != portable|{SNAP}:
        raise ValueError(f'unreviewed publisher feature graph delta: added={sorted(enabled-portable)}, removed={sorted(portable-enabled)}')
    base.validate_scope('text',base.TEXT_TARGET,enabled)

def derived_audit(script_dir):
    raw=(script_dir/'notice-scope-lock.json').read_bytes()
    if hashlib.sha256(raw).hexdigest()!=BASE_SHA:raise ValueError('base portable audit changed; re-audit optional feature')
    audit=json.loads(raw)
    audit['scope']='Windows text-only with opt-in portable-provenance; exact reviewed original graph plus snap 1.1.1'
    if any((p['name'],p['version'])==SNAP for p in audit['packages']):raise ValueError('unexpected snap in base audit')
    audit['packages']=sorted(audit['packages']+[{k:SNAP_ENTRY[k] for k in ('name','version','checksum','license')}],key=lambda p:(p['name'],p['version']))
    return audit

def collect(project,destination,audit_output):
    script_dir=Path(__file__).resolve().parent
    audit=derived_audit(script_dir)
    portable=base.text_graph(project,base.TEXT_TARGET)
    enabled=graph(project);check_delta(portable,enabled)
    metadata=base.cargo_json(['metadata','--locked','--offline','--no-default-features',
        '--features','relayhush-desktop/portable-provenance','--format-version','1','--filter-platform',base.TEXT_TARGET],project)
    snap=[p for p in metadata['packages'] if (p['name'],p['version'])==SNAP]
    checks=[p for p in tomllib.loads((project/'Cargo.lock').read_text())['package'] if (p['name'],p['version'])==SNAP]
    if len(snap)!=1 or len(checks)!=1 or checks[0].get('checksum')!=CHECKSUM or checks[0].get('dependencies'):
        raise ValueError('unexpected snap identity/dependencies')
    proof=base.verify_registry_snapshot(snap[0],CHECKSUM,SNAP_ENTRY,script_dir)
    destination=Path(destination).resolve();stage=destination.with_name(destination.name+'.publisher-review')
    if destination.exists() or stage.exists() or Path(audit_output).exists():raise ValueError('nonfresh optional notice output')
    try:
        # Exact preexisting default collector; it remains independently fail-closed.
        base.collect(project,stage,'text',base.TEXT_TARGET)
        path=stage/'crate-notice-index.json';index=json.loads(path.read_text())
        if {(p['name'],p['version']) for p in index['packages']}!={key for key in portable if key[0] not in base.TEXT_WORKSPACE}:
            raise ValueError('portable collector inventory mismatch')
        row=base.collect_crate_notices(snap[0],stage/'rust/snap-1.1.1',[],script_dir)
        if row['notice_files']!=[{'path':'COPYING','sha256':NOTICE_SHA}]:raise ValueError('unexpected snap notice set')
        row.update({'crate_checksum':CHECKSUM,'registry_snapshot':proof});index['packages']=sorted(index['packages']+[row],key=lambda p:(p['name'],p['version']))
        index['scope']='reviewed Windows text-only desktop/server/updater plus explicit portable-provenance; no native SDK or redistributed GH CLI'
        rows=[{'name':r['name'],'version':r['version'],'checksum':r['crate_checksum'],'license':r['license_expression']} for r in index['packages']]
        base.verify_audit_graph(rows,audit,host=index['host'])
        path.write_text(json.dumps(index,indent=2)+'\n',encoding='utf-8')
        with Path(audit_output).open('x',encoding='utf-8') as out:json.dump(audit,out,indent=2);out.write('\n')
        stage.rename(destination)
    except BaseException:
        if stage.exists():shutil.rmtree(stage)
        raise
    print(f'OPTIONAL_PORTABLE_NOTICE_GRAPH_VERIFIED {len(index["packages"])} external packages; exact base plus snap; no publication')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('destination',type=Path);p.add_argument('--audit-output',required=True,type=Path);p.add_argument('--project',type=Path,default=Path.cwd());a=p.parse_args()
    try:collect(a.project.resolve(),a.destination,a.audit_output)
    except (ValueError,OSError,subprocess.CalledProcessError,KeyError) as exc:raise SystemExit('OPTIONAL_PORTABLE_NOTICE_PACK_BLOCKED: '+str(exc))
