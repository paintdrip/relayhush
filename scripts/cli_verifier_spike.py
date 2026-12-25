#!/usr/bin/env python3
"""One hosted Windows crypto verification spike. No app run, install, or upload."""
from __future__ import annotations
import hashlib,io,json,os,pathlib,re,shutil,stat,struct,subprocess,sys,tempfile,time,urllib.request,urllib.parse,urllib.error,zipfile
from dataclasses import dataclass

CLI_NAME='gh_2.108.0_windows_amd64.zip';CLI_SIZE=15420133;CLI_SHA='fbf16c540c4c167fd0b55da15e52cd62ee47a36bdb54e3092583699eff301ef7'
EXE_SIZE=42445624;EXE_SHA='0f91a3524706cd8dd4842ba269d972952683e5380dbf73c86330195e7a6e8cab'
LICENSE_SIZE=1089;LICENSE_SHA='8999137010582da29456c10e0a628bf3fa7ead05ab3ae5f424ad25cd0dd94574'
TEXT_NAME='relayhush-0.1.0-alpha.2-windows-x64-text-preview.zip';TEXT_SIZE=8181221;TEXT_SHA='fb617e08309e994b107e3022e3a7a6e01c77e6d18cc9e44e04ab169285b94a5f'
GLOBAL=12*60; BODY_LIMIT=8*1024*1024; OUT_LIMIT=16*1024*1024
class SpikeError(Exception):pass

def need(ok,label):
    if not ok:raise SpikeError(label)

def sha(raw):return hashlib.sha256(raw).hexdigest()

def file_sha(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

@dataclass(frozen=True)
class Policy:
    repo:str;repo_id:int;owner_id:int;ref:str;workflow:str;commit:str;event:str
    @property
    def identity(self):return f'https://github.com/{self.repo}/.github/workflows/{self.workflow}@{self.ref}'
CLI=Policy('cli/cli',212613049,59704711,'refs/heads/trunk','deployment.yml','2f28d66fec4786d7e0fe6e549407932b73435b81','workflow_dispatch')
APP=Policy('paintdrip/relayhush',1511597455,108071652,'refs/heads/main','ci.yml','a27f922b5b6585abfff5f4c884fd737a2b9d8c55','push')

def assert_scope(env,platform):
    exact={'GITHUB_ACTIONS':'true','RUNNER_OS':'Windows','RUNNER_ENVIRONMENT':'github-hosted','GITHUB_REF':'refs/heads/cli-verifier-spike','GITHUB_REPOSITORY':'paintdrip/relayhush','GITHUB_EVENT_NAME':'push','GITHUB_RUN_ATTEMPT':'1'}
    need(platform=='win32' and all(env.get(k)==v for k,v in exact.items()),'HOST_SCOPE_REFUSED')

def allowed(url,api=False):
    p=urllib.parse.urlsplit(url);h=p.hostname or ''
    return p.scheme=='https' and p.port in (None,443) and p.username is None and p.password is None and not p.fragment and (h=='api.github.com' if api else (h in {'github.com','api.github.com'} or h.endswith('.githubusercontent.com') or h.endswith('.blob.core.windows.net')))
class Redirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,url):
        need(allowed(url),'UNAPPROVED_REDIRECT');return super().redirect_request(req,fp,code,msg,headers,url)

def retrieve(url,limit,deadline,api=False):
    need(allowed(url,api),'UNAPPROVED_URL');need(time.monotonic()<deadline,'GLOBAL_DEADLINE')
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),Redirect())
    headers={'User-Agent':'relayhush-cli-verifier-spike','Accept':'application/vnd.github+json' if api else 'application/octet-stream'}
    if api:headers['X-GitHub-Api-Version']='2026-03-10'
    try:
        req=urllib.request.Request(url,headers=headers)
        with opener.open(req,timeout=min(20,max(1,deadline-time.monotonic()))) as r:
            need(r.status==200,'UNEXPECTED_HTTP_STATUS');need(allowed(r.geturl()),'UNAPPROVED_RESPONSE_HOST');data=bytearray()
            while True:
                need(time.monotonic()<deadline,'DOWNLOAD_DEADLINE');chunk=r.read(min(65536,limit+1-len(data)))
                if not chunk:break
                data.extend(chunk);need(len(data)<=limit,'BODY_LIMIT')
            return bytes(data),r.headers.get('Link','')
    except urllib.error.HTTPError as e:raise SpikeError(f'HTTP_{e.code}') from None
    except (OSError,urllib.error.URLError):raise SpikeError('NETWORK_FAILURE') from None

