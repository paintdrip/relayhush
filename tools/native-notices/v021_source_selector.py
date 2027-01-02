#!/usr/bin/env python3
"""Version-scoped, technical v0.2.1 source-only selector. No PE, package or release authority.

The expected graph is reconstructed from the independently reproduced old
source graph and the exact separately audited delta, never from Windows output.
The native receipt is a different object from the historical final candidate.
"""
import argparse
import copy
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import sys
import tempfile
import tomllib

sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent
HARNESS=HERE.parents[1]
sys.path.insert(0,str(HARNESS/'scripts'))
import build_noffmpeg_windows as builder
import gpui_candidate_sources as historical
import gpui_expected_inventory as old_model
import gpui_member_stage_review as renderer
import gpui_prepared_inventory as paired
import inventory as notice_inventory
import prepare_gpui_member_sources as producer
import staged_bridge as bridge

canonical=bridge.canonical
sha=bridge.sha
require=bridge.require
TARGET='x86_64-pc-windows-msvc'
LINUX='x86_64-unknown-linux-gnu'
ROOTS=('relayhush-desktop','relayhush-server','relayhush-updater')
FEATURE='stable-client,voice-vp8-only'
RUST='1.101.0'
RUST_COMMIT='4fe83d837d4fb63f0c49e9bf5c74ea07cb8ced25'
MODEL_SCOPE=old_model.SCOPE
PREPARED_RAW_SCOPE=old_model.RAW_SCOPE
ORIGINAL_RAW_SCOPE='candidate inventory only; no release clearance'
MODEL_BLOCKERS=copy.deepcopy(old_model.MODEL_BLOCKERS)
MISSING_SEAHASH=copy.deepcopy(paired.MISSING)
BASELINE_MODEL_SHA='1931b4ae74d083b323613873477cc3e1dba477b4c412fc06a9c49337159b6653'
# Independently queried exact PR14 tree, then real version-only seven-rekey
# Cargo query. The frozen original archive and notice rows were rehashed.
PREPARED_MODEL_SHA='6a055d60ae4f33821569586a61d74e3dd2dc0b80dee9a5650b4d390878d6c456'
ORIGINAL_MODEL_SHA='b30cc2162315badacd89b6c4a75af0321368deac813e2a8c5a1f9cd34a35539a'
EXTRA_ORIGINAL_ROWS_SHA='e644afdceffb483996c1d9a8dd8f523ac8ad6035ce1e4edb2138628088446b05'
V021_LOCK_SHA='382b321c8c2a58e34e2ad30ba921d98b918049b530563de88516c02e89d239f0'
V021_MANIFEST_SHA='58cef8f4a69d0d1722beca3251b1357dd7c267eae1084967ea720e11e9f1fb10'
PREPARED_LOCK_SHA='99a07cb88dbc3c73d3ec9cdacc87dd3e3e0b117c97dec7dbb627e5bf76ba9495'
ORIGINAL_LOCK_SHA='7baf89cc65b17bda9f563dbb7f86b3d57bb20085180de05bbc2ec88fc046bdf0'
# Derived from the separately reconstructed fetched public Git source stage
# before consulting any actual hosted observation. Pin both exact records
# and both expanded manifests, not just their internal claimed checksums.
ORIGINAL_STAGE_SHA='f33cd91188d6a1e5fa647e88f2e9c219f151640d01721a5332674ccf436d11cb'
RENDERER_STAGE_SHA='f974a6a3ba7c4f46e9d68b5b9eacec328ff3f87de56d0f9f2f6e6b71945abb8a'
ORIGINAL_MANIFEST_SHA='d5b118d0a07dd11c2fe1a27a6fe2784e3a2f1d5d1d32edc90cad0971fb2814f0'
PREPARED_MANIFEST_SHA='6f25aa2e967dd3d7d57bfce135d67b37fab261a192b3a8fefeb6eca465e67163'
RENDERER_TREE_SHA='bd0308801dc31273ed0df636257a0f7e8d79b57b847896623b27c9e4362d7b1c'
OWN={'relayhush-'+n for n in ('appaudio','core','desktop','media','platform','server','updater')}
WINDOWS_ADDED={'Win32_Devices_FunctionDiscovery','Win32_Media_Audio_Endpoints'}
PIN_SCOPE='Exact reviewed source-only v0.2.1 Git identity; no candidate or distribution clearance.'
RECEIPT_SCOPE='Actual Windows v0.2.1 three-source technical selection only, not a PE, package, legal or release approval.'
RECORD='v021-source-only-receipt.json'
NOTICE_DISCLAIMER=b'Unapproved diagnostic Rust notices only. Native SDK, complete binary SBOM and legal review pending.\n'
# Separate authenticated public commit, never its local twin. Exact tree is
# the independently queried version-only child of the actually merged PR14.
SOURCE_PIN={'schema':1,'scope':PIN_SCOPE,'version':'0.2.1',
    'source_commit':'fcde0dd876de8e903a91bff33a4ef3dd608128fb',
    'source_parent':'ff8af076233d7fcd470a70d1c697979b7dbe2102',
    'source_tree':'846c0bb5846abd16cb7798d005db50f0ba755a09',
    'source_crates_sha256':'3786d7324972c566e7a2ed6193dca520fee7ca5ba95393a5daacd32855128090',
    'canonical_manifest_sha256':V021_MANIFEST_SHA,'canonical_lock_sha256':V021_LOCK_SHA}
