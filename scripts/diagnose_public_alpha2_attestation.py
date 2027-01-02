"""One-off credentialless historical public checksum attestation diagnostic.

The sole product release asset read is the already-public 220-byte checksum.
No protected application archive, .1 binaries, signer, package or upload.
"""
import io
import json
import os
from pathlib import Path
import platform
import re
import stat
import subprocess
import sys
import tempfile
from urllib.parse import urlsplit
from urllib.request import build_opener, ProxyHandler, Request, HTTPRedirectHandler
from urllib.error import HTTPError, URLError
import zipfile

ROOT=Path(__file__).resolve().parents[1]
sys.dont_write_bytecode=True
sys.path.insert(0,str(ROOT/'tools/native-notices'))
import final_native_review_rendezvous as r
import v021_public_attestation as a

BASE='ff8af076233d7fcd470a70d1c697979b7dbe2102'
REF='refs/heads/review/v021-public-attestation-alpha2-r2-20270102-ff8af07'
WORKFLOW='.github/workflows/v021-public-attestation-alpha2-diagnostic.yml'
HISTORICAL='a27f922b5b6585abfff5f4c884fd737a2b9d8c55'
HISTORICAL_RUN='51833066858'
SOURCE_REF='refs/heads/main'
IDENTITY='https://github.com/'+r.REPO+'/.github/workflows/ci.yml@'+SOURCE_REF
ASSET='SHA256SUMS.txt';ASSET_ID=942283587
CHECKSUM={'size':220,'sha256':'d21655fc39051a432b9cab4fd732b6df4bb64ef9cbae16f7ce2b2867eac01318'}
CHECKSUM_URL='https://github.com/paintdrip/relayhush/releases/download/v0.1.0-alpha.2/SHA256SUMS.txt'
GH_URL='https://github.com/cli/cli/releases/download/v2.108.0/gh_2.108.0_windows_amd64.zip'
GH_ARCHIVE={'size':15420133,'sha256':'fbf16c540c4c167fd0b55da15e52cd62ee47a36bdb54e3092583699eff301ef7'}
GH_LICENSE={'size':1089,'sha256':'8999137010582da29456c10e0a628bf3fa7ead05ab3ae5f424ad25cd0dd94574'}
SNAP_URL='https://static.crates.io/crates/snap/snap-1.1.1.crate'
CHANGESET={WORKFLOW,'scripts/diagnose_public_alpha2_attestation.py','scripts/v021_public_attestation.py','scripts/test_diagnose_public_alpha2_attestation.py','docs/V021-PUBLIC-ATTESTATION-ALPHA2-DIAGNOSTIC.md'}
phase='scope'


def need(ok,code):r.require(ok,code)


def scope(env,event,system,machine,build):
    a.credentialless(env)
    head=env.get('GITHUB_SHA','')
    required={'GITHUB_ACTIONS':'true','RUNNER_ENVIRONMENT':'github-hosted','RUNNER_OS':'Windows','ImageOS':'win22','GITHUB_REPOSITORY':r.REPO,'GITHUB_REPOSITORY_ID':r.REPO_ID,'GITHUB_REPOSITORY_OWNER':r.OWNER,'GITHUB_REPOSITORY_OWNER_ID':r.OWNER_ID,'GITHUB_ACTOR':r.OWNER,'GITHUB_TRIGGERING_ACTOR':r.OWNER,'GITHUB_ACTOR_ID':r.OWNER_ID,'GITHUB_REF':REF,'GITHUB_EVENT_NAME':'push','GITHUB_RUN_ATTEMPT':'1','GITHUB_WORKFLOW_REF':r.REPO+'/'+WORKFLOW+'@'+REF,'GITHUB_WORKFLOW_SHA':head}
    need(system=='win32' and machine.lower() in ('amd64','x86_64') and build==20348 and r.HEX40.fullmatch(head) and head!=BASE and all(env.get(k)==v for k,v in required.items()),'DIAG_HOST_SCOPE')
    repo=event.get('repository',{});owner=repo.get('owner',{});sender=event.get('sender',{})
    need(event.get('ref')==REF and event.get('before')=='0'*40 and event.get('after')==head and event.get('created') is True and event.get('deleted') is False and event.get('forced') is False and repo.get('id')==int(r.REPO_ID) and repo.get('full_name')==r.REPO and repo.get('private') is False and owner.get('id')==int(r.OWNER_ID) and owner.get('login')==r.OWNER and sender.get('id')==int(r.OWNER_ID) and sender.get('login')==r.OWNER,'DIAG_OWNER_FIRST_CREATED_SCOPE')
    return head