def obtain_bundles(policy,digest,path,deadline):
    need(re.fullmatch(r'[0-9a-f]{64}',digest) is not None,'BAD_DIGEST')
    data,link=retrieve(f'https://api.github.com/repos/{policy.repo}/attestations/sha256:{digest}?per_page=100&predicate_type=provenance',BODY_LIMIT,deadline,True)
    need('rel="next"' not in link,'ATTESTATION_PAGINATION_UNSUPPORTED');rows=json.loads(data)['attestations'];need(isinstance(rows,list) and 0<len(rows)<=20,'ATTESTATION_COUNT')
    with path.open('x',encoding='utf-8') as f:
        total=0
        for row in rows:
            need(row.get('repository_id')==policy.repo_id,'BUNDLE_REPOSITORY_ID')
            raw,_=retrieve(row['bundle_url'],BODY_LIMIT,deadline);bundle=json.loads(raw);need(isinstance(bundle,dict) and {'dsseEnvelope','verificationMaterial'}<=bundle.keys(),'BUNDLE_SCHEMA')
            encoded=json.dumps(bundle,separators=(',',':'));total+=len(encoded);need(total<=OUT_LIMIT,'BUNDLE_AGGREGATE_LIMIT');f.write(encoded+'\n')
    print(f'BUNDLE_CANDIDATES {policy.repo} {len(rows)} (not verified)',flush=True)

def clean_env(env,root):
    # No inherited GitHub credentials, debug/proxy/cert/TUF overrides, user config or PATH.
    root.mkdir();d={k:env[k] for k in ('SystemRoot','WINDIR','SystemDrive','COMSPEC','PATHEXT') if k in env};sysroot=d.get('SystemRoot',r'C:\Windows')
    for sub in ('config','home','cache','tuf','appdata','localappdata','temp'):(root/sub).mkdir()
    d.update(PATH=str(pathlib.Path(sysroot)/'System32'),GH_HOST='github.com',GH_CONFIG_DIR=str(root/'config'),GH_PROMPT_DISABLED='1',GH_NO_UPDATE_NOTIFIER='1',GH_NO_EXTENSION_UPDATE_NOTIFIER='1',HOME=str(root/'home'),USERPROFILE=str(root/'home'),APPDATA=str(root/'appdata'),LOCALAPPDATA=str(root/'localappdata'),XDG_CACHE_HOME=str(root/'cache'),TUF_ROOT=str(root/'tuf'),TEMP=str(root/'temp'),TMP=str(root/'temp'))
    return d

