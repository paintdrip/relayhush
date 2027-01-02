"""Private .1 installer contract preflight, not package or signature admission.

No CLI, network, compiler, MSI/ZIP writer, signer, or legacy approval fallback.
The future independently authenticated held .1 runner must provide the pins.
A passing structural result is deliberately incapable of authorizing a build.
"""
from dataclasses import dataclass, field
import hashlib
import importlib.util
from pathlib import Path
import re
import sys

P='fcde0dd876de8e903a91bff33a4ef3dd608128fb'
PT='846c0bb5846abd16cb7798d005db50f0ba755a09'
LOCK='382b321c8c2a58e34e2ad30ba921d98b918049b530563de88516c02e89d239f0'
VERSION='0.2.1'
WIX_LOCK='00246ea920b62a23409d707c326f910d1bc81fa397973fa32380e4cc577fa684'
ICON_SHA='476be866f97eda4578f5f3259f3e76eaa3e2f9c2bfdd4ffd01fded70fe6b837a'
ROOT=Path(__file__).resolve().parents[1]
# Hash and size of the checked-in first-party icon, independently fixed source.
ICON={'sha256':ICON_SHA,'size':61105}
PRODUCT_CODE='{256223b8-5d6f-5f9b-b452-3e2584ae2765}'
UPGRADE_CODE='{ac98289c-74c5-430d-9423-e55d033b0913}'
EXES={'relayhush-desktop.exe','relayhush-server.exe'}
CLIENT_ASSETS=frozenset({'relayhush-0.2.1-windows-x64-client.msi','relayhush-0.2.1-windows-x64-client.zip'})
UPDATER_ASSETS=CLIENT_ASSETS|{'SHA256SUMS.txt'}
REVIEW_KIND='relayhush-v021-held-installer-review-relationships-v1'
APPROVAL_KIND='relayhush-v021-held-installer-approval-relationships-v1'
HELD={'initial_inventory','material_manifest','reference_record','final_record','updated_inventory','native_review','expected_graph','installer_toolchain_review','installer_approval','sdk_archive'}
# A record cannot contain its own digest; installer approval is input to final
# review and must not reference the final record that will bind approval bytes.
RECORD_REFS=HELD-{'final_record'}
APPROVAL_REFS=HELD-{'final_record','installer_approval'}
REQUIRED_STAGE=EXES|{'LICENSE','BUILD-INFO.json','PACKAGE-MANIFEST.json','sbom-desktop.cdx.json','sbom-server.cdx.json','native-components.json','WINDOWS-NATIVE-PREVIEW.md'}
SCOPE={'product_commit','product_tree','harness_commit','harness_tree','run_id','attempt','ref','version','cargo_lock_sha256'}


def require(value,message):
    if not value:raise ValueError(message)

def package_module():
    p=ROOT/'tools/windows-installer/package.py'
    spec=importlib.util.spec_from_file_location('v021_existing_member_package',p)
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod);return mod

def check_stage_names(stage):
    # Reuse the production native package *path* policy, not its historical
    # .0 selected-graph approval or its packaging entrypoint.
    directory=ROOT/'tools/native-notices'
    sys.path.insert(0,str(directory))
    try:
        import native_package_evidence as native
    finally:sys.path.pop(0)
    require(Path(native.__file__).resolve()==directory/'native_package_evidence.py','Wrong native package path policy source')
    for name in stage:native.package_path(name)


def pin(record):
    require(isinstance(record,dict) and set(record)=={'sha256','size'} and type(record['size']) is int and record['size']>0 and isinstance(record['sha256'],str) and re.fullmatch('[0-9a-f]{64}',record['sha256']),'Invalid exact held file record')
    return record

def pins(value,names=None):
    require(isinstance(value,dict) and (names is None or set(value)==names),'Wrong held file set')
    for record in value.values():pin(record)

def check_scope(scope):
    require(isinstance(scope,dict) and set(scope)==SCOPE,'Unknown exact held scope')
    require(scope['product_commit']==P and scope['product_tree']==PT and scope['cargo_lock_sha256']==LOCK and scope['version']==VERSION,'Wrong fixed .1 product identity')
    for key in ('harness_commit','harness_tree'):
        require(isinstance(scope[key],str) and re.fullmatch('[0-9a-f]{40}',scope[key]),'Missing exact independent harness identity')
    require(scope['harness_commit']!=P and scope['harness_tree']!=PT and isinstance(scope['run_id'],str) and re.fullmatch('[1-9][0-9]{0,19}',scope['run_id']) and scope['attempt']=='1' and isinstance(scope['ref'],str) and re.fullmatch(r'refs/heads/[a-zA-Z0-9._/-]{1,140}',scope['ref']),'Missing exact external harness/run scope')