def git(*args):return subprocess.check_output(['git','--no-replace-objects','-C',str(ROOT),*args],stderr=subprocess.DEVNULL,timeout=30,env=r.builder.clean_env(os.environ)).decode('utf-8').strip()


def verify_checkout(head):
    need(git('rev-list','--parents','-n','1','HEAD').split()==[head,BASE] and not git('status','--porcelain','--untracked-files=normal') and set(git('diff','--name-only',BASE,head).splitlines())==CHANGESET,'DIAG_EXACT_HARNESS_SCOPE')
    # The only verified executable tools come from the already pinned parent.
    lock=ROOT/'Cargo.lock'
    import tomllib
    packages=tomllib.loads(lock.read_text(encoding='utf-8'))['package']
    rows=[row for row in packages if row['name']=='snap']
    need(len(rows)==1 and rows[0]['version']=='1.1.1' and rows[0]['checksum']==a.SNAP_SHA,'DIAG_ORIGINAL_LOCKED_CODEC')


def historical_facts():
    run=r.github_json('/repos/'+r.REPO+'/actions/runs/'+HISTORICAL_RUN)
    need(str(run.get('id'))==HISTORICAL_RUN and run.get('head_sha')==HISTORICAL and run.get('head_branch')=='main' and run.get('path')=='.github/workflows/ci.yml' and run.get('event')=='push' and run.get('run_attempt')==1 and run.get('status')=='completed' and run.get('conclusion')=='success' and str(run.get('repository',{}).get('id'))==r.REPO_ID and str(run.get('repository',{}).get('owner',{}).get('id'))==r.OWNER_ID,'DIAG_HISTORICAL_RUN')
    release=r.github_json('/repos/'+r.REPO+'/releases/tags/v0.1.0-alpha.2')
    matching=[row for row in release.get('assets',[]) if row.get('id')==ASSET_ID and row.get('name')==ASSET]
    need(release.get('tag_name')=='v0.1.0-alpha.2' and release.get('draft') is False and len(matching)==1 and matching[0].get('size')==CHECKSUM['size'] and matching[0].get('digest')=='sha256:'+CHECKSUM['sha256'] and matching[0].get('browser_download_url')==CHECKSUM_URL,'DIAG_PUBLIC_CHECKSUM_METADATA')
    tag=r.github_json('/repos/'+r.REPO+'/git/ref/tags/v0.1.0-alpha.2')
    need(tag.get('ref')=='refs/tags/v0.1.0-alpha.2' and tag.get('object',{}).get('type')=='commit' and tag['object'].get('sha')==HISTORICAL,'DIAG_HISTORICAL_TAG')
    workflow=r.github_file(HISTORICAL,'.github/workflows/ci.yml',r.MAX_PROOF).decode('utf-8')
    need('uses: actions/attest@1e69f48acb82d1966a394da916b4c1698aa569d6' in workflow and '            publish/SHA256SUMS.txt\n' in workflow,'DIAG_HISTORICAL_ATTESTED_CHECKSUM_SUBJECT')


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None


def asset_url(value):
    need(isinstance(value,str) and 0<len(value)<=8192 and value.isascii() and all(32<ord(c)<127 for c in value),'DIAG_RELEASE_ASSET_REDIRECT')
    p=urlsplit(value);need(p.scheme=='https' and p.netloc=='release-assets.githubusercontent.com' and not p.fragment and p.path.startswith('/github-production-release-asset/') and '..' not in p.path and p.query,'DIAG_RELEASE_ASSET_REDIRECT')
    return value


def download(url,maximum,pin=None):
    # Exact official public URLs only. One release-asset redirect is allowed;
    # no authorization headers, proxies, or signed query logging.
    need(url in (CHECKSUM_URL,GH_URL,SNAP_URL),'DIAG_DOWNLOAD_ALLOWLIST')
    try:
        opener=build_opener(ProxyHandler({}),NoRedirect())
        def request(target):return opener.open(Request(target,headers={'Accept-Encoding':'identity','User-Agent':'relayhush-public-checksum-diagnostic'}),timeout=30)
        try:res=request(url)
        except HTTPError as e:
            if url not in (CHECKSUM_URL,GH_URL) or e.code not in (302,303,307,308):raise
            location=asset_url(e.headers.get('Location'));e.close();res=request(location)
        with res:
            need(res.status==200 and res.headers.get('Content-Encoding','identity')=='identity','DIAG_PUBLIC_ASSET_RESPONSE')
            size=res.headers.get('Content-Length');need(size is None or size.isdecimal() and int(size)<=maximum,'DIAG_PUBLIC_ASSET_SIZE')
            raw=res.read(maximum+1);need(0<len(raw)<=maximum,'DIAG_PUBLIC_ASSET_SIZE')
            if pin is not None:need({'size':len(raw),'sha256':r.sha_bytes(raw)}==pin,'DIAG_PUBLIC_ASSET_PIN')
            return raw
    except (HTTPError,URLError,OSError,TimeoutError):raise r.RendezvousError('DIAG_PUBLIC_ASSET_UNAVAILABLE') from None


