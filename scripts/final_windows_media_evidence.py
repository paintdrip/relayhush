#!/usr/bin/env python3
"""Same-held-PE final Windows contained media acceptance; no host RTC or upload."""
import hashlib
import json
import math
import os
from pathlib import Path, PureWindowsPath
import re
import shutil
import stat
import subprocess
import sys
import time
from urllib.parse import urlparse
from urllib.request import build_opener, ProxyHandler, HTTPRedirectHandler, Request
import zipfile

REPO = 'paintdrip/relayhush'
FINAL_REF = 'refs/heads/media-native-rights-final-20261231-r4'
SFU_URL = 'https://github.com/livekit/livekit/releases/download/v1.14.1/livekit_1.14.1_windows_amd64.zip'
SFU_SHA = 'e97e314cde8907ed0a99aebca43f569f9e1ddb0a04e995c37bd04c4acf202734'
SFU_ZIP_BYTES = 21302160
IMAGE_MANIFEST = 'sha256:0258e144bdbd9cb969434d8e8f6ea602baec6eb57bef2aa05bb60edf1548fcb0'
IMAGE_CONFIG = 'sha256:bd33e715113e22c112ed909930a3f973389973e1a5427e918f50889598cb3d05'
PASS = 'EXACT_WINDOWS_DESKTOP_TWO_PROCESS_AUTH_OPUS_VP8_REVOKE_PASS'
RUNTIME_KEYS = ('actual-opus-audio-duplex','actual-vp8-screen-evidence','privacy-revocation')
HEX = re.compile(r'[0-9a-f]{64}')
ROLE_KEYS = {'role','actual_server_lease','device_free','local_ice_dtls','opus_sent_packets',
             'opus_received_packets','vp8_sent_packets','vp8_received_packets','decoded_audio_amplitude',
             'decoded_changing_screen','revoked_local_source_blocked','remote_revoke_silent'}
EVIDENCE_KEYS = {'schema','desktop_sha256','server_sha256','livekit_sha256','image_manifest_sha256',
                 'image_config_sha256','image_family','no_uplink','unprivileged','exact_loader_pass','roles'}

class MediaEvidenceError(Exception):
    pass

def media_failure_facts(stdout, stderr):
    """Keep arbitrary child output on the runner, even on a failed join."""
    known = {
        'COMPARTMENT_LOOPBACK_DATAGRAM_AND_STREAM_PASS',
        'COMPARTMENT_ID_NOT_DISTINCT_NO_MEDIA_STARTED',
        'EXACT_DESKTOP_CONTAINER_LOADER_AND_VOICE_FEATURE_PASS', PASS,
    }
    known.update('EXACT_DESKTOP_ISOLATED_MEDIA_BLOCKED '+code for code in (
        'ACCOUNT_SCOPE API_BUSY API_QUEUE API_REJECTED API_STALE API_TIMEOUT AUTHENTICATED_ROSTER '
        'CLOSE DEVICE_BOUNDARY EVIDENCE_WRITE EXPLICIT_FIXTURE_REQUIRED FIXTURE_INVALID FIXTURE_MISSING '
        'FIXTURE_READ LEASE LEASE_CLOSE LEASE_NOT_REVOKED LOCAL_REVOKE MARKER_TIMEOUT MARKER_WRITE '
        'MEDIA_GRANT MIC_PERMIT MIC_PUBLISH MIC_PUSH NONLOCAL_ENDPOINT NO_UPLINK_PROOF_REQUIRED '
        'REAL_DECODE_OR_RTP_TIMEOUT REMOTE_MIC REMOTE_REVOKE_NOT_SILENT REVOKED_SOURCE_ACCEPTED '
        'RUNTIME SCREEN_GEOMETRY SCREEN_GEOMETRY_DECODE SCREEN_PUBLISH SCREEN_PUSH SCREEN_SUBSCRIBE '
        'SFU_CONNECT').split())
    with regular(stdout).open('rb') as stream:
        stream.seek(max(0, stdout.stat().st_size-65536))
        lines=stream.read(65536).decode('utf-8-sig',errors='replace').splitlines()
    markers=[line for line in lines if line in known or re.fullmatch(
        r'RH_CONTAINER_EXIT role=(?:server|sfu) code=-?[0-9]{1,10}|'
        r'RH_CONTAINER_FAILURE line=[0-9]{1,4}|RH_CONTAINER_EXIT attach=-?[0-9]{1,10} inspect=-?[0-9]{1,10} status=-?[0-9]{1,10}|'
        r'EXACT_DESKTOP_CONTAINER_LOADER_(?:BLOCKED exit|WIN32_ERROR code)=-?[0-9]{1,10}',line)]
    return {'markers':markers[-16:],'stdout_sha256':sha(stdout),'stderr_sha256':sha(stderr)}

