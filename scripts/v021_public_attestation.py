"""Credentialless, bounded public GitHub attestation transport for v0.2.1.

GH CLI (its embedded trusted TUF root and established Sigstore verification)
remains the cryptographic authority. This module cannot sign, export, or
approve anything, and does not implement its own signature/codec algorithm.
"""
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import build_opener, ProxyHandler, Request
from urllib.error import URLError, HTTPError

import final_native_review_rendezvous as r
import staged_bridge as bridge

MAX_REPLY=2*1024*1024
MAX_BUNDLE=2*1024*1024
MAX_COMPRESSED=1024*1024
MAX_ENTRIES=20
PUBLIC_ROOT_MEDIA='application/vnd.dev.sigstore.trustedroot+json;version=0.1'
PUBLIC_REKOR={'https://rekor.sigstore.dev','https://log2025-1.rekor.sigstore.dev'}
PUBLIC_FULCIO='https://fulcio.sigstore.dev'
SNAP='snap-1.1.1';SNAP_SHA='1b6b67fb9a61334225b5b790716f609cd58395f895b3fe8b328786812a40bc3b'
SECRET_ENV={'GH_TOKEN','GITHUB_TOKEN','GH_ENTERPRISE_TOKEN','GITHUB_ENTERPRISE_TOKEN','ACTIONS_ID_TOKEN_REQUEST_TOKEN','ACTIONS_ID_TOKEN_REQUEST_URL'}
# No wildcard Azure account. The exact GitHub production attestation container
# is distinct from release/action artifact storage; changes fail closed.
BLOB_HOST='tmaproduction.blob.core.windows.net'
GH_PIN={'size':42445624,'sha256':'0f91a3524706cd8dd4842ba269d972952683e5380dbf73c86330195e7a6e8cab'}
GH_VERSION=b'gh version 2.108.0 '

# Only a small use of the already locked and independently reviewed original
# snap crate. No product dependency or compiler-artifact modification.
DECODER=r'''use std::io::{self, Read, Write};
fn main() -> Result<(), Box<dyn std::error::Error>> {
    const INPUT: u64 = 1024 * 1024;
    const OUTPUT: usize = 2 * 1024 * 1024;
    let mut compressed = Vec::new();
    io::stdin().take(INPUT + 1).read_to_end(&mut compressed)?;
    if compressed.is_empty() || compressed.len() as u64 > INPUT { return Err("input limit".into()); }
    let size = snap::raw::decompress_len(&compressed)?;
    if size == 0 || size > OUTPUT { return Err("output limit".into()); }
    let output = snap::raw::Decoder::new().decompress_vec(&compressed)?;
    if output.len() != size { return Err("size mismatch".into()); }
    io::stdout().write_all(&output)?;
    Ok(())
}'''


def require(c,code):r.require(c,code)


def credentialless(env):
    require(not any(k.upper() in SECRET_ENV and value for k,value in env.items()),'V021_ATTESTATION_CREDENTIALS_REFUSED')


def child_env(base,temporary):
    credentialless(base)
    env=r.builder.clean_env(base)
    for key in list(env):
        name=key.upper()
        if name.startswith(('GH_','GITHUB_TOKEN','GITHUB_ENTERPRISE_TOKEN','SIGSTORE_','TUF_','CARGO_','RUSTC_','LK_')) or name in ('RUSTC','RUSTUP_TOOLCHAIN','SSL_CERT_FILE','SSL_CERT_DIR','CURL_CA_BUNDLE','REQUESTS_CA_BUNDLE','GIT_SSL_NO_VERIFY','GIT_SSL_CAINFO'):
            env.pop(key,None)
    # Credential/config/cache isolation only for the public verifier. Never
    # create a GitHub login, reuse saved hosts/config, or accept a custom root.
    env.update(GH_CONFIG_DIR=str(temporary/'gh-config'),GH_HOST='github.com',
               GH_PROMPT_DISABLED='1',GH_NO_UPDATE_NOTIFIER='1',GH_NO_EXTENSION_UPDATE_NOTIFIER='1',
               XDG_CACHE_HOME=str(temporary/'cache'),APPDATA=str(temporary/'appdata'),LOCALAPPDATA=str(temporary/'localappdata'))
    return env