def extract_helper(raw,folder):
    need({'size':len(raw),'sha256':r.sha_bytes(raw)}==GH_ARCHIVE,'DIAG_GH_ARCHIVE_PIN')
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        items=z.infolist();need(len(items)==2 and {p.filename for p in items}=={'bin/gh.exe','LICENSE'} and items[0].header_offset==0,'DIAG_GH_EXACT_ARCHIVE_MEMBERS')
        for name,pin,target in [('bin/gh.exe',a.GH_PIN,'gh.exe'),('LICENSE',GH_LICENSE,None)]:
            info=z.getinfo(name);need(not info.is_dir() and not info.flag_bits&1 and not stat.S_ISLNK(info.external_attr>>16) and info.file_size==pin['size'],'DIAG_GH_ARCHIVE_ENTRY')
            with z.open(info) as inp:body=inp.read(pin['size']+1)
            need({'size':len(body),'sha256':r.sha_bytes(body)}==pin,'DIAG_GH_ARCHIVE_ENTRY_PIN')
            if target:
                offset=int.from_bytes(body[60:64],'little');need(body[:2]==b'MZ' and body[offset:offset+6]==b'PE\x00\x00\x64\x86','DIAG_GH_X64_PE')
                file=folder/target;file.write_bytes(body)
    return file


def command(path,bundle,trust):
    return ['attestation','verify',str(path),'--bundle',str(bundle),'--custom-trusted-root',str(trust),'--hostname','github.com','--repo',r.REPO,'--cert-identity',IDENTITY,'--source-ref',SOURCE_REF,'--source-digest',HISTORICAL,'--signer-digest',HISTORICAL,'--cert-oidc-issuer','https://token.actions.githubusercontent.com','--predicate-type','https://slsa.dev/provenance/v1','--deny-self-hosted-runners','--format','json']


def field_status(row,key,expected):
    if not isinstance(row,dict) or key not in row:return 'MISSING'
    actual=row[key]
    if type(actual) is not type(expected):return 'TYPE_MISMATCH'
    return 'MATCH' if actual==expected else 'VALUE_MISMATCH'


def checked_result(raw,diagnostic=False):
    values=a.decode_json(raw);need(isinstance(values,list) and 0<len(values)<=20,'DIAG_ACTUAL_GH_RESULT_SHAPE')
    # Exact GH v2.108.0 uses sigstore-go v1.4.2 certificate.Summary;
    # subjectAlternativeName is the URI STRING, not a tagged object.
    expected={'sourceRepositoryIdentifier':r.REPO_ID,'sourceRepositoryOwnerIdentifier':r.OWNER_ID,'sourceRepositoryURI':'https://github.com/'+r.REPO,'sourceRepositoryOwnerURI':'https://github.com/'+r.OWNER,'sourceRepositoryDigest':HISTORICAL,'sourceRepositoryRef':SOURCE_REF,'buildSignerURI':IDENTITY,'buildSignerDigest':HISTORICAL,'buildConfigURI':IDENTITY,'buildConfigDigest':HISTORICAL,'issuer':'https://token.actions.githubusercontent.com','subjectAlternativeName':IDENTITY,'buildTrigger':'push','runnerEnvironment':'github-hosted','sourceRepositoryVisibilityAtSigning':'public','runInvocationURI':'https://github.com/'+r.REPO+'/actions/runs/'+HISTORICAL_RUN+'/attempts/1'}
    best=None
    for value in values:
        fields={}
        try:
            result=value['verificationResult'];cert=result['signature']['certificate'];statement=result['statement'];subjects=statement['subject']
            fields={key:field_status(cert,key,want) for key,want in expected.items()}
            fields['TLOG']='MATCH' if isinstance(result.get('verifiedTimestamps'),list) and any(isinstance(x,dict) and x.get('type')=='Tlog' for x in result['verifiedTimestamps']) else 'MISSING'
            fields['PREDICATE']=field_status(statement,'predicateType','https://slsa.dev/provenance/v1')
            # Exact historical producer actions/attest v4.2.2 uses path.parse(file).base.
            names=[x for x in subjects if isinstance(x,dict) and x.get('name')==ASSET] if isinstance(subjects,list) else []
            fields['SUBJECT_NAME']='MATCH' if len(names)==1 else 'MISSING' if not names else 'DUPLICATE'
            fields['SUBJECT_DIGEST']=field_status(names[0],'digest',{'sha256':CHECKSUM['sha256']}) if len(names)==1 else 'MISSING'
            if all(status=='MATCH' for status in fields.values()):
                if diagnostic:marker('POSTPOLICY_ALL_PINNED_FIELDS_MATCH')
                return
        except (KeyError,TypeError,AttributeError):fields={'RESULT_SCHEMA':'MISMATCH'}
        score=sum(status=='MATCH' for status in fields.values())
        if best is None or score>best[0]:best=(score,fields)
    if diagnostic:
        # Only known field names and fixed status enums; never print value,
        # certificate, subject name, raw result, address or path.
        for field,status in best[1].items():print('ALPHA2_PUBLIC_ATTESTATION_POSTPOLICY '+field+' '+status,flush=True)
    raise r.RendezvousError('DIAG_HISTORICAL_CHECKSUM_CERTIFICATE_OR_SUBJECT')