HEX40=re.compile(r'[0-9a-f]{40}\Z')
HEX64=re.compile(r'[0-9a-f]{64}\Z')


def expected_prepared():
    value=copy.deepcopy(historical.raw_expected())
    require(canonical(value)==BASELINE_MODEL_SHA and value['host']==LINUX and
            value['scope']==MODEL_SCOPE and value['blockers']==MODEL_BLOCKERS,
            'unrecognized immutable historical model')
    changed=[]
    for p in value['workspace']:
        if p['name'] in OWN:
            require(p['version']=='0.2.0','unexpected historical workspace version')
            p['version']='0.2.1';changed.append(p['name'])
    require(len(changed)==len(OWN) and set(changed)==OWN,'seven exact first-party version rekeys required')
    rows=[p for p in value['packages'] if (p['name'],p['version'])==('windows','0.62.2')]
    require(len(rows)==1 and len(rows[0]['features'])==1,'unexpected Windows feature-instance matrix')
    previous=rows[0]['features'][0].split(',')
    require(previous==sorted(set(previous)) and not WINDOWS_ADDED.intersection(previous),'unexpected Windows historical feature selection')
    rows[0]['features']=[','.join(sorted(set(previous)|WINDOWS_ADDED))]
    value['cargo_lock_sha256']=PREPARED_LOCK_SHA
    require(canonical(value)==PREPARED_MODEL_SHA,'independent prepared v0.2.1 model reconstruction differs')
    return value