def bundle_url(value):
    require(isinstance(value,str) and 0<len(value)<=4096 and value.isascii() and all(32<ord(c)<127 for c in value),'V021_ATTESTATION_BLOB_URL')
    try:p=urlsplit(value)
    except ValueError:raise r.RendezvousError('V021_ATTESTATION_BLOB_URL') from None
    require(p.scheme=='https' and p.netloc==BLOB_HOST and not p.fragment and
            re.fullmatch('/attestations/'+r.REPO_ID+r'/\d{4}/\d{2}/\d{2}/[1-9]\d{0,19}\.json\.sn',p.path),'V021_ATTESTATION_BLOB_SCOPE')
    try:fields=parse_qs(p.query,strict_parsing=True,keep_blank_values=True,max_num_fields=16)
    except ValueError:raise r.RendezvousError('V021_ATTESTATION_BLOB_READ_ONLY_SCOPE') from None
    allowed={'se','sig','ske','skoid','sks','skt','sktid','skv','sp','spr','sr','st','sv'}
    require(set(fields)<=allowed and {'se','sig','sp','spr','sr','st','sv'}<=set(fields) and all(len(v)==1 and 0<len(v[0])<=300 for v in fields.values()) and fields['sp']==['r'] and fields['spr']==['https'] and fields['sr']==['b'],'V021_ATTESTATION_BLOB_READ_ONLY_SCOPE')
    return value


def fetch(url,maximum,*,api=False):
    # These are the only two callers and transport locations. No redirect,
    # proxy or Authorization header; the short-lived public GET URL is never
    # stored or printed. Errors are fixed labels, not raw HTTP exceptions.
    if api:
        require(re.fullmatch(r'https://api\.github\.com/repos/'+r.REPO+r'/attestations/sha256:[0-9a-f]{64}\?per_page=20&predicate_type=provenance',url),'V021_ATTESTATION_API_SCOPE')
    else:bundle_url(url)
    headers={'User-Agent':'relayhush-v021-public-review-readonly','Accept':'application/vnd.github+json' if api else 'application/octet-stream','Accept-Encoding':'identity'}
    if api:headers['X-GitHub-Api-Version']='2026-03-10'
    try:
        with build_opener(ProxyHandler({}),r.NoRedirect()).open(Request(url,headers=headers),timeout=20) as res:
            require(res.status==200 and res.geturl()==url and res.headers.get('Content-Encoding','identity')=='identity','V021_ATTESTATION_READ_RESPONSE')
            mime=res.headers.get('Content-Type','').split(';',1)[0].strip()
            require(mime in ('application/json','application/vnd.github+json') if api else mime=='application/x-snappy','V021_ATTESTATION_RESPONSE_MEDIA')
            if api:require(not res.headers.get('Link'),'V021_ATTESTATION_BUNDLE_PAGE_LIMIT')
            size=res.headers.get('Content-Length')
            if size is not None:require(size.isdecimal() and int(size)<=maximum,'V021_ATTESTATION_READ_LIMIT')
            data=res.read(maximum+1)
            require(0<len(data)<=maximum and (size is None or int(size)==len(data)),'V021_ATTESTATION_READ_LIMIT')
            return data
    except (HTTPError,URLError,OSError,TimeoutError):
        raise r.RendezvousError('V021_ATTESTATION_PUBLIC_READ_FAILED') from None


def decode_json(raw):
    try:return json.loads(raw.decode('utf-8'),object_pairs_hook=r.duplicate_free)
    except (ValueError,UnicodeError,TypeError):raise r.RendezvousError('V021_ATTESTATION_PUBLIC_JSON_INVALID') from None