def failure_kind(stderr):
    # Fixed typed categories from upstream CLI diagnostics; never echo stderr.
    text=stderr.decode('utf-8',errors='replace').lower()
    patterns=(('AUTH_REQUIRED',('gh auth login','not authenticated','authentication required')),
              ('FLAG_OR_USAGE',('unknown flag','unknown shorthand flag','unknown command','accepts 1 arg')),
              ('TRUST_ROOT',('error creating sigstore verifier','failed to create custom verifier','no custom verifier found','unable to read file')),
              ('BUNDLE_LOAD',('failed to load bundle','error loading bundle','failed to unmarshal','no attestations found')),
              ('POLICY_OR_DIGEST',('failed to build verification policy','digest mismatch','artifact digest','subject digest','no attestations were verified','failed to verify against issuer')),
              ('OUTPUT',('failed to write json output',)))
    return next((kind for kind,words in patterns if any(word in text for word in words)),'OTHER')


def actual_verify(gh,path,bundle,trust,temporary,env,label,expect_pass=True):
    need(label in ('POSITIVE','NEGATIVE','RECHECK'),'DIAG_UNREVIEWED_VERIFICATION_LABEL')
    with tempfile.TemporaryFile(dir=temporary) as out,tempfile.TemporaryFile(dir=temporary) as err:
        proc=subprocess.run([str(gh),*command(path,bundle,trust)],cwd=temporary,env=env,stdin=subprocess.DEVNULL,stdout=out,stderr=err,timeout=90)
        out.seek(0,os.SEEK_END);out_size=out.tell();err.seek(0,os.SEEK_END);err_size=err.tell()
        need(out_size<=a.MAX_REPLY and err_size<=a.MAX_REPLY,'DIAG_GH_STREAM_LIMIT')
        if proc.returncode!=0:
            err.seek(0);kind=failure_kind(err.read(a.MAX_REPLY+1));marker('GH_'+label+'_EXIT_NONZERO_'+kind)
            need(not expect_pass,'DIAG_GH_CRYPTOGRAPHIC_EXIT_NONZERO')
            need(kind=='POLICY_OR_DIGEST','DIAG_WRONG_DIGEST_NOT_CRYPTOGRAPHIC_REFUSAL')
            return
        marker('GH_'+label+'_EXIT_ZERO')
        need(expect_pass,'DIAG_WRONG_DIGEST_ACCEPTED')
        need(out_size>0,'DIAG_GH_EMPTY_RESULT')
        out.seek(0);checked_result(out.read(a.MAX_REPLY+1),diagnostic=True)

def marker(value):print('ALPHA2_PUBLIC_ATTESTATION_'+value,flush=True)