def expected_original(prepared=None):
    value=copy.deepcopy(expected_prepared() if prepared is None else prepared)
    require(canonical(value)==PREPARED_MODEL_SHA,'unrecognized independent v0.2.1 model')
    gpui=[p for p in value['patched_packages'] if (p['name'],p['version'])==('gpui','0.3.0')]
    require(len(gpui)==1,'missing separately verified GPUI source')
    g=gpui[0]
    original_gpui={k:copy.deepcopy(g[k]) for k in ('name','version','checksum','license','features','repository','vcs','archive_notices','inherited_notices')}
    original_gpui.update(source=g['original_source'],embedded_notices={})
    # Original seahash row was verified from the original locked archive and
    # query, not fabricated as a replacement notice. Its blocker is retained.
    seahash={'name':'seahash','version':'4.1.0','source':g['original_source'],
        'checksum':'1c107b6f4780854c8b126e228ea8869f4d7b71260f962fefb57b996b8959ba6b',
        'license':'MIT','features':['default'],'repository':'https://gitlab.redox-os.org/redox-os/seahash',
        'vcs':{'git':{'sha1':'94b632aeac099031c373599313d5b5f0acbbaec0'}},
        'archive_notices':{},'embedded_notices':{},'inherited_notices':[]}
    extras=[original_gpui,seahash]
    require(canonical(extras)==EXTRA_ORIGINAL_ROWS_SHA,'independent original GPUI/seahash rows differ')
    value['packages']=sorted(value['packages']+extras,key=lambda p:(p['name'],p['version']))
    value['patched_packages']=[p for p in value['patched_packages'] if p is not g]
    value.update(scope=ORIGINAL_RAW_SCOPE,cargo_lock_sha256=ORIGINAL_LOCK_SHA,
                 blockers=[MISSING_SEAHASH,*MODEL_BLOCKERS])
    require(canonical(value)==ORIGINAL_MODEL_SHA,'independent original v0.2.1 model reconstruction differs')
    return value


def compare_native(prepared,original):
    """Strict complete dictionary equality rejects unknown fields/tokens too.

    This is only the graph predicate. Actual native invocation and source
    identity are checked separately before any technical receipt is written.
    """
    expected=expected_prepared();other=expected_original(expected)
    require(prepared=={**expected,'host':TARGET,'scope':PREPARED_RAW_SCOPE,'blockers':[]},
            'v0.2.1 actual Windows prepared full source/notice matrix differs')
    require(original=={**other,'host':TARGET,'scope':ORIGINAL_RAW_SCOPE,'blockers':[MISSING_SEAHASH]},
            'v0.2.1 actual Windows original full source/notice matrix differs')
    require(paired.compare(original,prepared)==(433,3),'unexpected original/prepared source comparison')


def validate_source_pin(pin):
    keys={'schema','scope','version','source_commit','source_parent','source_tree','source_crates_sha256','canonical_manifest_sha256','canonical_lock_sha256'}
    require(isinstance(pin,dict) and set(pin)==keys and type(pin['schema']) is int and pin['schema']==1 and
            pin['scope']==PIN_SCOPE and pin['version']=='0.2.1','new independently pinned exact v0.2.1 source required')
    require(all(isinstance(pin[k],str) and HEX40.fullmatch(pin[k]) for k in ('source_commit','source_parent','source_tree')) and
            isinstance(pin['source_crates_sha256'],str) and HEX64.fullmatch(pin['source_crates_sha256']) and
            all(isinstance(pin[k],str) and HEX64.fullmatch(pin[k]) for k in ('canonical_manifest_sha256','canonical_lock_sha256')) and
            pin['canonical_manifest_sha256']==V021_MANIFEST_SHA and pin['canonical_lock_sha256']==V021_LOCK_SHA,
            'unreviewed v0.2.1 source identity or version-only manifest/lock')


def git_output(source,*args):
    return subprocess.check_output(['git','-C',str(source),*args],timeout=45)


def git_identity(root):
    require(root.resolve()==root and root.is_dir() and (root/'.git').exists(),'exact canonical Git checkout required')
    commit=git_output(root,'rev-parse','HEAD').decode('ascii').strip()
    tree=git_output(root,'rev-parse','HEAD^{tree}').decode('ascii').strip()
    require(HEX40.fullmatch(commit) and HEX40.fullmatch(tree) and not git_output(root,'status','--porcelain','--untracked-files=normal').strip(),'clean exact Git checkout required')
    return {'commit':commit,'tree':tree}