def invoke(tool,args,env,root,label,deadline,seconds=75):
    need(time.monotonic()<deadline,'GLOBAL_DEADLINE');out=root/(label+'.stdout');err=root/(label+'.stderr');limit=min(seconds,deadline-time.monotonic());start=time.monotonic();child=None
    try:
        with out.open('xb') as stdout,err.open('xb') as stderr:
            child=subprocess.Popen([str(tool),*map(str,args)],cwd=root,env=env,stdin=subprocess.DEVNULL,stdout=stdout,stderr=stderr,creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if sys.platform=='win32' else 0)
            while child.poll() is None:
                need(time.monotonic()-start<limit,'PROCESS_DEADLINE_'+label);need(out.stat().st_size<=OUT_LIMIT and err.stat().st_size<=OUT_LIMIT,'PROCESS_OUTPUT_LIMIT');time.sleep(.2)
            code=child.returncode
        need(out.stat().st_size<=OUT_LIMIT and err.stat().st_size<=OUT_LIMIT,'PROCESS_OUTPUT_LIMIT');return code,out.read_bytes(),err.read_bytes()
    finally:
        if child is not None and child.poll() is None:
            if sys.platform=='win32':subprocess.run([str(pathlib.Path(env.get('SystemRoot',r'C:\Windows'))/'System32/taskkill.exe'),'/PID',str(child.pid),'/T','/F'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=10,check=False)
            else:child.kill()
            child.wait(timeout=10)

def flags(policy,bundle,trust,asset,identity=None,commit=None):
    return ['attestation','verify',asset,'--bundle',bundle,'--custom-trusted-root',trust,'--hostname','github.com','--repo',policy.repo,'--cert-identity',identity or policy.identity,'--source-ref',policy.ref,'--source-digest',commit or policy.commit,'--signer-digest',commit or policy.commit,'--cert-oidc-issuer','https://token.actions.githubusercontent.com','--predicate-type','https://slsa.dev/provenance/v1','--deny-self-hosted-runners','--format','json']

def verified_output(data,policy,digest):
    rows=json.loads(data);need(isinstance(rows,list),'VERIFY_JSON_SCHEMA')
    for row in rows:
        v=row.get('verificationResult',{});c=v.get('signature',{}).get('certificate',{});ts=v.get('verifiedTimestamps',[]);statement=v.get('statement',{})
        # Do not rely on user-controllable predicate metadata. Subject is cryptographically bound by gh.
        if (c.get('sourceRepositoryIdentifier')==str(policy.repo_id) and c.get('sourceRepositoryOwnerIdentifier')==str(policy.owner_id) and c.get('buildTrigger')==policy.event and c.get('runnerEnvironment')=='github-hosted' and c.get('sourceRepositoryVisibilityAtSigning')=='public' and any(t.get('type')=='Tlog' for t in ts) and statement.get('predicateType')=='https://slsa.dev/provenance/v1' and any(x.get('digest',{}).get('sha256')==digest for x in statement.get('subject',[]))):return True
    return False

def pinned_zip(raw):
    need(len(raw)==CLI_SIZE and sha(raw)==CLI_SHA,'CLI_ARCHIVE_PIN')
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        infos=z.infolist();need(len(infos)==2 and {x.filename for x in infos}=={'bin/gh.exe','LICENSE'},'CLI_ARCHIVE_MEMBERS')
        pins={'bin/gh.exe':(EXE_SIZE,EXE_SHA),'LICENSE':(LICENSE_SIZE,LICENSE_SHA)};out={}
        for item in infos:
            mode=(item.external_attr>>16)&0xffff;size,digest=pins[item.filename]
            need(not item.is_dir() and stat.S_IFMT(mode) in (0,stat.S_IFREG) and not(item.external_attr & 0x400) and not(item.flag_bits&1) and item.file_size==size,'CLI_ARCHIVE_TYPE_SIZE');data=z.read(item);need(sha(data)==digest,'CLI_MEMBER_PIN');out[item.filename]=data
    exe=out['bin/gh.exe'];off=struct.unpack_from('<I',exe,0x3c)[0];need(exe[:2]==b'MZ' and exe[off:off+4]==b'PE\x00\x00' and struct.unpack_from('<H',exe,off+4)[0]==0x8664 and struct.unpack_from('<H',exe,off+24)[0]==0x20b,'CLI_PE_ARCH');return out

def safe_diagnostic(stderr):
    # Strictly fixed labels. Never echo helper stderr, URL, token or certificate.
    raw=stderr.lower()
    if b'403' in raw:return 'HTTP_403'
    if b'429' in raw:return 'HTTP_429'
    if b'auth login' in raw or b'authentication required' in raw or b'not logged in' in raw:return 'AUTH_REQUIRED'
    if b'unknown flag' in raw or b'unknown command' in raw:return 'UNKNOWN_FLAG'
    if b'tuf' in raw or b'trusted root' in raw or b'trust root' in raw:return 'TUF_ROOT'
    if any(v in raw for v in (b'timeout',b'timed out',b'connection',b'network',b'dial tcp')):return 'NETWORK_TIMEOUT'
    if b'certificate' in raw or b'policy' in raw or b'provenance' in raw:return 'CERT_POLICY'
    return 'UNKNOWN'

def root_file(tool,env,root,label,deadline):
    code,out,err=invoke(tool,['attestation','trusted-root','--hostname','github.com'],env,root,label,deadline,90);need(code==0,'TRUST_ROOT_FAILED_'+label+'_'+safe_diagnostic(err));need(bool(out.strip()),'EMPTY_TRUST_ROOT')
    values=[json.loads(line) for line in out.splitlines() if line.strip()];need(values and all(isinstance(v,dict) for v in values),'TRUST_ROOT_SCHEMA');path=root/'trusted-root.jsonl';path.write_bytes(out);return path

def positive(tool,policy,asset,digest,bundle,trust,env,root,label,deadline):
    code,out,err=invoke(tool,flags(policy,bundle,trust,asset),env,root,label,deadline);need(code==0,'CRYPTO_VERIFY_FAILED_'+label+'_'+safe_diagnostic(err));need(verified_output(out,policy,digest),'CERT_SUBJECT_POLICY_FAILED_'+label);print('CRYPTO_VERIFIED '+label,flush=True)

def negative(tool,policy,asset,bundle,trust,env,root,label,deadline,identity=None,commit=None):
    code,_,_=invoke(tool,flags(policy,bundle,trust,asset,identity,commit),env,root,label,deadline);need(code!=0,'NEGATIVE_ACCEPTED_'+label);print('NEGATIVE_REJECTED '+label,flush=True)

def main():
    try:
        assert_scope(os.environ,sys.platform);deadline=time.monotonic()+GLOBAL
        preinstalled=pathlib.Path(shutil.which('gh') or '').resolve();need(preinstalled.is_file() and preinstalled.name.lower()=='gh.exe','TRUSTED_RUNNER_GH_MISSING')
        with tempfile.TemporaryDirectory(prefix='relayhush-cli-verifier-spike-') as name:
            root=pathlib.Path(name);runner=root/'runner';runenv=clean_env(os.environ,runner)
            code,version,_=invoke(preinstalled,['--version'],runenv,runner,'runner_version',deadline);need(code==0 and re.search(rb'^gh version [0-9]+\.[0-9]+\.[0-9]+',version) is not None,'RUNNER_GH_VERSION');print('TRUSTED_RUNNER_GH_FOUND',flush=True)
            raw,_=retrieve(f'https://github.com/cli/cli/releases/download/v2.108.0/{CLI_NAME}',CLI_SIZE,deadline);need(len(raw)==CLI_SIZE and sha(raw)==CLI_SHA,'CLI_ARCHIVE_PIN');asset=root/CLI_NAME;asset.write_bytes(raw)
            cli_bundle=root/'cli.bundles.jsonl';obtain_bundles(CLI,CLI_SHA,cli_bundle,deadline);trust=root_file(preinstalled,runenv,runner,'runner_trust_root',deadline);positive(preinstalled,CLI,asset,CLI_SHA,cli_bundle,trust,runenv,runner,'upstream_cli_zip',deadline)
            # Extraction and execution occur only after independent upstream verification succeeds.
            entries=pinned_zip(raw);helper=root/'helper';helperenv=clean_env(os.environ,helper);(helper/'LICENSE').write_bytes(entries['LICENSE']);exe=helper/'gh.exe';exe.write_bytes(entries['bin/gh.exe']);need(exe.stat().st_size==EXE_SIZE and file_sha(exe)==EXE_SHA,'EXE_RECHECK')
            code,version,_=invoke(exe,['--version'],helperenv,helper,'helper_version',deadline);need(code==0 and re.search(rb'^gh version 2\.108\.0\b',version) is not None,'HELPER_VERSION');print('PINNED_GH_EXECUTED_NO_TOKENS_VERSION_2.108.0',flush=True)
            app_trust=root_file(exe,helperenv,helper,'helper_trust_root',deadline)
            content,_=retrieve(f'https://github.com/paintdrip/relayhush/releases/download/v0.1.0-alpha.2/{TEXT_NAME}',TEXT_SIZE,deadline);need(len(content)==TEXT_SIZE and sha(content)==TEXT_SHA,'APP_ARCHIVE_PIN');app=root/TEXT_NAME;app.write_bytes(content)
            app_bundle=root/'app.bundles.jsonl';obtain_bundles(APP,TEXT_SHA,app_bundle,deadline);need(file_sha(exe)==EXE_SHA,'EXE_RECHECK');positive(exe,APP,app,TEXT_SHA,app_bundle,app_trust,helperenv,helper,'relayhush_alpha2_tokenless',deadline)
            bad=root/'tampered.zip';tampered=bytearray(content);tampered[-1]^=1;bad.write_bytes(tampered);need(sha(tampered)!=TEXT_SHA,'TAMPER_CONTROL_INVALID')
            negative(exe,APP,bad,app_bundle,app_trust,helperenv,helper,'wrong_subject_digest',deadline)
            negative(exe,APP,app,app_bundle,app_trust,helperenv,helper,'wrong_workflow',deadline,identity='https://github.com/paintdrip/relayhush/.github/workflows/not-ci.yml@refs/heads/main')
            negative(exe,APP,app,app_bundle,app_trust,helperenv,helper,'wrong_commit',deadline,commit='0'*40)
            # Reconfirm positive after negative controls; transient failure cannot be mislabeled as success.
            positive(exe,APP,app,TEXT_SHA,app_bundle,app_trust,helperenv,helper,'relayhush_alpha2_recheck',deadline)
        print('CLI_VERIFIER_SPIKE_PASS: actual upstream and Relayhush crypto verification; 3 negative controls; temp cleanup; no install or app execution',flush=True);return 0
    except (SpikeError,ValueError,KeyError,OSError,zipfile.BadZipFile,struct.error,subprocess.SubprocessError,TypeError) as e:
        print('CLI_VERIFIER_SPIKE_FAIL '+(str(e) if isinstance(e,SpikeError) else type(e).__name__),flush=True);return 1
if __name__=='__main__':raise SystemExit(main())