def main():
    global phase
    head=scope(os.environ,r.read_json(Path(os.environ['GITHUB_EVENT_PATH']).resolve(),r.MAX_RECORD),sys.platform,platform.machine(),sys.getwindowsversion().build)
    verify_checkout(head)
    phase='historical';historical_facts();marker('HISTORICAL_SUBJECT_PIN_OK')
    temp=Path(os.environ['RUNNER_TEMP']).resolve()
    with tempfile.TemporaryDirectory(prefix='rh-alpha2-public-proof-',dir=temp) as folder:
        private=Path(folder).resolve();env=a.child_env(os.environ,private);gh_env=a.gh_environment(private)
        for d in ('gh-config','cache','appdata','localappdata'):(private/d).mkdir()
        phase='checksum';checksum=private/ASSET;checksum.write_bytes(download(CHECKSUM_URL,CHECKSUM['size'],CHECKSUM));marker('PUBLIC_CHECKSUM_BYTES_OK')
        phase='helper';gh=extract_helper(download(GH_URL,GH_ARCHIVE['size'],GH_ARCHIVE),private)
        need(a.run_gh(gh,['--version'],private,gh_env).startswith(a.GH_VERSION),'DIAG_GH_VERSION')
        marker('PINNED_GH_BYTES_AND_VERSION_OK')
        phase='bundle';endpoint='https://api.github.com/repos/'+r.REPO+'/attestations/sha256:'+CHECKSUM['sha256']+'?per_page=20&predicate_type=provenance'
        rows=a.bundle_rows(a.fetch(endpoint,a.MAX_REPLY,api=True));marker('ANONYMOUS_PUBLIC_BUNDLE_LIST_OK')
        # The independently checksum-pinned source decoder is used for the real
        # returned blob; no mock attestation/bundle or locally minted signature.
        phase='codec';cache=private/'crate-cache';cache.mkdir();registry=cache/'original';registry.mkdir()
        original=download(SNAP_URL,a.MAX_COMPRESSED);need(r.sha_bytes(original)==a.SNAP_SHA,'DIAG_SNAP_ARCHIVE_PIN');(registry/(a.SNAP+'.crate')).write_bytes(original)
        decoder=a.build_decoder(cache,private,env,r.builder.TARGET);marker('LOCKED_ORIGINAL_SNAP_DECODER_OK')
        phase='blob';bundle=private/'bundles.jsonl';total=0;decoded_count=0
        with bundle.open('xb') as f:
            for row in rows:
                # Current established updater endpoint returns URL-only. A
                # mere inline legacy fixture is not the transport being proved.
                url=a.bundle_url(row.get('bundle_url'));value=a.decode_blob(decoder,a.fetch(url,a.MAX_COMPRESSED),env);decoded_count+=1
                if row.get('bundle') is not None:need(row['bundle']==value,'DIAG_INLINE_BLOB_MISMATCH')
                raw=a.safe_bundle(value);total+=len(raw);need(total<=a.MAX_REPLY,'DIAG_BUNDLE_AGGREGATE_LIMIT');f.write(raw)
        need(decoded_count==len(rows)>0,'DIAG_REAL_URL_DECODE_REQUIRED');marker('PUBLIC_AZURE_SNAPPY_BUNDLE_OK')
        phase='root';trust=private/'trusted_root.jsonl';trust.write_bytes(a.public_root(a.run_gh(gh,['attestation','trusted-root','--hostname','github.com'],private,gh_env)));marker('PUBLIC_TUF_ROOT_OK')
        phase='positive';actual_verify(gh,checksum,bundle,trust,private,gh_env,'POSITIVE');marker('HISTORICAL_CHECKSUM_CRYPTOGRAPHIC_VERIFICATION_OK')
        phase='negative';wrong_dir=private/'wrong';wrong_dir.mkdir();wrong=wrong_dir/ASSET;bad=bytearray(checksum.read_bytes());bad[0]^=1;wrong.write_bytes(bad)
        need(r.sha(wrong)!=CHECKSUM['sha256'] and wrong.stat().st_size==CHECKSUM['size'],'DIAG_DISTINCT_WRONG_SUBJECT')
        actual_verify(gh,wrong,bundle,trust,private,gh_env,'NEGATIVE',expect_pass=False)
        actual_verify(gh,checksum,bundle,trust,private,gh_env,'RECHECK')
        need(r.file_record(checksum)==CHECKSUM and r.file_record(gh)==a.GH_PIN,'DIAG_HELD_BYTES_CHANGED')
        marker('WRONG_DIGEST_REFUSED_AND_ORIGINAL_REVERIFIED');marker('PASS_NO_RELEASE_AUTHORITY')


if __name__=='__main__':
    try:main()
    except (Exception,KeyboardInterrupt):
        marker('REFUSED_'+phase.upper());raise SystemExit(1) from None