def verify_tracked_bytes(root,paths):
    rows={}
    for entry in git_output(root,'ls-tree','-r','-z','HEAD','--',*paths).split(b'\0'):
        if not entry:continue
        meta,name=entry.split(b'\t',1);mode,kind,oid=meta.decode('ascii').split();name=name.decode('utf-8')
        require(kind=='blob' and mode in ('100644','100755'),'unreviewed tool/material file kind')
        raw=bridge.path(root,name).read_bytes()
        require(bridge.blob(raw)==oid,'tracked tool/material bytes differ from Git object')
        rows[name]=sha(raw)
    require(rows,'no tracked tool/material bytes')
    return canonical(rows)


def source_identity(source):
    pin=SOURCE_PIN;validate_source_pin(pin)
    identity=git_identity(source)
    require(identity=={'commit':pin['source_commit'],'tree':pin['source_tree']} and
            git_output(source,'rev-list','--parents','-n','1','HEAD').decode('ascii').split()==[pin['source_commit'],pin['source_parent']],
            'v0.2.1 source checkout or actual sole merged parent differs from independent harness pin')
    head,rows,crates=bridge.source_identity(source)
    require(head==identity['commit'] and canonical(crates)==pin['source_crates_sha256'] and
            rows['Cargo.toml']==V021_MANIFEST_SHA and rows['Cargo.lock']==V021_LOCK_SHA,'complete independently pinned first-party source/lock differs')
    manifest=tomllib.loads((source/'Cargo.toml').read_text(encoding='utf-8'))
    require(manifest['workspace']['package']['version']=='0.2.1' and not (source/'.cargo').exists(),'unexpected workspace version or Cargo configuration')
    return {**identity,'parent':pin['source_parent'],'crates_sha256':canonical(crates),'manifest_sha256':rows['Cargo.toml'],'lock_sha256':rows['Cargo.lock']}


def harness_identity(expected_commit):
    identity=git_identity(HARNESS)
    require(HEX40.fullmatch(expected_commit) and identity['commit']==expected_commit and os.environ.get('GITHUB_SHA')==expected_commit and
            git_output(HARNESS,'rev-list','--parents','-n','1','HEAD').decode('ascii').split()==[expected_commit,SOURCE_PIN['source_commit']],
            'separate exact independent harness direct child of pinned public source required')
    materials=verify_tracked_bytes(HARNESS,('tools/native-notices','scripts/prepare_gpui_member_sources.py',
        'scripts/prepare_participant_gain_source.py','scripts/build_noffmpeg_windows.py','scripts/collect_notices.py'))
    return {**identity,'tool_material_sha256':materials}


def disjoint(*roots):
    require(all(p.resolve()==p for p in roots) and all(not a.is_relative_to(b) and not b.is_relative_to(a)
        for i,a in enumerate(roots) for b in roots[i+1:]),'separate canonical source, independent harness and owned work directory required')


def actual_windows():
    # An observation produced on Linux or a shadowed compiler never reaches the native gate.
    require(sys.platform=='win32' and platform.machine().lower() in ('amd64','x86_64') and
            os.environ.get('GITHUB_ACTIONS')=='true' and os.environ.get('RUNNER_OS')=='Windows' and
            os.environ.get('RUNNER_ENVIRONMENT')=='github-hosted' and os.environ.get('GITHUB_REPOSITORY')=='paintdrip/relayhush' and
            os.environ.get('GITHUB_REF')=='refs/heads/review/v021-final-source-ff8af076233d' and os.environ.get('GITHUB_ACTOR')=='paintdrip' and os.environ.get('GITHUB_RUN_ATTEMPT')=='1' and
            not any(os.environ.get(k) for k in ('RUSTC','RUSTC_WRAPPER','RUSTC_WORKSPACE_WRAPPER','RUSTFLAGS','CARGO_ENCODED_RUSTFLAGS','LK_CUSTOM_WEBRTC','LK_DEBUG_WEBRTC')),
            'actual isolated hosted Windows source-only host required; no compiler/SDK overrides or historical reserved lane')