def bundle_rows(raw):
    value=decode_json(raw);require(isinstance(value,dict) and set(value)=={'attestations'},'V021_ATTESTATION_PUBLIC_RESPONSE_SCHEMA')
    rows=value['attestations'];require(isinstance(rows,list) and 0<len(rows)<=MAX_ENTRIES,'V021_ATTESTATION_PUBLIC_BUNDLE_COUNT')
    for row in rows:
        require(isinstance(row,dict) and type(row.get('repository_id')) is int and str(row['repository_id'])==r.REPO_ID and set(row)<={'repository_id','bundle','bundle_url','initiator','id'},'V021_ATTESTATION_PUBLIC_REPOSITORY_SCOPE')
        require(isinstance(row.get('bundle'),dict) or isinstance(row.get('bundle_url'),str),'V021_ATTESTATION_PUBLIC_BUNDLE_MISSING')
    return rows


def public_root(raw):
    require(0<len(raw)<=MAX_REPLY,'V021_ATTESTATION_TRUSTED_ROOT_LIMIT')
    lines=raw.splitlines();require(1<=len(lines)<=2,'V021_ATTESTATION_TRUSTED_ROOT_FORMAT')
    roots=[decode_json(line) for line in lines]
    public=[]
    for root in roots:
        require(isinstance(root,dict) and root.get('mediaType')==PUBLIC_ROOT_MEDIA,'V021_ATTESTATION_TRUSTED_ROOT_FORMAT')
        urls={x.get('baseUrl') for x in root.get('tlogs',[])};cas={x.get('uri') for x in root.get('certificateAuthorities',[])}
        if urls and urls<=PUBLIC_REKOR and cas=={PUBLIC_FULCIO}:public.append(root)
    require(len(public)==1,'V021_ATTESTATION_EXACT_PUBLIC_TRUST_ROOT')
    return r.json_bytes(public[0])


def safe_bundle(row):
    require(isinstance(row,dict) and isinstance(row.get('mediaType'),str) and re.fullmatch(r'application/vnd\.dev\.sigstore\.bundle(?:\+json;version=0\.[123]|\.v0\.[123]\+json)',row['mediaType']) and isinstance(row.get('verificationMaterial'),dict) and isinstance(row.get('dsseEnvelope'),dict),'V021_ATTESTATION_SIGSTORE_BUNDLE_SHAPE')
    raw=r.json_bytes(row);require(len(raw)<=MAX_BUNDLE,'V021_ATTESTATION_BUNDLE_LIMIT');return raw


def pinned_snap_archive(cache):
    candidates=[d/(SNAP+'.crate') for d in cache.iterdir() if d.is_dir() and (d/(SNAP+'.crate')).is_file()]
    require(len(candidates)==1,'V021_ATTESTATION_PINNED_SNAP_ARCHIVE_REQUIRED')
    archive=r.regular(candidates[0]);require(archive.stat().st_size<=MAX_COMPRESSED and r.sha(archive)==SNAP_SHA,'V021_ATTESTATION_PINNED_SNAP_ARCHIVE_CHANGED')
    return archive