def require(condition, label):
    if not condition: raise MediaEvidenceError(label)

def regular(path):
    path = Path(path)
    require(path.is_file() and not path.is_symlink() and not getattr(path,'is_junction',lambda:False)()
            and path.resolve() == path, 'EXACT_MEDIA_REGULAR_FILE_REQUIRED')
    return path

def sha(path):
    with regular(path).open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()

def held_hash(declared, path):
    pin = declared[path.name]
    require(set(pin) == {'sha256','size'} and HEX.fullmatch(pin['sha256']) and
            path.stat().st_size == pin['size'] and sha(path) == pin['sha256'],
            'EXACT_MEDIA_HELD_BINARY_MISMATCH')
    return pin['sha256']

def validate_evidence(row, desktop_sha, server_sha, livekit_sha):
    require(type(row) is dict and set(row) == EVIDENCE_KEYS and type(row['schema']) is int
            and row['schema'] == 1, 'EXACT_MEDIA_EVIDENCE_SCHEMA')
    require(row['desktop_sha256']==desktop_sha and row['server_sha256']==server_sha and
            row['livekit_sha256']==livekit_sha and
            all(HEX.fullmatch(v) for v in (desktop_sha,server_sha,livekit_sha)),
            'EXACT_MEDIA_RECORDED_HASH_MISMATCH')
    require(row['image_family']=='server-full' and row['image_manifest_sha256']==IMAGE_MANIFEST and
            row['image_config_sha256']==IMAGE_CONFIG and
            all(row[key] is True for key in ('no_uplink','unprivileged','exact_loader_pass')),
            'EXACT_MEDIA_CONTAINMENT_OR_LOADER_UNPROVED')
    roles=row['roles']
    require(type(roles) is list and len(roles)==2, 'EXACT_MEDIA_ROLE_COUNT')
    for role, result in zip(('a','b'),roles):
        require(type(result) is dict and set(result)==ROLE_KEYS and result['role']==role,
                'EXACT_MEDIA_ROLE_SCHEMA')
        require(all(result[key] is True for key in ('actual_server_lease','device_free','local_ice_dtls',
                                                     'revoked_local_source_blocked')),
                'EXACT_MEDIA_AUTH_CODEC_OR_REVOKE_PRECONDITION')
        require(all(type(result[k]) is bool for k in ('decoded_changing_screen','remote_revoke_silent')),
                'EXACT_MEDIA_ROLE_BOOLEAN')
        require(all(type(result[k]) is int and 0 <= result[k] <= 10_000_000 for k in
                    ('opus_sent_packets','opus_received_packets','vp8_sent_packets','vp8_received_packets')),
                'EXACT_MEDIA_ACTUAL_PACKET_COUNTS')
        amp=result['decoded_audio_amplitude']
        require(type(amp) in (float,int) and math.isfinite(amp) and 40 < amp <= 65536 and
                result['opus_sent_packets']>0 and result['opus_received_packets']>0,
                'EXACT_MEDIA_DUPLEX_DECODE_UNPROVED')
    require(roles[0]['vp8_sent_packets']>0 and roles[1]['vp8_received_packets']>0
            and roles[1]['decoded_changing_screen'] is True and roles[1]['remote_revoke_silent'] is True,
            'EXACT_MEDIA_VP8_OR_REMOTE_REVOKE_UNPROVED')
    return roles

class OfficialRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        parsed=urlparse(newurl)
        require(parsed.scheme=='https' and parsed.hostname in
                {'github.com','release-assets.githubusercontent.com','objects.githubusercontent.com'}
                and not parsed.username and not parsed.password, 'EXACT_MEDIA_SFU_REDIRECT_REFUSED')
        return super().redirect_request(req, fp, code, msg, headers,newurl)

def fetch_sfu(directory, deadline):
    archive=directory/'livekit-official.zip'
    exe=directory/'livekit-server.exe'
    opener=build_opener(ProxyHandler({}),OfficialRedirect())
    with opener.open(Request(SFU_URL,headers={'User-Agent':'relayhush-private-candidate-lab'}),timeout=30) as inp, archive.open('xb') as out:
        count=0
        while chunk:=inp.read(1<<20):
            count+=len(chunk)
            require(count<=SFU_ZIP_BYTES and time.monotonic()<deadline,'EXACT_MEDIA_SFU_ARCHIVE_LIMIT')
            out.write(chunk)
    require(count==SFU_ZIP_BYTES and sha(archive)==SFU_SHA,'EXACT_MEDIA_SFU_ARCHIVE_DIGEST')
    with zipfile.ZipFile(archive) as z:
        matches=[i for i in z.infolist() if i.filename=='livekit-server.exe']
        require(len(matches)==1,'EXACT_MEDIA_SFU_EXE_AMBIGUOUS')
        member=matches[0]
        require(not member.is_dir() and not stat.S_ISLNK(member.external_attr>>16)
                and 0 < member.file_size <= 150*1024*1024, 'EXACT_MEDIA_SFU_EXE_MEMBER')
        with z.open(member) as inp, exe.open('xb') as out:
            shutil.copyfileobj(inp,out,length=1<<20)
        require(exe.stat().st_size==member.file_size,'EXACT_MEDIA_SFU_EXE_SIZE')
    return exe,sha(exe)

def windows_powershell_env(base):
    # Never inherit PS7, machine/user third-party or arbitrary module paths.
    # The ordinary reset-only child also failed; this child needs only its fixed
    # Windows PowerShell 5.1 system manifests, explicitly imported in source.
    roots=[value for key,value in base.items() if key.upper()=='SYSTEMROOT']
    require(len(roots)==1 and PureWindowsPath(roots[0]).is_absolute(),'EXACT_WINDOWS_POWERSHELL_SYSTEMROOT')
    result={key:value for key,value in base.items() if key.upper()!='PSMODULEPATH'}
    result['PSModulePath']=str(PureWindowsPath(roots[0])/'System32/WindowsPowerShell/v1.0/Modules')
    return result


def windows_powershell(env):
    roots=[value for key,value in env.items() if key.upper()=='SYSTEMROOT']
    require(len(roots)==1,'EXACT_WINDOWS_POWERSHELL_SYSTEMROOT')
    path=Path(roots[0])/'System32/WindowsPowerShell/v1.0/powershell.exe'
    return regular(path.resolve())


def cleanup_owned_container(env):
    # A timeout may terminate PowerShell before its own finally. Only remove
    # exact, private, per-run leftover containers; never global prune/host work.
    run_id=env.get('GITHUB_RUN_ID','')
    if not re.fullmatch(r'[1-9][0-9]{0,20}',run_id): return
    prefix='rh-compartment-'+run_id+'-'
    result=subprocess.run(['docker','ps','-a','--no-trunc','--format','{{.ID}}|{{.Names}}'],
                          capture_output=True,env=env,timeout=15,check=True)
    for line in result.stdout.decode('utf-8',errors='strict').splitlines():
        ident,sep,name=line.partition('|')
        if not sep or not re.fullmatch(r'[a-f0-9]{64}',ident) or not re.fullmatch(re.escape(prefix)+r'[a-f0-9]{8}',name):continue
        row=json.loads(subprocess.run(['docker','inspect',ident],capture_output=True,env=env,timeout=15,check=True).stdout)[0]
        cfg=row['HostConfig']
        require(row['Id']==ident and row['Name']=='/'+name and row['Image']==IMAGE_CONFIG and
                row['Config']['User']=='ContainerUser' and cfg['NetworkMode']=='none' and
                not cfg.get('Binds') and not row.get('Mounts') and not cfg.get('PortBindings'),
                'EXACT_MEDIA_ORPHAN_SCOPE_REFUSED')
        subprocess.run(['docker','container','rm','--force',ident],stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL,env=env,timeout=30,check=True)

