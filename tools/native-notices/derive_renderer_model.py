#!/usr/bin/env python3
"""Deterministically reconstruct separately calculated renderer graph.
The checked-in prospective model CANNOT serve as the final release expected graph.
"""
import argparse
import hashlib
import json
from pathlib import Path

HERE=Path(__file__).resolve().parent

def canonical(value):return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':')).encode()).hexdigest()

def derive(reference,project=None,*,require_final=False):
    ref=json.loads(reference.read_bytes())
    if require_final and ref.get('status')!='INDEPENDENTLY-MODELED-FINAL-SCOPE-NOT-ACTUAL-WINDOWS':raise ValueError('no independently calculated final stable-client graph reference')
    raw=(HERE/'evidence'/ref['baseline_file']).read_bytes()
    if hashlib.sha256(raw).hexdigest()!=ref['baseline_sha256']:raise ValueError('independent historical graph bytes changed')
    base=json.loads(raw);rows={(p['name'],p['version']):p for p in base['packages']}
    for r in ref['package_removals']:
        key=(r['name'],r['version'])
        if key not in rows or canonical(rows[key])!=r['baseline_row_sha256']:raise ValueError('model package removal baseline mismatch')
        del rows[key]
    for r in ref['package_replacements']:
        row=r['row'];key=(row['name'],row['version'])
        if key not in rows or canonical(rows[key])!=r['baseline_row_sha256']:raise ValueError('model package replacement baseline mismatch')
        rows[key]=row
    for row in ref['package_additions']:
        key=(row['name'],row['version'])
        if key in rows:raise ValueError('model package addition duplicate')
        rows[key]=row
    expected={**ref['model_fields'],'packages':[rows[k] for k in sorted(rows)]}
    if len(rows)!=ref['registry_count'] or canonical(expected)!=ref['canonical_sha256']:raise ValueError('independent renderer model derivation changed')
    if project and hashlib.sha256((project/'Cargo.lock').read_bytes()).hexdigest()!=expected['cargo_lock_sha256']:raise ValueError('actual application Cargo.lock differs; re-audit exact final feature scope')
    return expected

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--project',type=Path);p.add_argument('--output',type=Path,required=True);scope=p.add_mutually_exclusive_group();scope.add_argument('--final',action='store_true');scope.add_argument('--staged-prospective',action='store_true');a=p.parse_args();ref=HERE/('expected-stable-candidate-reference.json' if a.final else 'staged-prospective-graph-delta.json' if a.staged_prospective else 'renderer-prospective-graph-delta.json')
    if a.final:
        # The former two-crate egui record remains immutable historical evidence.
        from gpui_candidate_sources import expected_graph
        expected=expected_graph(a.project)
    else:expected=derive(ref,a.project)
    with a.output.open('x',encoding='utf-8') as f:json.dump(expected,f,sort_keys=True,indent=2);f.write('\n')
