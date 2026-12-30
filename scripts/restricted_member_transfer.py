"""One exact owner-authorized encrypted member transfer; no key generation.

Called only after the same hosted candidate's authenticated independent review
and actual MSI + portable checks. A public Actions artifact must never contain
plaintext native assets. No CLI, signing/approval producer, or arbitrary path.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import struct
import subprocess
from urllib.parse import urlsplit
from urllib.request import build_opener, ProxyHandler, Request
import zipfile

import final_native_review_rendezvous as rendezvous

VERSION='v1.4.0'
WINDOWS_ARCHIVE='https://github.com/FiloSottile/age/releases/download/v1.4.0/age-v1.4.0-windows-amd64.zip'
WINDOWS_ARCHIVE_SHA='127128b0b996b289f83515cf623665c720260cbfbb3546fbf5954e5f50b7b45f'
LINUX_ARCHIVE_SHA='63d2f666efd5456eff86c956449ecb322f2b6eb6c5a5af4714ebb318650867cd'
AUTH_PROOF='proofs/restricted-member-transfer-authorization.json'
# SHA-256 of exactly one separately owner-authorized Dot-cloud public
# recipient, created locally with v1.4.0 PQ by owner-approved preparation.
# No identity or public recipient string enters the frozen source. A different recipient
# requires a new exact source, independent authorization and one-shot scope.
EXPECTED_RECIPIENT_SHA256='a085be0f0e845b581239e4fee7b48a9a2c9b8804e36912a48c873063172fc563'

ASSETS={'relayhush-0.2.0-windows-x64-client.msi','relayhush-0.2.0-windows-x64-client.zip'}
OUTPUTS={name+'.age' for name in ASSETS}|{'transfer-manifest.json'}
ALPHABET='qpzry9x8gf2tvdw0s3jn54khce6mua7l'
BECH32_GENERATORS=(0x3b6a57b2,0x26508e6d,0x1ea119fa,0x3d4233dd,0x2a1462b3)
MAX_TOOL_ARCHIVE=32*1024*1024


class TransferError(ValueError):
    pass


def require(ok,label):
    if not ok:raise TransferError(label)


def file_record(path):
    require(path.is_file() and path.resolve()==path and not path.is_symlink() and
            not getattr(path.lstat(),'st_file_attributes',0)&0x400 and
            stat.S_ISREG(path.stat().st_mode) and path.stat().st_size>0,
            'TRANSFER_UNSAFE_FILE')
    with path.open('rb') as f:
        return {'size':path.stat().st_size,'sha256':hashlib.file_digest(f,'sha256').hexdigest()}


def validate_recipient(recipient):
    # Bech32 textual identity only, not a cryptography implementation. X-Wing
    # public key parsing and encryption are performed by the pinned age CLI.
    require(isinstance(recipient,str) and re.fullmatch(r'age1pq1['+ALPHABET+r']{1952}',recipient),
            'TRANSFER_SINGLE_NATIVE_PQ_RECIPIENT_REQUIRED')
    hrp='age1pq'
    data=[ALPHABET.index(c) for c in recipient[len(hrp)+1:]]
    values=[ord(c)>>5 for c in hrp]+[0]+[ord(c)&31 for c in hrp]+data
    checksum=1
    for v in values:
        top=checksum>>25
        checksum=((checksum&0x1ffffff)<<5)^v
        for bit,generator in enumerate(BECH32_GENERATORS):
            if (top>>bit)&1:checksum^=generator
    require(checksum==1 and data[-7]&3==0 and any(data[:-6]),'TRANSFER_PQ_RECIPIENT_CHECKSUM_OR_ENCODING')
    return hashlib.sha256(recipient.encode('ascii')).hexdigest()


def validate_authorization(value,candidate):
    require(isinstance(value,dict) and set(value)=={'schema','status','candidate','recipient','recipient_sha256',
            'destination','retention_days','assets','public_release'} and type(value['schema']) is int and value['schema']==1 and
            value['status']=='owner-approved-conditional-dot-cloud-transfer' and
            value['candidate']==candidate and value['destination']=='owner-private-dot-cloud-only' and
            type(value['retention_days']) is int and value['retention_days']==1 and
            value['assets']==sorted(ASSETS) and value['public_release'] is False,
            'TRANSFER_OWNER_SCOPE_REFUSED')
    require(validate_recipient(value['recipient'])==value['recipient_sha256']==EXPECTED_RECIPIENT_SHA256,
            'TRANSFER_RECIPIENT_FINGERPRINT_MISMATCH')
    return value


def load_bound_authorization(record,support):
    if AUTH_PROOF not in record['files']:
        return None
    proof=support/AUTH_PROOF
    require(file_record(proof)==record['files'][AUTH_PROOF],'TRANSFER_SIGNED_APPROVAL_CHANGED')
    value=rendezvous.read_json(proof,16*1024)
    return validate_authorization(value,record['candidate'])


def validate_inspection(value,plaintext_size,ciphertext_size):
    require(isinstance(value,dict) and set(value)=={'version','postquantum','armor','stanza_types','sizes'} and
            value['version']=='age-encryption.org/v1' and value['postquantum']=='yes' and
            value['armor'] is False and value['stanza_types']==['mlkem768x25519'],
            'TRANSFER_NOT_SINGLE_PQ_CIPHERTEXT')
    sizes=value['sizes']
    require(isinstance(sizes,dict) and set(sizes)=={'header','armor','overhead','min_payload','max_payload','min_padding','max_padding'} and
            all(type(n) is int and n>=0 for n in sizes.values()) and
            sizes['header']>0 and sizes['overhead']>0 and
            sizes['min_payload']==sizes['max_payload']==plaintext_size>0 and
            sizes['min_padding']==sizes['max_padding']==sizes['armor']==0 and
            sizes['header']+sizes['overhead']+plaintext_size==ciphertext_size,
            'TRANSFER_CIPHERTEXT_PAYLOAD_SIZE_MISMATCH')


def validate_asset_set(root,assets):
    require(root.is_dir() and root.resolve()==root and
            set(p.name for p in root.iterdir())==set(assets)==ASSETS,
            'TRANSFER_ASSET_SET_MISMATCH')
    require(all(file_record(root/name)==assets[name] for name in ASSETS),'TRANSFER_ASSET_BYTES_CHANGED')


def clean_tool_env(env):
    # No identity, GitHub credentials, age plugin/config overrides or
    # untrusted tool settings cross into the encryption process.
    filtered={k:v for k,v in env.items() if not re.search(
        r'(?i)TOKEN|SECRET|PASSWORD|CREDENTIAL|API_KEY|^AGE_|^RELAYHUSH_|^GITHUB_|^ACTIONS_',k)}
    filtered['AGE_PQC_REQUIRED']='YES'
    return filtered


def run_tool(args,env,cwd,timeout=120):
    result=subprocess.run([str(x) for x in args],env=env,cwd=cwd,stdin=subprocess.DEVNULL,
                          stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=timeout)
    require(result.returncode==0 and len(result.stdout)<=64*1024 and len(result.stderr)<=64*1024,
            'TRANSFER_AGE_TOOL_FAILED')
    return result.stdout


def prepare_pinned_tools(work,env):
    require(not work.exists() and work.parent.resolve()==work.parent,'TRANSFER_TOOL_DIR_NOT_FRESH')
    work.mkdir()
    archive=work/'age-windows.zip'
    opener=build_opener(ProxyHandler({}))
    with opener.open(Request(WINDOWS_ARCHIVE,headers={'User-Agent':'Relayhush exact restricted package gate'}),timeout=60) as response:
        url=urlsplit(response.geturl())
        require(url.scheme=='https' and url.hostname in {'github.com','release-assets.githubusercontent.com','objects.githubusercontent.com'},
                'TRANSFER_OFFICIAL_ASSET_REDIRECT')
        total=0
        with archive.open('xb') as f:
            while chunk:=response.read(1024*1024):
                total+=len(chunk)
                require(total<=MAX_TOOL_ARCHIVE,'TRANSFER_AGE_ARCHIVE_LIMIT')
                f.write(chunk)
    require(file_record(archive)['sha256']==WINDOWS_ARCHIVE_SHA,'TRANSFER_AGE_OFFICIAL_HASH')
    tools=[]
    with zipfile.ZipFile(archive) as z:
        for name in ('age.exe','age-inspect.exe'):
            entry='age/'+name
            matches=[x for x in z.infolist() if x.filename==entry]
            require(len(matches)==1,'TRANSFER_AGE_ARCHIVE_MEMBER')
            info=matches[0]
            require(not info.is_dir() and not info.flag_bits&1 and 0<info.file_size<=16*1024*1024 and
                    stat.S_IFMT(info.external_attr>>16) in (0,stat.S_IFREG),'TRANSFER_AGE_ARCHIVE_MEMBER_TYPE')
            path=work/name
            with z.open(info) as inp,path.open('xb') as out:shutil.copyfileobj(inp,out)
            require(path.stat().st_size==info.file_size,'TRANSFER_AGE_TOOL_SIZE')
            with path.open('rb') as f:
                h=f.read(64);require(len(h)==64 and h[:2]==b'MZ','TRANSFER_AGE_PE_FORMAT')
                f.seek(struct.unpack_from('<I',h,60)[0])
                require(f.read(6)==b'PE\x00\x00\x64\x86','TRANSFER_AGE_NOT_AMD64')
            require(run_tool([path,'--version'],env,work,30).decode('ascii').strip()==VERSION,
                    'TRANSFER_AGE_VERSION')
            tools.append(path)
    return tuple(tools)


def prepare_restricted_transfer(*,root,record,support,assets,receipt,summary,env):
    # Caller is the sole same-host final assembly path, immediately after
    # independent package, installer and actual exact-smoke validation.
    host=os.environ;candidate=record['candidate']
    require(all(host.get(k)==v for k,v in {
        'GITHUB_ACTIONS':'true','RUNNER_OS':'Windows','RUNNER_ENVIRONMENT':'github-hosted',
        'GITHUB_REPOSITORY':rendezvous.REPO,'GITHUB_ACTOR':rendezvous.OWNER,
        'GITHUB_EVENT_NAME':'push','GITHUB_RUN_ATTEMPT':'1','GITHUB_REF':candidate['ref'],
        'GITHUB_SHA':candidate['commit'],'GITHUB_RUN_ID':candidate['run_id']}.items()),
        'TRANSFER_EXACT_HOSTED_RUN_REQUIRED')
    rendezvous.validate_review_record(record,summary)
    rendezvous.review_files_local(support,record)
    authorization=load_bound_authorization(record,support)
    if authorization is None:
        print('MEMBER_TRANSFER_BLOCKED_NO_OWNER_RECIPIENT_PROOF',flush=True)
        return None
    native_assets=root/'member-local-assets'
    evidence=root/'evidence'
    require(receipt==evidence/'member-release-receipt.json' and
            root.resolve()==root and root.is_dir(),'TRANSFER_EXACT_BUILD_ROOT')
    receipt_pin=file_record(receipt)
    proof=rendezvous.read_json(receipt)
    candidate=record['candidate']
    require(proof.get('status')=='exact-local-member-packages-only' and
            proof.get('assets')==assets and proof.get('executables')==record['candidate_executables'] and
            proof.get('inventory_sha256')==record['inventory_sha256'] and
            proof.get('review_record_sha256')==file_record(support/rendezvous.RECORD)['sha256'] and
            all(proof.get('source',{}).get(k)==candidate[k] for k in ('commit','tree','cargo_lock_sha256','product_version','feature_args')) and
            proof.get('msi_inspection')==file_record(evidence/'member-msi-inspection.json') and
            proof.get('smoke')==file_record(evidence/'member-install-smoke.json') and
            rendezvous.read_json(evidence/'member-install-smoke.json').get('status')=='actual-member-launch-restart-uninstall-passed' and
            rendezvous.read_json(evidence/'member-install-smoke.json').get('binary_terms')=='MSI refused without assent; portable actual decline, affirmative acceptance and persisted restart',
            'TRANSFER_MEMBER_RECEIPT_NOT_EXACT')
    validate_asset_set(native_assets,assets)
    env=clean_tool_env(env)
    tool_dir=root/'restricted-transfer-age-tools'
    age,inspect=prepare_pinned_tools(tool_dir,env)
    tool_pins={x.name:file_record(x) for x in (age,inspect)}
    export=root/'member-restricted-transfer'
    require(not export.exists(),'TRANSFER_OUTPUT_NOT_FRESH')
    export.mkdir()
    encrypted={}
    try:
        for name in sorted(ASSETS):
            src=native_assets/name;dest=export/(name+'.age')
            require(file_record(src)==assets[name] and not dest.exists(),'TRANSFER_SOURCE_CHANGED_BEFORE_ENCRYPTION')
            run_tool([age,'--encrypt','--recipient',authorization['recipient'],'--output',dest,src],env,tool_dir)
            pin=file_record(dest)
            with dest.open('rb') as body:
                require(body.readline(64)==b'age-encryption.org/v1\n','TRANSFER_CIPHERTEXT_MAGIC')
            inspection=json.loads(run_tool([inspect,'--json',dest],env,tool_dir,60).decode('utf-8'),object_pairs_hook=rendezvous.duplicate_free)
            validate_inspection(inspection,assets[name]['size'],pin['size'])
            encrypted[dest.name]=pin
            require(file_record(src)==assets[name],'TRANSFER_SOURCE_CHANGED_DURING_ENCRYPTION')
        validate_asset_set(native_assets,assets)
        require(file_record(receipt)==receipt_pin and load_bound_authorization(record,support)==authorization and
                tool_pins=={x.name:file_record(x) for x in (age,inspect)},'TRANSFER_POST_ENCRYPTION_BINDING')
        rendezvous.review_files_local(support,record)
        value={'schema':1,'status':'exact-reviewed-member-pq-ciphertext-for-owner-only-not-public-release',
               'candidate':candidate,'member_receipt':receipt_pin,
               'review_record':file_record(support/rendezvous.RECORD),
               'authorization':file_record(support/AUTH_PROOF),'recipient_sha256':authorization['recipient_sha256'],
               'retention_days':1,'age_version':VERSION,'age_windows_archive_sha256':WINDOWS_ARCHIVE_SHA,
               'age_tool_files':tool_pins,'plaintext_assets':assets,'ciphertext_files':encrypted}
        digest=rendezvous.write_json(export/'transfer-manifest.json',value,64*1024)
        require(set(p.name for p in export.iterdir())==OUTPUTS and
                all(file_record(export/name)==pin for name,pin in encrypted.items()) and
                file_record(export/'transfer-manifest.json')['sha256']==digest,'TRANSFER_FINAL_CIPHERTEXT_INVENTORY')
        print('MEMBER_RESTRICTED_PQ_CIPHERTEXT_READY manifest_sha256='+digest+
              ' recipient_sha256='+authorization['recipient_sha256']+' files=2 retention_days=1 not_public_release',flush=True)
        return digest
    except Exception:
        # Fixed fresh directory created by this invocation, no other project or
        # reviewed plaintext is touched. Never leave upload-ready partial output.
        shutil.rmtree(export)
        raise
