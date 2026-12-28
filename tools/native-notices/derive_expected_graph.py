#!/usr/bin/env python3
"""Derive independently calculated current expected Windows graph from byte-pinned prior model.
No host override is approved for release; actual Windows inventory must match exact fields.
"""
import argparse
import hashlib
import json
from pathlib import Path

HERE=Path(__file__).resolve().parent

def derive(project=None):
    ref=json.loads((HERE/'expected-native-graph-reference.json').read_bytes())
    raw=(HERE/'evidence'/ref['baseline_file']).read_bytes()
    if hashlib.sha256(raw).hexdigest()!=ref['baseline_sha256']:raise ValueError('independent baseline graph bytes changed')
    expected=json.loads(raw);expected['workspace']=ref['workspace'];expected['cargo_lock_sha256']=ref['cargo_lock_sha256']
    pending=dict(ref['feature_changes'])
    for row in expected['packages']:
        key=row['name']+'@'+row['version']
        if key in pending:
            change=pending.pop(key)
            if row['checksum']!=change['checksum'] or row['features']!=change['old']:raise ValueError('independent feature delta baseline differs')
            row['features']=change['new']
    if pending:raise ValueError('independent feature delta missing')
    if len(expected['packages'])!=ref['registry_count'] or hashlib.sha256(json.dumps(expected,sort_keys=True,separators=(',',':')).encode()).hexdigest()!=ref['canonical_expected_graph_sha256']:raise ValueError('independent derived graph differs')
    if project and hashlib.sha256((project/'Cargo.lock').read_bytes()).hexdigest()!=ref['cargo_lock_sha256']:raise ValueError('actual project Cargo.lock changed, re-audit exact feature graph')
    return expected

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--project',type=Path);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    expected=derive(a.project)
    with a.output.open('x',encoding='utf-8') as f:json.dump(expected,f,sort_keys=True,indent=2);f.write('\n')