def configure_native(work):
    # Fresh Cargo home, no inherited Cargo source aliases, registry tokens, SDK,
    # GitHub upload/password environment, or caller-selected compiler wrapper.
    actual_windows()
    env=builder.clean_env(os.environ)
    for k in list(env):
        if k.upper().startswith(('CARGO_','RUSTC_')) or k.upper() in ('RUSTC','RUSTUP_TOOLCHAIN','RUSTFLAGS'):
            env.pop(k,None)
    cargo_home=work/'cargo-home';target=work/'query-target'
    env.update(CARGO_HOME=str(cargo_home),CARGO_TARGET_DIR=str(target),RUSTUP_TOOLCHAIN=RUST,CARGO_TERM_COLOR='never',PYTHONDONTWRITEBYTECODE='1')
    # Resolve actual installed pinned Rustup toolchain binaries before issuing
    # metadata queries; never use a spoofed RustC wrapper.
    for name in ('rustc','cargo'):
        location=Path(subprocess.check_output(['rustup','which','--toolchain',RUST,name],env=env,text=True,timeout=20).strip())
        require(location.resolve()==location and location.is_file() and location.name.lower()==name+'.exe','missing actual pinned native toolchain binary')
        if name=='rustc':tool_bin=location.parent
        else:require(location.parent==tool_bin,'mixed native Cargo/Rust compiler toolchains')
    env['PATH']=str(tool_bin)+os.pathsep+env['PATH']
    version=subprocess.check_output([str(tool_bin/'rustc.exe'),'-Vv'],env=env,text=True,timeout=15).splitlines()
    require('host: '+TARGET in version and 'commit-hash: '+RUST_COMMIT in version and 'release: '+RUST in version,
            'actual native Rust compiler host/commit/version differs')
    require(subprocess.check_output([str(tool_bin/'cargo.exe'),'-V'],env=env,text=True,timeout=15).startswith('cargo '+RUST+' '),'actual pinned Cargo version differs')
    os.environ.clear();os.environ.update(env)


