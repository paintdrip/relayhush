"""Reproduce an explicitly query-only Linux expectation and compare it with a genuinely separate Windows inventory.

This is not used to issue releases or to certify an executable. Its two blockers remain part of the stored data.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import gpui_prepared_inventory as prepared
from derive_renderer_model import canonical,derive
from staged_bridge import require,read_json

HERE=Path(__file__).resolve().parent
REF=HERE/'gpui-prepared-source-model.json'
BASELINE='windows-host-modeled-candidate.json'
BASELINE_SHA='a09c04a7754eabdcdaaf6f19c62ed8ebe5407b5f5ee31e1d6542334c7f2f8180'
LINUX='x86_64-unknown-linux-gnu'
TARGET=prepared.TARGET
SCOPE='Independent read-only Cargo query on Linux projecting Windows build-host selection. Not actual Windows, a final model approval, PE or release clearance.'
STATUS='MODELED-GPUI-PREPARED-SOURCES-NOT-ACTUAL-WINDOWS-OR-FINAL-CLEARANCE'
RAW_SCOPE='prepared GPUI source comparison only; not a final model, PE or release clearance'
MODEL_BLOCKERS=[{'reason':'explicit RUSTC override; query-only host modeling or custom compiler is not actual release evidence'},prepared.HOST]
FIELDS=('target','feature','rust_commit','cargo_lock_sha256','workspace','patched_packages','packages')


def compare_observed(actual,model):
    require(actual.get('scope')==RAW_SCOPE and actual.get('host')==TARGET and actual.get('blockers')==[],
            'a real unblocked Windows source inventory is required')
    require(model.get('scope')==SCOPE and model.get('host')==LINUX and model.get('blockers')==MODEL_BLOCKERS,
            'the separate query-only model lost its non-Windows evidence disclaimers')
    for field in FIELDS:require(actual[field]==model[field],'independent Windows source expectation differs: '+field)


def delta(raw,source):
    require(sys.platform.startswith('linux') and not os.getenv('GITHUB_ACTIONS') and
            raw['scope']==RAW_SCOPE and raw['host']==LINUX and raw['blockers']==MODEL_BLOCKERS and
            raw['target']==TARGET and raw['feature']==prepared.FEATURE,'only an original independent Linux query result can generate this model')
    baseline=(HERE/'evidence'/BASELINE).read_bytes();require(hashlib.sha256(baseline).hexdigest()==BASELINE_SHA,'historical model input changed')
    old=prepared.indexed(read_json(baseline)['packages']);new=prepared.indexed(raw['packages'])
    require(set(prepared.indexed(raw['patched_packages']))=={('libwebrtc','0.5.2'),('webrtc-sys','0.4.2'),('gpui','0.3.0')} and
            ('seahash','4.1.0') not in new and ('gpui','0.3.0') not in new,'unreviewed model input set')
    full={**raw,'scope':SCOPE};fields={k:v for k,v in full.items() if k!='packages'}
    tree=subprocess.check_output(['git','-C',str(source),'rev-parse','HEAD^{tree}'],text=True).strip()
    require(not subprocess.check_output(['git','-C',str(source),'status','--porcelain','--untracked-files=normal']).strip(),'expected frozen model source')
    return {'status':STATUS,'scope':SCOPE,'source_tree':tree,'canonical_source_lock_sha256':hashlib.sha256((source/'Cargo.lock').read_bytes()).hexdigest(),
            'baseline_file':BASELINE,'baseline_sha256':BASELINE_SHA,'registry_count':len(new),'canonical_sha256':canonical(full),
            'model_fields':fields,'package_additions':[new[k] for k in sorted(new.keys()-old.keys())],
            'package_removals':[{'name':k[0],'version':k[1],'baseline_row_sha256':canonical(old[k])} for k in sorted(old.keys()-new.keys())],
            'package_replacements':[{'row':new[k],'baseline_row_sha256':canonical(old[k])} for k in sorted(old.keys()&new.keys()) if old[k]!=new[k]]}


def check(source,stage,actual_path):
    require(sys.platform=='win32' and platform.machine().lower() in ('amd64','x86_64') and not os.getenv('RUSTC') and not os.getenv('RUSTC_WRAPPER'),
            'real Windows host with its native compiler required')
    ref=read_json(REF.read_bytes())
    require(ref['status']==STATUS and ref['baseline_file']==BASELINE and ref['baseline_sha256']==BASELINE_SHA and
            ref['canonical_source_lock_sha256']==hashlib.sha256((source/'Cargo.lock').read_bytes()).hexdigest(),'unknown source expectation')
    actual=read_json(actual_path.read_bytes());expected=derive(REF,stage/'source');compare_observed(actual,expected)
    print(f'GPUI_WINDOWS_SOURCE_EXPECTATION_MATCH registry={len(actual["packages"])} workspace={len(actual["workspace"])} verified_modified={len(actual["patched_packages"])} all_feature_license_source_rows=true no_PE_or_release')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);commands=p.add_subparsers(dest='command',required=True)
    s=commands.add_parser('model')
    for n in ('source','input','output'):s.add_argument('--'+n,type=Path,required=True)
    s=commands.add_parser('check')
    for n in ('source','stage','actual'):s.add_argument('--'+n,type=Path,required=True)
    a=p.parse_args()
    if a.command=='model':
        model=delta(read_json(a.input.read_bytes()),a.source.resolve())
        with a.output.open('x',encoding='utf-8',newline='\n') as out:out.write(json.dumps(model,sort_keys=True,indent=2)+'\n')
        require(canonical(derive(a.output))==model['canonical_sha256'],'independent model derivation roundtrip differs')
    else:check(a.source.resolve(),a.stage.resolve(),a.actual.resolve())