def run_exact_contained_media(project,root,desktop,server,pins,end):
    """Call only after final compiler-artifact identity checks; return three check rows."""
    return _run_contained_media(project,root,desktop,server,pins,end,ordinary=False)


def run_ordinary_stock_contained_media(project,root,desktop,server,pins,end):
    # Separate explicitly scoped internal PR witness. Never an exact final
    # result, never package admission, never an exported stock binary.
    import final_evidence_preflight as prereq
    require(prereq.ordinary_checkout()==Path(project).resolve(),'ORDINARY_CONTAINED_CHECKOUT')
    require(Path(root).resolve().is_relative_to(Path(os.environ['RUNNER_TEMP']).resolve()),'ORDINARY_CONTAINED_PRIVATE_ROOT')
    return _run_contained_media(project,root,desktop,server,pins,end,ordinary=True)


def _run_contained_media(project,root,desktop,server,pins,end,*,ordinary):
    # Historical exact .0 route retains its original FINAL_REF guard.
    if not ordinary:
        try:require(sys.platform=='win32' and all(os.environ.get(k)==v for k,v in
                     {'GITHUB_ACTIONS':'true','GITHUB_REPOSITORY':REPO,'GITHUB_REF':FINAL_REF,
                      'RUNNER_ENVIRONMENT':'github-hosted','RUNNER_OS':'Windows','GITHUB_RUN_ATTEMPT':'1',
                      'GITHUB_EVENT_NAME':'push'}.items()),'EXACT_MEDIA_FINAL_HOST_SCOPE')
        except MediaEvidenceError:
            print('RH_MEDIA_BLOCKED phase=inputs',flush=True)
            return {key:{'status':'failed','evidence':'same-byte Windows contained media gate failed; private log retained where available'} for key in RUNTIME_KEYS}
    return _run_contained_media_worker(project,root,desktop,server,pins,end,ordinary=ordinary)