def file_record(path):
    path=Path(path)
    require(path.is_file() and path.resolve()==path and not getattr(path.lstat(),'st_file_attributes',0)&0x400,'Unsafe or missing held file')
    with path.open('rb') as f:return {'size':path.stat().st_size,'sha256':hashlib.file_digest(f,'sha256').hexdigest()}

@dataclass(frozen=True)
class PreflightFacts:
    version:str=field(default=VERSION,init=False)
    package_authorized:bool=field(default=False,init=False)
    release_clearance:bool=field(default=False,init=False)


def check_relationships(scope,held,executables,stage,record,approval,tool_review):
    """Check a finite structural envelope, not authenticity.

    `scope` and `held` must ultimately come from independently authenticated
    external exact receipts. No values supplied to this function are authority.
    Caller must also re-read actual files with check_held_bytes and run the
    separately reviewed .1 native gate, before any future admitted assembly.
    """
    check_scope(scope);pins(held,HELD);pins(executables,EXES);pins(stage)
    require(REQUIRED_STAGE<=set(stage) and all(stage[n]==executables[n] for n in EXES),'Wrong reviewed stage / PE relationship')
    mod=package_module()
    require(set(stage).isdisjoint({'relayhush-installation.txt','CANDIDATE-PACKAGE-MANIFEST.json'}),'Candidate already contains a derived installer marker')
    for name in stage:mod.safe_path(name)
    check_stage_names(stage)
    require(record=={'kind':REVIEW_KIND,'scope':scope,'held':{k:held[k] for k in RECORD_REFS},'executables':executables,'stage':stage},'Wrong or legacy final review relationship')
    require(approval=={'kind':APPROVAL_KIND,'scope':scope,'held':{k:held[k] for k in APPROVAL_REFS},'executables':executables,'stage':stage,'wix_lock_sha256':WIX_LOCK,'icon_sha256':ICON_SHA},'Wrong or legacy installer approval relationship')
    require(isinstance(tool_review,dict) and set(tool_review)=={'wix_toolchain_lock_sha256','binary_streams','custom_actions','rights_proof'} and tool_review['wix_toolchain_lock_sha256']==WIX_LOCK and tool_review['binary_streams']=={} and tool_review['custom_actions']==[['LaunchClient','210','clientexe','']],'Wrong exact WiX toolchain/stream review')
    proof=tool_review['rights_proof'];require(isinstance(proof,dict) and set(proof)=={'path','sha256','size'} and proof['path'].startswith('proofs/'),'Missing actual reviewed WiX rights text')
    mod.safe_path(proof['path']);pin({k:proof[k] for k in ('sha256','size')})
    require(file_record(ROOT/'tools/windows-installer/wix-toolchain-lock.json')['sha256']==WIX_LOCK and file_record(ROOT/'crates/desktop/assets/relayhush.ico')==ICON,'Pinned vendor toolchain or first-party icon source changed')
    return PreflightFacts()


def check_held_bytes(paths,expected,stage_root,stage,review_support,tool_review):
    """Re-read exact held files, stage and actual WiX rights text; no output."""
    pins(expected,HELD);require(set(paths)==HELD,'Missing held material paths')
    require(all(file_record(paths[name])==record for name,record in expected.items()),'Held material bytes replaced')
    require(len({Path(p).resolve() for p in paths.values()})==len(paths),'Aliased held material paths')
    check_stage_names(stage)
    mod=package_module();mod.validate_payload(Path(stage_root),stage)
    proof=tool_review['rights_proof'];mod.safe_path(proof['path'])
    require(file_record(Path(review_support)/proof['path'])=={k:proof[k] for k in ('sha256','size')},'WiX rights evidence changed')
    return PreflightFacts()


def require_actual_installer_admission(_facts):
    # No externally approved H / review signer refs+workflow, attestation
    # verifier or native .1 verifier is wired here. Refuse all real builds,
    # including unsigned, old .0, synthetic and self-asserted approval inputs.
    raise ValueError('AUTHENTICATED_V021_REVIEW_PROTOCOL_AND_NATIVE_PACKAGE_GATE_REQUIRED')


def checksum_manifest(assets):
    """Format the exact two final asset hash rows; this grants no publication."""
    pins(assets,CLIENT_ASSETS)
    return ''.join(f'{assets[name]["sha256"]}  {name}\n' for name in sorted(CLIENT_ASSETS)).encode('ascii')


def standard_msi_claim(exit_code,*,standard_token,exact_smoke):
    if exit_code==1625:return 'blocked-by-policy-1625'
    if exit_code!=0 or exact_smoke is not True:return 'unverified'
    if standard_token is not True:return 'hosted-runner-only'
    return 'actual-standard-user-msi-passed'