def build_decoder(cache,temporary,env,target):
    archive=pinned_snap_archive(cache)
    project=temporary/'decoder';project.mkdir();source=project/'source';source.mkdir()
    for name,raw in bridge.archive_bytes(archive,SNAP,SNAP_SHA).items():
        destination=source/Path(bridge.relative(name).as_posix());destination.parent.mkdir(parents=True,exist_ok=True)
        with destination.open('xb') as f:f.write(raw)
    (project/'Cargo.toml').write_text('[package]\nname="v021-attestation-decoder"\nversion="0.0.0"\nedition="2021"\n[workspace]\nexclude=["source"]\n[dependencies]\nsnap={path="source",version="=1.1.1"}\n',encoding='utf-8')
    (project/'Cargo.lock').write_text('version = 4\n\n[[package]]\nname = "snap"\nversion = "1.1.1"\n\n[[package]]\nname = "v021-attestation-decoder"\nversion = "0.0.0"\ndependencies = ["snap"]\n',encoding='utf-8')
    (project/'src').mkdir();(project/'src/main.rs').write_text(DECODER,encoding='utf-8')
    # New empty Cargo home and target; offline, no registry download/config and
    # no product build outputs. Exact source was rehashed before extraction.
    cargo_home=project/'cargo-home';cargo_home.mkdir();target_dir=project/'build'
    require(not any((parent/'.cargo'/name).exists() for parent in (project,*project.parents) for name in ('config','config.toml')),'V021_ATTESTATION_DECODER_CARGO_CONFIG_REFUSED')
    build_env=dict(env,CARGO_HOME=str(cargo_home),CARGO_NET_OFFLINE='true',CARGO_TARGET_DIR=str(target_dir),RUSTUP_TOOLCHAIN=r.builder.RUST)
    compiler=subprocess.run(['rustc','-Vv'],cwd=project,env=build_env,capture_output=True,timeout=30)
    require(compiler.returncode==0 and ('commit-hash: '+r.builder.RUST_COMMIT).encode() in compiler.stdout.splitlines() and ('host: '+target).encode() in compiler.stdout.splitlines() and ('release: '+r.builder.RUST).encode() in compiler.stdout.splitlines(),'V021_ATTESTATION_DECODER_COMPILER_PIN')
    result=subprocess.run(['cargo','build','--release','--offline','--locked','--target',target],cwd=project,env=build_env,capture_output=True,timeout=120)
    require(result.returncode==0,'V021_ATTESTATION_DECODER_BUILD_FAILED')
    return r.regular(target_dir/target/'release'/('v021-attestation-decoder.exe' if target.endswith('windows-msvc') else 'v021-attestation-decoder'))


def decode_blob(exe,raw,env):
    require(0<len(raw)<=MAX_COMPRESSED,'V021_ATTESTATION_COMPRESSED_LIMIT')
    result=subprocess.run([str(exe)],input=raw,env=env,capture_output=True,timeout=15)
    require(result.returncode==0 and 0<len(result.stdout)<=MAX_BUNDLE,'V021_ATTESTATION_SNAPPY_DECODE_REFUSED')
    return decode_json(result.stdout)


def gh_environment(temporary):
    # Match the existing pinned release verifier's minimal Windows process
    # environment, but never include its optional job token.
    essential={'SYSTEMROOT','WINDIR','SYSTEMDRIVE','COMSPEC'}
    env={k:v for k,v in os.environ.items() if k.upper() in essential}
    systemroot=next((v for k,v in env.items() if k.upper()=='SYSTEMROOT'),'')
    env.update(GH_CONFIG_DIR=str(temporary/'gh-config'),GH_HOST='github.com',GH_PROMPT_DISABLED='1',GH_NO_UPDATE_NOTIFIER='1',GH_NO_EXTENSION_UPDATE_NOTIFIER='1',NO_COLOR='1',TEMP=str(temporary),TMP=str(temporary),LOCALAPPDATA=str(temporary/'localappdata'),APPDATA=str(temporary/'appdata'),USERPROFILE=str(temporary),HOME=str(temporary),XDG_CACHE_HOME=str(temporary/'cache'),XDG_CONFIG_HOME=str(temporary/'gh-config'),PATH=str(Path(systemroot)/'System32') if systemroot else '')
    return env


def run_gh(exe,args,temporary,env):
    with tempfile.TemporaryFile(dir=temporary) as output:
        result=subprocess.run([str(exe),*args],cwd=temporary,env=env,stdin=subprocess.DEVNULL,stdout=output,stderr=subprocess.DEVNULL,timeout=90)
        output.seek(0,os.SEEK_END);size=output.tell()
        require(result.returncode==0 and 0<size<=MAX_REPLY,'V021_ATTESTATION_PINNED_GH_COMMAND_FAILED')
        output.seek(0);return output.read(MAX_REPLY+1)