def _run_contained_media_worker(project,root,desktop,server,pins,end,*,ordinary):
    import build_noffmpeg_windows as builder
    failure={key:{'status':'failed','evidence':'same-byte Windows contained media gate failed; private log retained where available'} for key in RUNTIME_KEYS}
    private=None
    created=False
    env=builder.clean_env(os.environ)
    env=windows_powershell_env({k:v for k,v in env.items() if not k.upper().startswith('RELAYHUSH_')})
    phase='inputs'
    try:
        project=Path(project).resolve();root=Path(root).resolve()
        desktop=regular(desktop);server=regular(server)
        require(desktop.name=='relayhush-desktop.exe' and server.name=='relayhush-server.exe'
                and desktop.is_relative_to(root) and server.is_relative_to(root),'EXACT_MEDIA_HELD_BINARIES_SCOPE')
        dsha=held_hash(pins,desktop);ssha=held_hash(pins,server)
        script=regular(project/'scripts/run_windows_contained_transport.ps1')
        regular(project/'scripts/windows_ps51_system_modules.ps1')
        source=script.read_text(encoding='utf-8-sig')
        require(all(marker in source for marker in ('ExpectedDesktopSha256','ExpectedServerSha256',
                'ExpectedLiveKitSha256','EvidencePath','server-full',IMAGE_MANIFEST,IMAGE_CONFIG,PASS)),
                'EXACT_MEDIA_SCRIPT_CONTRACT')
        phase='budget'
        require(end-time.monotonic()>=10*60,'EXACT_MEDIA_REMAINING_BUDGET')
        phase='sfu'
        private=root/'private-final-windows-sfu';private.mkdir();created=True
        sfuexe,lksha=fetch_sfu(private,min(end,time.monotonic()+120))
        phase='child'
        out=root/'evidence'/'final-windows-contained-media.json'
        require(not out.exists(),'EXACT_MEDIA_FRESH_EVIDENCE_PATH')
        runner=builder.Runner(root,Path(os.environ['RUNNER_TEMP']).resolve(),env);runner.end=end
        argv=[windows_powershell(env),'-NoProfile','-NonInteractive','-File',script,
              '-DesktopExe',desktop,'-ServerExe',server,'-LiveKitExe',sfuexe,
              '-ExpectedDesktopSha256',dsha,'-ExpectedServerSha256',ssha,
              '-ExpectedLiveKitSha256',lksha,'-ImageFamily','server-full','-EvidencePath',out]
        if ordinary:argv+=['-OrdinaryStockDiagnostic']
        log=runner.run('final_windows_contained_media',argv,cwd=project,seconds=min(17*60,end-time.monotonic()))
        phase='pass-marker'
        require(regular(log).read_text(encoding='utf-8-sig').splitlines().count(PASS)==1,
                'EXACT_MEDIA_FIXED_PASS_MARKER_MISSING')
        phase='roles'
        require(regular(out).stat().st_size<=16384,'EXACT_MEDIA_EVIDENCE_SIZE')
        roles=validate_evidence(json.loads(out.read_text(encoding='utf-8-sig')),dsha,ssha,lksha)
        phase='postcheck'
        require(held_hash(pins,desktop)==dsha and held_hash(pins,server)==ssha and sha(sfuexe)==lksha,
                'EXACT_MEDIA_HELD_HASH_POSTCHECK')
        evidence_sha=sha(out);log_sha=sha(log)
        common='same held Windows PE; pinned full no-uplink ContainerUser; actual two production clients and server leases; evidence SHA-256 '+evidence_sha+'; log SHA-256 '+log_sha
        return {
            'actual-opus-audio-duplex':{'status':'passed','evidence':common+'; correlated Opus packets and separately decoded remote spectra in both directions'},
            'actual-vp8-screen-evidence':{'status':'passed','evidence':common+'; actual VP8 packets and both changing decoded remote screen colors'},
            'privacy-revocation':{'status':'passed','evidence':common+'; lease rejected after leave, stale sources rejected and remote audio/screen quiet after drain'},
        }
    except (MediaEvidenceError,builder.BuildError,OSError,ValueError,TypeError,KeyError,subprocess.SubprocessError,zipfile.BadZipFile):
        print('RH_MEDIA_BLOCKED phase='+phase,flush=True)
        return failure
    finally:
        if created and private is not None and private.is_dir():
            try:cleanup_owned_container(env)
            finally:shutil.rmtree(private)

def validate_owned_lab_file(root, evidence, desktop, server, sfu):
    """Read only the four explicit fixture files within the disposable runner."""
    root=Path(root).resolve()
    files=[regular(Path(p).resolve()) for p in (evidence,desktop,server,sfu)]
    require(root.is_dir() and all(p.is_relative_to(root) for p in files),'EXACT_MEDIA_LAB_PATH_SCOPE')
    require(files[0].name=='rh-actual-held-pe-role-evidence.json' and
            files[1].name=='relayhush-desktop.exe' and files[2].name=='relayhush-server.exe' and
            files[3].suffix.lower()=='.exe' and len(set(files))==4,'EXACT_MEDIA_LAB_INPUT_ROLES')
    require(files[0].stat().st_size<=16384,'EXACT_MEDIA_EVIDENCE_SIZE')
    return validate_evidence(json.loads(files[0].read_text(encoding='utf-8-sig')),*(sha(p) for p in files[1:]))

if __name__=='__main__':
    if len(sys.argv)!=6 or sys.argv[1]!='--verify-private-proof' or not (
            os.environ.get('GITHUB_ACTIONS')=='true' and os.environ.get('RUNNER_OS')=='Windows'
            and os.environ.get('GITHUB_REPOSITORY')==REPO and os.environ.get('RUNNER_ENVIRONMENT')=='github-hosted'):
        raise SystemExit('EXACT_MEDIA_LAB_CLI_SCOPE_REFUSED')
    validate_owned_lab_file(os.environ['RUNNER_TEMP'],*sys.argv[2:])
    print('HELD_WINDOWS_STABLE_FEATURES_OPUS_VP8_SCHEMA_REVALIDATED')