def fetch_public_archives(source,work):
    require(not (work/'cargo-home/config').exists() and not (work/'cargo-home/config.toml').exists(),'unexpected Cargo configuration')
    subprocess.run(['cargo','fetch','--locked'],cwd=source,check=True,timeout=300,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    os.environ['CARGO_NET_OFFLINE']='true'
    candidates=[p for p in (work/'cargo-home/registry/cache').iterdir() if p.is_dir() and
                all((p/(n+'.crate')).is_file() for n in ('gpui-0.3.0','libwebrtc-0.5.2','webrtc-sys-0.4.2'))]
    require(len(candidates)==1,'one fresh public registry archive cache required')
    return candidates[0]


def verify_notice_matrix(graph,root):
    matrix={}
    for row in graph['packages']+graph['patched_packages']:
        prefix='rust/'+row['name']+'-'+row['version']+'/'
        def add(relative,digest):
            path=prefix+relative;bridge.relative(path)
            require(isinstance(digest,str) and HEX64.fullmatch(digest) and (path not in matrix or matrix[path]==digest),'ambiguous retained notice path/digest')
            matrix[path]=digest
        for key in ('archive_notices','embedded_notices'):
            for name,digest in row[key].items():add(name,digest)
        for item in row['inherited_notices']:
            add('upstream/'+item['revision']+'/'+item['upstream_path'],item['sha256'])
    # Only the tool's own disclaimer may have the native Windows newline;
    # retained legal bytes and their exact digests never undergo conversion.
    disclaimer=bridge.path(root,'NOT-FOR-DISTRIBUTION.txt').read_bytes()
    require(disclaimer==NOTICE_DISCLAIMER or sys.platform=='win32' and disclaimer==NOTICE_DISCLAIMER.replace(b'\n',b'\r\n'), 'missing exact diagnostic notice disclaimer')
    matrix['NOT-FOR-DISTRIBUTION.txt']=sha(disclaimer)
    require(bridge.inventory(root)==matrix,'retained native notice matrix differs in paths or bytes')
    return canonical(matrix)


def stage_identity(source,stage):
    checked=renderer.verify(source,stage)
    renderer_raw=bridge.path(stage,'gpui-clipboard-prov.json').read_bytes()
    original_raw=bridge.path(stage/'gain-baseline','stage-prov.json').read_bytes()
    proof=bridge.read_json(renderer_raw)
    base=bridge.read_json(original_raw)
    require(sha(original_raw)==ORIGINAL_STAGE_SHA and sha(renderer_raw)==RENDERER_STAGE_SHA and
            proof['source_commit']==base['source_commit']==SOURCE_PIN['source_commit'] and
            proof['member_manifests']=={'Cargo.lock':PREPARED_LOCK_SHA,'Cargo.toml':PREPARED_MANIFEST_SHA} and
            base['staged_manifest_hashes']=={'Cargo.lock':ORIGINAL_LOCK_SHA,'Cargo.toml':ORIGINAL_MANIFEST_SHA} and
            base['source_manifest_hashes']=={'Cargo.lock':V021_LOCK_SHA,'Cargo.toml':V021_MANIFEST_SHA} and
            base['patch_manifest_sha256']==bridge.DIAGNOSTIC_PATCH_SHA and
            checked['release_clearance'] is False and checked['member_tree_sha256']==RENDERER_TREE_SHA and
            (checked['original_source_files'],checked['changed_source_files'],checked['patched_media_crates'])==(172,3,2),
            'independent exact v0.2.1 source-stage proof differs')
    return {'original_stage_proof_sha256':sha(original_raw),'renderer_stage_proof_sha256':sha(renderer_raw),
            'prepared_manifest_hashes':proof['member_manifests'],'original_manifest_hashes':base['staged_manifest_hashes'],
            'renderer_tree_sha256':checked['member_tree_sha256']}


def manifest_receipt(source,work,harness_commit):
    # Re-open all carried-forward source files and observed native full rows,
    # retaining the two explicit model blockers in the technical receipt.
    actual_windows();disjoint(source,HARNESS,work)
    source_id=source_identity(source);harness_id=harness_identity(harness_commit)
    stage=work/'prepared';stage_id=stage_identity(source,stage)
    base=work/'complete-pair';p=bridge.path(base,'prepared.json');o=bridge.path(base,'original.json')
    prepared=bridge.read_json(p.read_bytes());original=bridge.read_json(o.read_bytes())
    compare_native(prepared,original)
    notice_hash=verify_notice_matrix(prepared,base/'prepared-notices')
    original_notice_hash=verify_notice_matrix(original,base/'original-notices')
    require(stage_identity(source,stage)==stage_id and source_identity(source)==source_id and harness_identity(harness_commit)==harness_id,'canonical source/harness changed during native readback')
    return {'schema':1,'version':'0.2.1','scope':RECEIPT_SCOPE,'source':source_id,'harness':harness_id,
        'source_stage':stage_id,'windows_host':TARGET,'rust_commit':RUST_COMMIT,'roots':list(ROOTS),'feature':FEATURE,
        'prepared_independent_model_sha256':PREPARED_MODEL_SHA,'original_independent_model_sha256':ORIGINAL_MODEL_SHA,
        'model_blockers':MODEL_BLOCKERS,'native_prepared_blockers':[],'native_original_blockers':[MISSING_SEAHASH],
        'prepared_observation_sha256':sha(p.read_bytes()),'original_observation_sha256':sha(o.read_bytes()),
        'prepared_notice_matrix_sha256':notice_hash,'original_notice_matrix_sha256':original_notice_hash,
        'release_clearance':False}


def stable_json(value):
    return (json.dumps(value,ensure_ascii=True,sort_keys=True,indent=2)+'\n').encode('ascii')


def run(source,work,harness_commit):
    actual_windows();disjoint(source,HARNESS,work);require(not work.exists(),'fresh owned source-only work directory required')
    source_id=source_identity(source);harness_id=harness_identity(harness_commit)
    require(not work.exists(),'fresh owned source-only work directory required');work.mkdir()
    configure_native(work)
    cache=fetch_public_archives(source,work)
    stage=work/'prepared';producer.prepare(source,stage,source_id['commit'],cache)
    stage_id=stage_identity(source,stage)
    require(not stage.is_relative_to(source) and not stage.is_relative_to(HARNESS),'independent stage required')
    require(not (work/'complete-pair').exists(),'fresh independent native observation required')
    require((notice_inventory.TARGET,notice_inventory.ROOTS,notice_inventory.RUST_COMMIT,paired.FEATURE)==(TARGET,ROOTS,RUST_COMMIT,FEATURE),'actual three-root collector contract changed')
    paired.run(source,stage,work/'complete-pair')
    require(stage_identity(source,stage)==stage_id and source_identity(source)==source_id and harness_identity(harness_commit)==harness_id,'source/harness changed during actual Windows query')
    receipt=manifest_receipt(source,work,harness_commit)
    with (work/RECORD).open('xb') as f:f.write(stable_json(receipt))
    verify(source,work,harness_commit)


def verify(source,work,harness_commit):
    actual_windows();disjoint(source,HARNESS,work)
    rec=bridge.path(work,RECORD)
    before=manifest_receipt(source,work,harness_commit)
    require(rec.read_bytes()==stable_json(before),'v0.2.1 source-only receipt is not exact independently re-opened source evidence')
    # A caller cannot turn a constructed expected JSON and a self-written
    # receipt into proof by asking for verification. Re-run the actual pinned
    # native three-root query into a new owned output, with original archives
    # re-read and verified. Do not fetch again, use the same verified cache.
    configure_native(work)
    require(not (work/'cargo-home/config').exists() and not (work/'cargo-home/config.toml').exists(),'unexpected Cargo configuration')
    os.environ['CARGO_NET_OFFLINE']='true'
    with tempfile.TemporaryDirectory(prefix='v021-recheck-',dir=work) as temporary:
        independent=Path(temporary).resolve()/'native-pair'
        paired.run(source,work/'prepared',independent)
        fresh_prepared=bridge.read_json(bridge.path(independent,'prepared.json').read_bytes())
        fresh_original=bridge.read_json(bridge.path(independent,'original.json').read_bytes())
        compare_native(fresh_prepared,fresh_original)
        require(verify_notice_matrix(fresh_prepared,independent/'prepared-notices')==before['prepared_notice_matrix_sha256'] and
                verify_notice_matrix(fresh_original,independent/'original-notices')==before['original_notice_matrix_sha256'],
                'independent repeated native notice matrix differs')
    require(manifest_receipt(source,work,harness_commit)==before and rec.read_bytes()==stable_json(before),
            'v0.2.1 source/receipt changed during repeated actual Windows query')
    print('V021_WINDOWS_TECHNICAL_SOURCE_ONLY_MATCH registry=433 workspace=8 modified=3 independent_native_requery=true no_PE_package_legal_or_release_clearance')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=['prepare-and-check-native','verify-source-only'])
    parser.add_argument('--source',type=Path,required=True);parser.add_argument('--work',type=Path,required=True)
    parser.add_argument('--harness-commit',required=True)
    args=parser.parse_args()
    try:
        if args.action=='prepare-and-check-native':run(args.source.absolute(),args.work.absolute(),args.harness_commit)
        else:verify(args.source.absolute(),args.work.absolute(),args.harness_commit)
    except (ValueError,OSError,KeyError,subprocess.SubprocessError):
        # Never put unexpected path/source/license/credentials in public CI stdout.
        raise SystemExit('V021_SOURCE_ONLY_REFUSED independent source or native observation did not match') from None
