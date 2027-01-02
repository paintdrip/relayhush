#!/usr/bin/env python3
"""One hosted source build; no upload, no retry, no stock SDK fallback."""
import hashlib
import ipaddress
import json
import datetime
import os
from pathlib import Path, PureWindowsPath
import re
import shutil
import subprocess
import struct
import sys
import time
from prepare_checkout import SDK_SHA, WEBRTC_SHA, DEPS_SHA
import verify_noffmpeg as review
from final_artifact_root import artifact_root

DEPOT_SHA='f16280dcfa3b87960a46ddd57f019f0f6a66c683'
AUDIT_SHA='3446e4fe0f0c2202c38475dd146b11f84e83769b'
SDK_URL='https://github.com/livekit/rust-sdks.git'
DEPOT_URL='https://chromium.googlesource.com/chromium/tools/depot_tools.git'
FINAL_REF='refs/heads/media-native-rights-final-20261231-r4'
FINAL_FEATURE_ARGS='stable-client,voice-vp8-only'
RUST='1.101.0'; RUST_COMMIT='4fe83d837d4fb63f0c49e9bf5c74ea07cb8ced25'; TARGET='x86_64-pc-windows-msvc'
PATCHES=('add_licenses','add_deps','ssl_verify_callback_with_native_handle','external_audio_source')
PINNED_DEPS={'build':'d2fe8a958bfecec159f7a478ba487e41dd635a13','third_party':'7c92732938de0ef7e28f5da231994723f938f407','buildtools':'17495e454aae81b581e8b3caccbb53054509b280','third_party/depot_tools':'2f9bc10799af5aeb4a0ed903742ad69bb1d0ef75','third_party/libvpx/source/libvpx':'31af37b1bd2774d11a932c1cd9a3849328375f64','third_party/libaom/source/libaom':'c213343c8d32bcae729fe09fcba16e1f371cb23b','third_party/dav1d/libdav1d':'1718ff9aded99f0a89f5c7940d6afb8948301e33','third_party/libyuv':'de63bd90f4396313f864ad58b65279e7894451a9','third_party/boringssl/src':'f91f1447397c6719f9774dfb8e67329378e1f3d3','third_party/libsrtp':'cd5d177bf1fde755ddb4c7f0d9ff7693f8b49e5e','third_party/ffmpeg':'ad41607c61898cf7150e0fb20fe4bbabd44922a3','third_party/openh264/src':'652bdb7719f30b52b08e506645a7322ff1b2cc6f','third_party/libc++/src':'5abc7f839700f0f17338434e1c1c6a8c87c00c11'}
class BuildError(Exception): pass

def require(ok,label):
    if not ok: raise BuildError(label)

def sha(path):
    with Path(path).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def gib(path):return shutil.disk_usage(path).free//(1024**3)

def scope(env,platform,*,final_mode=False):
    branch=FINAL_REF if final_mode else 'refs/heads/media-native-sdk-20261228'
    require(platform=='win32' and all(env.get(k)==v for k,v in {'GITHUB_ACTIONS':'true','RUNNER_OS':'Windows','RUNNER_ENVIRONMENT':'github-hosted','GITHUB_REF':branch,'GITHUB_EVENT_NAME':'push','GITHUB_RUN_ATTEMPT':'1'}.items()),'HOST_OR_RUN_SCOPE_REFUSED')

ORDINARY_ARCHIVE_BRANCH='native-final-archive-recovery-20261230'

def archive_diagnostic_env_scope(env,platform,actual_head):
    require(platform=='win32' and all(env.get(k)==v for k,v in {'GITHUB_ACTIONS':'true','RUNNER_OS':'Windows','RUNNER_ENVIRONMENT':'github-hosted','GITHUB_REPOSITORY':'paintdrip/relayhush','GITHUB_EVENT_NAME':'pull_request','GITHUB_RUN_ATTEMPT':'1','GITHUB_ACTOR':'paintdrip','GITHUB_HEAD_REF':ORDINARY_ARCHIVE_BRANCH,'GITHUB_BASE_REF':'main'}.items()),'ORDINARY_ARCHIVE_HOST_SCOPE_REFUSED')
    require(re.fullmatch(r'[0-9a-f]{40}',actual_head) and actual_head==env.get('EXPECTED_DIAGNOSTIC_SHA'),'ORDINARY_ARCHIVE_EXACT_HEAD_REFUSED')


def archive_diagnostic_scope(env,platform,event,actual_head):
    archive_diagnostic_env_scope(env,platform,actual_head)
    pr=event.get('pull_request',{});head=pr.get('head',{});base=pr.get('base',{})
    require(event.get('repository',{}).get('full_name')=='paintdrip/relayhush' and head.get('repo',{}).get('full_name')=='paintdrip/relayhush' and head.get('ref')==ORDINARY_ARCHIVE_BRANCH and head.get('sha')==actual_head and base.get('ref')=='main','ORDINARY_ARCHIVE_EVENT_REFUSED')


def archive_diagnostic_receipt(project,env):
    return {'commit':subprocess.check_output(['git','-C',str(project),'rev-parse','HEAD'],text=True,timeout=30).strip(),
            'tree':subprocess.check_output(['git','-C',str(project),'rev-parse','HEAD^{tree}'],text=True,timeout=30).strip(),
            'run_id':env['GITHUB_RUN_ID'],'branch':ORDINARY_ARCHIVE_BRANCH,'repository':'paintdrip/relayhush'}


def verify_archive_diagnostic_checkout(env,platform,*,child=False):
    project=Path(env['GITHUB_WORKSPACE']).resolve();receipt=archive_diagnostic_receipt(project,env)
    if child:
        # Builder clean_env intentionally removes the raw event path. The
        # already validated parent scope receipt plus exact child checkout
        # and unchanged GitHub ordinary PR env bind this non-exporting child.
        archive_diagnostic_env_scope(env,platform,receipt['commit'])
        path=artifact_root(project,env['GITHUB_RUN_ID'])/'evidence/ordinary-archive-scope.json'
        require(path.is_file() and path.resolve()==path and json.loads(path.read_text(encoding='utf-8-sig'))==receipt,'ORDINARY_ARCHIVE_CHILD_RECEIPT_REFUSED')
    else:
        event=json.loads(Path(env['GITHUB_EVENT_PATH']).read_text(encoding='utf-8-sig'))
        archive_diagnostic_scope(env,platform,event,receipt['commit'])
    require(not subprocess.check_output(['git','-C',str(project),'status','--porcelain','--untracked-files=no'],text=True,timeout=30).strip(),'ORDINARY_ARCHIVE_DIRTY_CHECKOUT')
    return project

def clean_env(env):
    out=dict(env)
    for key in list(out):
        u=key.upper()
        if u in {'GH_TOKEN','GITHUB_TOKEN','GITHUB_OUTPUT','GITHUB_ENV','GITHUB_PATH','GITHUB_STEP_SUMMARY','GITHUB_EVENT_PATH','ACTIONS_RUNTIME_URL','ACTIONS_RESULTS_URL','ACTIONS_CACHE_URL','GIT_ASKPASS','SSH_ASKPASS','GIT_SSH_COMMAND','HTTP_PROXY','HTTPS_PROXY','ALL_PROXY','RUSTFLAGS','CARGO_ENCODED_RUSTFLAGS','CARGO_TARGET_DIR','CARGO_BUILD_BUILD_DIR','CARGO_BUILD_TARGET_DIR','CARGO_TARGET_X86_64_PC_WINDOWS_MSVC_LINKER','LK_CUSTOM_WEBRTC','LK_DEBUG_WEBRTC','GPUI_SHADERS_DIR','GPUI_FXC_PATH','RUSTC_WRAPPER','RUSTC_WORKSPACE_WRAPPER','CC','CXX','CFLAGS','CXXFLAGS','DEPOT_TOOLS_UPDATE','PYTHONPATH','PYTHONHOME','BASE_COMMIT_HASH','BASE_COMMIT_SUBMISSION_MS','RELAYHUSH_CANDIDATE_LOCAL_IPS'} or u.startswith(('ACTIONS_RUNTIME_TOKEN','ACTIONS_ID_TOKEN','GIT_CONFIG_','CARGO_TARGET_X86_64_PC_WINDOWS_MSVC_RUSTFLAGS','AWS_','AZURE_','GOOGLE_APPLICATION_CREDENTIALS')):out.pop(key,None)
    out.update(GIT_TERMINAL_PROMPT='0',GCM_INTERACTIVE='Never',GIT_CONFIG_COUNT='2',GIT_CONFIG_KEY_0='core.longpaths',GIT_CONFIG_VALUE_0='true',GIT_CONFIG_KEY_1='core.autocrlf',GIT_CONFIG_VALUE_1='false',DEPOT_TOOLS_UPDATE='0',PYTHONUTF8='1',PYTHONIOENCODING='utf-8',CARGO_TERM_COLOR='never',CARGO_BUILD_JOBS='4')
    return out

def gn_build_environment(base,depot,vs):
    # Exact same pinned toolchain discovery context for generation and the
    # independent post-build GN query. No inherited overrides or token access.
    result=dict(base)
    result.update(PATH=str(depot)+os.pathsep+result['PATH'],DEPOT_TOOLS_WIN_TOOLCHAIN='0',GYP_GENERATORS='ninja,msvs-ninja',GYP_MSVS_VERSION='2022',GYP_MSVS_OVERRIDE_PATH=str(vs),vs2022_install=str(vs),vs2019_install=str(vs))
    return result

def argv_for(args,comspec):
    args=list(map(str,args))
    if Path(args[0]).suffix.lower() not in ('.bat','.cmd'):return args
    require(not any(not arg or re.search(r'[&|<>^%!"\t\r\n]',arg) for arg in [comspec,*args]),'UNSAFE_BATCH_ARG')
    # See tools/native-sdk/probe.py: cmd /s strips the outer pair. Returning an
    # argv list here makes Python use CRT rather than cmd quoting on the last arg.
    return subprocess.list2cmdline([comspec])+' /d /v:off /s /c "'+' '.join('"'+a+'"' for a in args)+'"'

def error_category(path):
    with path.open('rb') as f:
        f.seek(max(0,path.stat().st_size-524288));data=f.read().lower()
    for needle,category in ((b'is not recognized','CMD_NOT_FOUND'),(b'cannot find the path','PATH'),(b'usage:','CLI_USAGE'),(b'no space left','DISK'),(b'not enough space','DISK'),(b'out of memory','MEMORY'),(b'could not resolve','DNS'),(b'connection timed out','NETWORK'),(b'http 429','RATE_LIMIT'),(b'403 forbidden','HTTP_FORBIDDEN'),(b'not found','NOT_FOUND'),(b'undefined symbol','LINK_SYMBOL'),(b'unresolved external symbol','LINK_SYMBOL'),(b'patch does not apply','PATCH'),(b'unused build argument','GN_UNUSED_ARG'),(b'error:','COMPILER_OR_TOOL_ERROR')):
        if needle in data:return category
    return 'UNKNOWN'

def safe_error_lines(path):
    with path.open('rb') as f:
        f.seek(max(0,path.stat().st_size-524288));text=f.read().decode('utf-8',errors='replace')
    result=[]
    for raw in reversed(text.splitlines()):
        if not re.search(r'(?i)not recognized|cannot find|does not exist|not a git repository|failed to|unsupported option|traceback|exception|usage:|fatal:|fatal error|\berror(?:[: ]| C\d)|ninja: (?:error|build stopped)|FAILED:|patch does not apply|not found|no space|timed out|unresolved external',raw):continue
        if re.search(r'(?i)token|credential|password|authorization|cookie|secret|bearer|private.key|api.key|access.key|signature|set-cookie|https?://[^\s]+\?',raw):continue
        line=re.sub(r'(?i)(?:https?|ssh|git)://[^\s]+','<url>',raw)
        line=re.sub(r'(?i)\b[a-z0-9_=-]{32,}\b','<long-value>',line)
        line=re.sub(r'(?i)[a-z]:[\\/][^\s"<>|]+','<path>',line)
        line=''.join(c for c in line if 32<=ord(c)<127).strip()[:240]
        if line and line not in result:result.append(line)
        if len(result)==5:break
    return list(reversed(result))

class Runner:
    def __init__(self,root,temp,env):self.root=root;self.temp=temp;self.env=env;self.end=time.monotonic()+174*60
    def disk(self):require(min(gib(self.root),gib(self.temp))>=8,'DISK_RESERVE_EXHAUSTED')
    def run(self,label,args,cwd=None,seconds=120,ok=(0,)):
        self.disk();limit=min(seconds,self.end-time.monotonic());require(limit>0,'GLOBAL_DEADLINE')
        print('NOFFMPEG_PHASE_START '+label,flush=True)
        stdout=self.root/'evidence'/f'{label}.stdout';stderr=self.root/'evidence'/f'{label}.stderr';start=time.monotonic();child=None
        try:
            with stdout.open('xb') as out,stderr.open('xb') as err:
                child=subprocess.Popen(argv_for(args,self.env.get('ComSpec',r'C:\Windows\System32\cmd.exe')),cwd=cwd or self.root,env=self.env,stdin=subprocess.DEVNULL,stdout=out,stderr=err,creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if sys.platform=='win32' else 0)
                while child.poll() is None:
                    require(time.monotonic()-start<limit,'PHASE_DEADLINE_'+label);self.disk();time.sleep(2)
                code=child.returncode
            if code not in ok:
                category=error_category(stderr);category=category if category!='UNKNOWN' else error_category(stdout)
                if label=='final_windows_contained_media':
                    from final_windows_media_evidence import media_failure_facts
                    print('RH_CONTAINED_FAILURE '+json.dumps(media_failure_facts(stdout,stderr),sort_keys=True),flush=True)
                else:
                    for message in safe_error_lines(stderr)+safe_error_lines(stdout):print('NOFFMPEG_DIAGNOSTIC '+message,flush=True)
                raise BuildError(f'PHASE_{label}_EXIT_{code}_{category}')
        finally:
            if child is not None and child.poll() is None:
                if sys.platform=='win32':subprocess.run(['taskkill.exe','/PID',str(child.pid),'/T','/F'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=10,check=False)
                else:child.kill()
                try:child.wait(timeout=10)
                except subprocess.TimeoutExpired:child.kill();child.wait(timeout=5)
        self.disk();print(f'NOFFMPEG_PHASE_OK {label} elapsed_s={int(time.monotonic()-start)} free_gib={gib(self.root)}',flush=True);return stdout

def check_final_self_check(text):
    expected=(
        'Relayhush 0.2.0 | native voice compiled: true | OS: windows | no devices accessed',
        'Screen policy: software VP8 <=720p30 requested; not proof of an FFmpeg-free SDK.',
        'Subscriber-local voice/stream gain compiled: true',
        'Headset-only native policy compiled: true',
        'Headset fixed input gain policy compiled: true',
        'GPUI workbench compiled: true',
        'Windows GPUI D3D11 renderer selected: true',
        'Windows native DX12 renderer compiled: false',
        'isolated media evidence compiled: true',
    )
    lines=[line.strip() for line in text.splitlines()]
    require(all(lines.count(marker)==1 for marker in expected),'FINAL_EXACT_BUILD_CAPABILITY_MARKER_MISSING')
    prefixes=('Relayhush ','Screen policy:','Subscriber-local voice/stream gain compiled:','Headset-only native policy compiled:','Headset fixed input gain policy compiled:','GPUI workbench compiled:','Windows GPUI D3D11 renderer selected:','Windows native DX12 renderer compiled:','isolated media evidence compiled:')
    require(all(sum(line.startswith(prefix) for line in lines)==1 for prefix in prefixes),'FINAL_BUILD_CAPABILITY_MARKER_AMBIGUOUS')

def locate(path):require(path.is_file(),'REQUIRED_FILE_MISSING_'+path.name);return path

# Pinned WebRTC DEPS: gn/gn/windows-amd64. The depot gn.bat wrapper needs a
# separate python-bin bootstrap even after gclient's own vpython is available.
GN_REV='3357c4f51b1a9e676378c695dd9c7e9911c35ee6'

def synced_gn(src):
    base=(src/'buildtools/win').resolve()
    for rel in ('gn/gn.exe','gn.exe'):  # same precedence as upstream depot gn.py
        candidate=base/rel
        if not candidate.is_file():continue
        real=candidate.resolve()
        require(real.is_relative_to(base),'GN_OUTSIDE_SYNCED_TREE')
        with real.open('rb') as binary:require(binary.read(2)==b'MZ','GN_NOT_PE')
        return real
    raise BuildError('GN_DEPS_TOOL_MISSING')

def gn_revision(version):
    match=re.fullmatch(r'\s*\d+ \(([a-f0-9]{7,40})\)\s*',version)
    require(bool(match) and GN_REV.startswith(match.group(1)), 'GN_VERSION_PIN_MISMATCH')
    return match.group(1)

# The actual Windows-2022 image that reproduced the blocker lists official
# image-installed LLVM 20.1.8. These are inspection tools ONLY, never compiler,
# linker, GN, ninja or artifact inputs. Chromium's pinned clang-cl is unchanged.
INSPECTOR_VERSION='20.1.8'

def inspector_paths(programfiles):
    base=programfiles.resolve()/'LLVM/bin'
    require(base.is_dir() and base.resolve()==base,'INSPECTOR_MISSING_OR_REDIRECTED_BIN')
    paths=[]
    for name in ('llvm-ar.exe','llvm-nm.exe'):
        path=base/name
        require(path.is_file(),'INSPECTOR_MISSING_'+name)
        real=path.resolve()
        require(real==path and real.parent==base,'INSPECTOR_OUTSIDE_REVIEWED_BIN')
        with real.open('rb') as exe:
            header=exe.read(64)
            require(len(header)==64 and header[:2]==b'MZ','INSPECTOR_NOT_X64_PE')
            offset=struct.unpack_from('<I',header,60)[0]
            require(64<=offset<=real.stat().st_size-6,'INSPECTOR_NOT_X64_PE')
            exe.seek(offset);require(exe.read(6)==b'PE\0\0\x64\x86','INSPECTOR_NOT_X64_PE')
        paths.append(real)
    return tuple(paths)

def llvm_inspector_version(text):
    matches=re.findall(r'^\s*LLVM version (\d+\.\d+\.\d+)\s*$',text,re.M)
    require(matches==[INSPECTOR_VERSION],'INSPECTOR_VERSION_MISMATCH')
    return matches[0]

def coff_probe_object(symbols):
    # Minimal real AMD64 COFF object, never linked or executed. One .text
    # byte and a genuine symbol/string table: external/defined, static
    # and undefined entries expose incorrect nm filtering or incomplete parsing.
    offset=61;strings=bytearray(b'\0'*4);entries=bytearray()
    for name,section,storage in symbols:
        encoded=name.encode('ascii')+b'\0';index=len(strings);strings.extend(encoded)
        entries.extend(struct.pack('<IIIhHBB',0,index,0,section,0x20,storage,0))
    struct.pack_into('<I',strings,0,len(strings))
    header=struct.pack('<HHIIIHH',0x8664,1,0,offset,len(symbols),0,0)
    section=struct.pack('<8sIIIIIIHHI',b'.text',0,0,1,60,0,0,0,0,0x60000020)
    return header+section+b'\xc3'+entries+strings

def inspection_run(r,label,args,seconds=240):
    stdout=r.run(label,args,seconds=seconds)
    stderr=r.root/'evidence'/f'{label}.stderr'
    require(not stderr.read_bytes().strip(),'INSPECTOR_DIAGNOSTICS_'+label)
    return stdout

def check_inspector_fixture(r,ar,nm):
    fixture=r.root/'inspector-fixture';fixture.mkdir()
    good=fixture/'opus-vp8-probe.obj';bad=fixture/'unrelated-probe.obj'
    good.write_bytes(coff_probe_object([('opus_encode',1,2),('vpx_codec_rh',1,2),('vp8_probe',1,2),('probe_local',1,3),('probe_undefined',0,2)]))
    bad.write_bytes(coff_probe_object([('av_malloc',1,2)]))
    allowed=fixture/'positive.lib';forbidden=fixture/'negative.lib'
    # Actual fixture ar/nm execution is independent of Chromium's compiler,
    # and both production screening passes still run.
    inspection_run(r,'fixture_positive_archive',[ar,'rcs','--format=coff',allowed,good],seconds=30)
    inspection_run(r,'fixture_negative_archive',[ar,'rcs','--format=coff',forbidden,good,bad],seconds=30)
    members=review.read(inspection_run(r,'fixture_members',[ar,'t',allowed],seconds=30))
    require(members.splitlines()==[good.name],'INSPECTOR_FIXTURE_MEMBER_LIST')
    review.check_objects(members)
    bad_members=review.read(inspection_run(r,'fixture_negative_members',[ar,'t',forbidden],seconds=30))
    require(bad_members.splitlines()==[good.name,bad.name],'INSPECTOR_FIXTURE_SECOND_MEMBER_MISSING')
    symbol_args=['--defined-only','--extern-only']
    symbols=review.read(inspection_run(r,'fixture_defined_symbols',[nm,*symbol_args,allowed],seconds=30))
    review.check_symbols(symbols)
    require(all(x in symbols for x in ('opus_encode','vpx_codec_rh','vp8_probe')) and all(x not in symbols for x in ('probe_local','probe_undefined')),'INSPECTOR_FIXTURE_SYMBOL_FILTER')
    negative=review.read(inspection_run(r,'fixture_forbidden_symbols',[nm,*symbol_args,forbidden],seconds=30))
    require('av_malloc' in negative,'INSPECTOR_FIXTURE_FORBIDDEN_SYMBOL_NOT_OBSERVED')
    try:review.check_symbols(negative)
    except review.ReviewError:pass
    else:raise BuildError('INSPECTOR_FIXTURE_FORBIDDEN_SYMBOL_NOT_REJECTED')
    print('NOFFMPEG_INSPECTOR_FIXTURE_PASSED: real AMD64 COFF member and defined-external symbol inventory; forbidden symbol rejected',flush=True)

def inspector_preflight(r,programfiles):
    ar,nm=inspector_paths(programfiles);pins={}
    for label,tool in [('llvm_ar',ar),('llvm_nm',nm)]:
        digest=sha(tool)
        info=inspection_run(r,label+'_version',[tool,'--version'],seconds=30)
        version=llvm_inspector_version(review.read(info))
        require(sha(tool)==digest,'INSPECTOR_CHANGED_DURING_VERSION')
        pins[tool]=digest
        print(f'NOFFMPEG_INSPECTOR {label} version={version} sha256={digest} root=ProgramFiles/LLVM/bin',flush=True)
    check_inspector_fixture(r,ar,nm)
    require(all(sha(tool)==digest for tool,digest in pins.items()),'INSPECTOR_BYTES_CHANGED')
    return ar,nm,pins

def check_head(r,path,commit,label):
    stdout=r.run(label,['git','-C',path,'rev-parse','HEAD'],seconds=15)
    require(stdout.read_text(encoding='ascii').strip()==commit,'PIN_MISMATCH_'+label)

def pinned_commit_clock(text):
    match=re.fullmatch(r'([a-f0-9]{40}) ([0-9]{1,10})',text.strip())
    require(bool(match) and match.group(1)==WEBRTC_SHA and 0<int(match.group(2))<=0xffffffff,'SOURCE_COMMIT_CLOCK_INVALID')
    return int(match.group(2))

def chromium_monthly_timestamp(stamp):
    # Independently reproduce the default, non-official monthly quantization in
    # the exact DEPS-pinned compute_build_timestamp.py. A zero input produces
    # -2142000 exactly: 1969-12-07 05:00 UTC. Production input cannot be zero.
    date=datetime.datetime.fromtimestamp(stamp,datetime.timezone.utc)
    if date.hour<5:date-=datetime.timedelta(days=1)
    first=datetime.datetime(date.year,date.month,1,5,tzinfo=datetime.timezone.utc)
    sunday=first+datetime.timedelta(days=(6-first.weekday())%7)
    if date.day<sunday.day:
        previous=first-datetime.timedelta(days=1)
        first=datetime.datetime(previous.year,previous.month,1,5,tzinfo=datetime.timezone.utc)
        sunday=first+datetime.timedelta(days=(6-first.weekday())%7)
    return int(sunday.timestamp())

def verify_lastchange_contents(text,clock,stamp):
    year=datetime.datetime.fromtimestamp(stamp,datetime.timezone.utc).year
    require(text.splitlines()==[f'LASTCHANGE={WEBRTC_SHA}',f'LASTCHANGE_YEAR={year}'],'LASTCHANGE_PIN_OR_YEAR_MISMATCH')
    require(clock.strip()==str(stamp),'LASTCHANGE_COMMITTIME_MISMATCH')

def prepare_pinned_lastchange(r,src,py):
    # The upstream Chromium hook has a Change-Id filter, which yields no
    # matching commit in a shallow fork checkout. Use the same upstream tool
    # with its documented source/filter/revision options, not a wall clock or
    # hardcoded linker timestamp. Only generated untracked outputs are replaced.
    build=src/'build';util=build/'util'
    require(util.resolve()==util.absolute(),'LASTCHANGE_REDIRECTED_DIRECTORY')
    tracked=r.run('lastchange_untracked',['git','-C',build,'ls-files','--','util/LASTCHANGE','util/LASTCHANGE.committime'],seconds=15)
    require(not review.read(tracked).strip(),'LASTCHANGE_TRACKED_OUTPUT_REFUSED')
    lastchange=util/'LASTCHANGE';committime=util/'LASTCHANGE.committime'
    for path in (lastchange,committime):
        require(not path.is_symlink() and (not path.exists() or path.resolve()==path.absolute() and path.is_file()),'LASTCHANGE_REDIRECTED_OUTPUT')
    prior='missing'
    if committime.is_file():
        before=review.read(committime).strip()
        prior=before if re.fullmatch(r'-?\d{1,10}',before) else 'unrecognized'
    source_clock=r.run('source_commit_clock',['git','-C',src,'show','-s','--format=%H %ct','HEAD'],seconds=15)
    stamp=pinned_commit_clock(review.read(source_clock))
    for path in (lastchange,committime):path.unlink(missing_ok=True)
    r.run('generate_pinned_lastchange',[py,locate(util/'lastchange.py'),'--source-dir',src,'--filter=.*','--revision-id-only','--output',lastchange],cwd=src,seconds=60)
    verify_lastchange_contents(review.read(locate(lastchange)),review.read(locate(committime)),stamp)
    computed=r.run('compute_pinned_build_timestamp',[py,locate(build/'compute_build_timestamp.py'),'default'],cwd=src,seconds=30)
    raw=review.read(computed).strip();expected=chromium_monthly_timestamp(stamp)
    require(bool(re.fullmatch(r'\d{1,10}',raw)) and int(raw)==expected and 0<expected<=0xffffffff,'BUILD_TIMESTAMP_INVALID_OR_NOT_DETERMINISTIC')
    check_head(r,src,WEBRTC_SHA,'webrtc_after_lastchange');check_head(r,build,PINNED_DEPS['build'],'build_after_lastchange')
    pins={lastchange:sha(lastchange),committime:sha(committime)}
    print(f'NOFFMPEG_PINNED_TIMESTAMP previous_committime={prior} source_commit={WEBRTC_SHA} committer_epoch={stamp} build_epoch={expected} lastchange_sha256={pins[lastchange]} committime_sha256={pins[committime]}',flush=True)
    return expected,pins

def check_generated_link_timestamps(out,expected):
    require(0<expected<=0xffffffff,'NINJA_LINK_TIMESTAMP_EXPECTED_INVALID')
    count=0
    for path in out.rglob('*.ninja'):
        # GN emits /TIMESTAMP:<epoch> into Ninja ldflags; tolerate the Ninja
        # escaped colon representation, not an absent, malformed or different
        # value. Scan every generated manifest, including host protoc.
        for value in re.findall(r'(?i)[/-]timestamp\$?:([^\s"\']+)',review.read(path)):
            require(value==str(expected),'NINJA_LINK_TIMESTAMP_MISMATCH')
            count+=1
    require(count>0,'NINJA_LINK_TIMESTAMP_MISSING')
    return count

def check_protoc_pe_timestamp(path,expected):
    require(0<expected<=0xffffffff,'PROTOC_PE_TIMESTAMP_EXPECTED_INVALID')
    with path.open('rb') as exe:
        dos=exe.read(64)
        require(len(dos)==64 and dos[:2]==b'MZ','PROTOC_PE_TIMESTAMP_INVALID_DOS_HEADER')
        offset=struct.unpack_from('<I',dos,60)[0]
        require(64<=offset<=path.stat().st_size-12,'PROTOC_PE_TIMESTAMP_INVALID_OFFSET')
        exe.seek(offset);coff=exe.read(12)
        require(coff[:4]==b'PE\0\0' and struct.unpack_from('<H',coff,4)[0]==0x8664,'PROTOC_PE_TIMESTAMP_INVALID_X64_HEADER')
        observed=struct.unpack_from('<I',coff,8)[0]
        require(observed==expected,'PROTOC_PE_TIMESTAMP_MISMATCH')
        return observed

def checkout(r,path,url,commit,label):
    path.mkdir();r.run(label+'_init',['git','init','-q',path],seconds=20)
    r.run(label+'_autocrlf',['git','-C',path,'config','core.autocrlf','false'],seconds=10)
    r.run(label+'_longpaths',['git','-C',path,'config','core.longpaths','true'],seconds=10)
    r.run(label+'_fetch',['git','-C',path,'fetch','--depth=1',url,commit],seconds=300)
    r.run(label+'_checkout',['git','-C',path,'checkout','--detach','FETCH_HEAD'],seconds=60)
    check_head(r,path,commit,label+'_head')

source_origin_candidates=review.source_origin_candidates

def report_symbol_blockers(out,src,symbol_text,scope_name='defined'):
    total,rows=review.forbidden_symbol_findings(symbol_text)
    if not total:return
    print(f'NOFFMPEG_SYMBOL_BLOCKER_LINES count={total} reported={len(rows)} scope={scope_name}; exact original guard remains mandatory',flush=True)
    origins=source_origin_candidates(out,src,{row['member'] for row in rows})
    for row in rows:
        possible=origins.get(row['member'],[])
        row['source_candidate_count']=len(possible);row['source_candidates']=possible[:6];row['scope']=scope_name
        print('NOFFMPEG_SYMBOL_BLOCKER '+json.dumps(row,ensure_ascii=True,sort_keys=True),flush=True)

# Project-owned minimal source delta for the separately gated no-G.722
# candidate. Only exact pinned public source content is accepted.
G722_PATCH_SHA='9aeb0e35155819d8ef97712de5da261734f1538a3c9bd69e505c8bc189bb4e5e'
G722_SOURCE_SHA=review.G722_SOURCE_SHA
def verified_g722_patch_bytes(path):
    require(path.is_file() and path.resolve()==path.absolute(),'G722_PATCH_PATH_REFUSED')
    data=path.read_bytes().replace(b'\r\n',b'\n')
    require(hashlib.sha256(data).hexdigest()==G722_PATCH_SHA,'G722_PATCH_HASH_MISMATCH')
    return data

def verify_g722_source_files(src,*,post):
    root=src.resolve()
    for rel,pins in G722_SOURCE_SHA.items():
        path=root/rel
        require(path.is_file() and path.resolve()==path,'G722_SOURCE_PATH_REFUSED')
        data=path.read_bytes().replace(b'\r\n',b'\n')
        digest=hashlib.sha256(data).hexdigest()
        require(digest==pins[int(post)],'G722_SOURCE_'+('POST' if post else 'PRE')+'_HASH_MISMATCH')
        if post:
            require(not re.search(rb'g\.?722',data,re.I) and re.search(rb'opus',data,re.I) and re.search(rb'g711',data,re.I),'G722_SOURCE_FACTORY_POLICY_MISMATCH')

def apply_g722_exclusion(r,src,patch):
    verify_g722_source_files(src,post=False)
    data=verified_g722_patch_bytes(patch)
    canonical=r.root/'evidence/no-g722-builtins.patch';canonical.write_bytes(data)
    r.run('g722_patch_check',['git','apply','--check','--ignore-space-change','--ignore-whitespace',canonical],cwd=src,seconds=30)
    r.run('g722_patch_apply',['git','apply','--ignore-space-change','--ignore-whitespace','--whitespace=nowarn',canonical],cwd=src,seconds=30)
    verify_g722_source_files(src,post=True)
    print('NOFFMPEG_NO_G722_PATCH_VERIFIED sha256='+G722_PATCH_SHA+' exact_pre_post_sources='+json.dumps(G722_SOURCE_SHA,sort_keys=True),flush=True)

def local_candidate_ips(text):
    # Query the actual hosted machine's Windows IPv4 addresses before testing.
    # No public address, mDNS hostname, relay or arbitrary external destination
    # is ever handed to the synthetic same-host ICE exchange.
    networks=tuple(ipaddress.IPv4Network(x) for x in ('10.0.0.0/8','172.16.0.0/12','192.168.0.0/16','127.0.0.0/8'))
    result={ipaddress.IPv4Address('127.0.0.1')}
    for line in text.splitlines():
        if not line.strip():continue
        try:address=ipaddress.IPv4Address(line.strip())
        except ipaddress.AddressValueError as exc:raise BuildError('CANDIDATE_IPV4_INVENTORY_INVALID') from exc
        if any(address in network for network in networks):result.add(address)
    return list(map(str,sorted(result)))

def run_candidate_opus_loopback(r,project,cargo,opts):
    # The ignored raw test opens RTC sockets. Candidate address filtering
    # after ICE gathering is NOT a network isolation guarantee. Do not execute
    # the test on the hosted Windows host or infer transport readiness.
    # A separate, reviewed container/kernel isolation runner must establish
    # the isolation boundary before it executes the exact test binary.
    result={'status':'blocked-unverified-windows-network-isolation','executed':False,'reason':'no verified isolated Windows RTC endpoint harness; no wildcard host sockets or firewall changes'}
    path=r.root/'evidence/native_rtp_isolation.json'
    with path.open('x',encoding='utf-8',newline='\n') as f:json.dump(result,f,sort_keys=True,indent=2);f.write('\n')
    print('NOFFMPEG_CANDIDATE_ACTUAL_OPUS_RTP_NOT_RUN_NO_VERIFIED_WINDOWS_NETWORK_ISOLATION',flush=True)

LINK_RSP_RUNTIME=re.compile(r'(?i)^(?:libcmt(?:d)?|libcpmt(?:d)?|libvcruntime(?:d)?|libucrt(?:d)?|msvcrt(?:d)?|msvcprt(?:d)?|vcruntime\w*|ucrt\w*|clang_rt[.\w-]*|oldnames|legacy_stdio_definitions|legacy_stdio_wide_specifiers)(?:\.lib)?$')
def link_input_report_text(raw):
    require(0<len(raw)<=16*1024*1024,'FINAL_LINK_INPUT_REPORT_SIZE')
    try:
        return raw.decode('utf-16') if raw.startswith((b'\xff\xfe',b'\xfe\xff')) else raw.decode('utf-8-sig',errors='strict')
    except UnicodeError:
        raise BuildError('FINAL_LINK_INPUT_REPORT_ENCODING') from None


def canonical_local_link_input(line):
    # The documented report is one absolute input file per line. A complete
    # quoted or bare drive path represents the same single observed input;
    # reject command switches, multiple paths, UNC, other device namespaces,
    # dot segments and any ambiguous/malformed component. Never execute it.
    original=line
    line=line.strip()
    require(bool(line),'FINAL_LINK_INPUT_REPORT_EMPTY_LINE')
    if line.startswith('"') or line.endswith('"'):
        match=re.fullmatch(r'"([^"\r\n]+)"',line)
        require(bool(match),'FINAL_LINK_INPUT_REPORT_FORMAT')
        line=match.group(1)
    else:
        require(original==line,'FINAL_LINK_INPUT_AMBIGUOUS_COMPONENT')
    require('"' not in line and all(ord(c)>=32 for c in line),'FINAL_LINK_INPUT_REPORT_FORMAT')
    # Win32's extended local-drive spelling is not an UNC path. Only this
    # exact prefix may be canonicalized; the known root, retained regular
    # local object and every input SHA are checked independently afterward.
    if re.match(r'^\\\\\?\\[A-Za-z]:\\',line):
        line=line[4:]
    require(re.fullmatch(r'[A-Za-z]:[\\/].+',line) is not None and
            not re.search(r'[<>:"|?*\x00-\x1f]',line[2:]),'FINAL_LINK_INPUT_NOT_LOCAL_ABSOLUTE')
    parts=re.split(r'[\\/]',line[3:])
    require(bool(parts) and all(part not in ('','.','..') and not part.endswith(('.', ' ')) for part in parts),
            'FINAL_LINK_INPUT_AMBIGUOUS_COMPONENT')
    item=PureWindowsPath(line)
    require(item.is_absolute() and re.fullmatch(r'[A-Za-z]:',item.drive) is not None,
            'FINAL_LINK_INPUT_NOT_LOCAL_ABSOLUTE')
    return str(item)


def typed_link_input(line):
    # The actual pinned Rust/MSVC full-path report exposes two typed
    # file options. NatVis contributes debugger PDB metadata; DEFAULTLIB
    # names a searched library and must enter the exact library attribution
    # just like any other .lib. Never waive either row or execute an option.
    value=line.strip()
    quoted=value.startswith('"') and value.endswith('"')
    if quoted:
        value=value[1:-1]
    for prefix,kind,extension,label in (
            ('/NATVIS:','natvis-debugger-visualizer','.natvis','FINAL_LINK_INPUT_NATVIS_FORMAT'),
            ('/DEFAULTLIB:','default-library','.lib','FINAL_LINK_INPUT_DEFAULTLIB_FORMAT')):
        if value.upper().startswith(prefix):
            require('"' not in value and (quoted or value==line),label)
            path=canonical_local_link_input(value[len(prefix):])
            require(PureWindowsPath(path).suffix.lower()==extension,label)
            return {'kind':kind,'path':path}
    return {'kind':'file','path':canonical_local_link_input(line)}


# Official LINK option names for diagnostics only. This set does NOT admit
# any option as an input, execute a response file, or expose its path/value.
LINK_OPTION_DIAGNOSTIC_NAMES=frozenset("""
ALIGN ALLOWBIND ALLOWISOLATION APPCONTAINER ARM64XFUNCTIONPADMINX64 ASSEMBLYDEBUG
ASSEMBLYLINKRESOURCE ASSEMBLYMODULE ASSEMBLYRESOURCE BASE CETCOMPAT CGTHREADS
CLRIMAGETYPE CLRSUPPORTLASTERROR CLRTHREADATTRIBUTE CLRUNMANAGEDCODECHECK DEBUG
DEBUGTYPE DEF DEFAULTLIB DELAY DELAYLOAD DELAYSIGN DEPENDENTLOADFLAG DLL DRIVER
DYNAMICBASE DYNAMICDEOPT ENTRY ERRORREPORT EXPORT FILEALIGN FIXED FORCE
FUNCTIONPADMIN GENPROFILE FASTGENPROFILE GUARD HEAP HIGHENTROPYVA IDLOUT
IGNORE IGNOREIDL ILK IMPLIB INCLUDE INCREMENTAL INFERASANLIBS INTEGRITYCHECK
KERNEL KEYCONTAINER KEYFILE LARGEADDRESSAWARE LIBPATH LINKREPRO
LINKREPROFULLPATHRSP LINKREPROTARGET LTCG LTCGOUT MACHINE MANIFEST
MANIFESTDEPENDENCY MANIFESTFILE MANIFESTINPUT MANIFESTUAC MAP MAPINFO MERGE
MIDL MIDLCMD NATVIS NOASSEMBLY NODEFAULTLIB NOENTRY NOFUNCTIONPADSECTION NOLOGO
NXCOMPAT OPT ORDER OUT PDB PDBALTPATH PDBSTRIPPED PGD POGOSAFEMODE PROFILE
RELEASE SAFESEH SECTION SOURCELINK SPD SPDEMBED SPDIN STACK STUB SUBSYSTEM
SWAPRUN TLBID TLBOUT TIME TSAWARE USEPROFILE VERBOSE VERSION WHOLEARCHIVE
WINMD WINMDFILE WINMDKEYCONTAINER WINMDKEYFILE WX
""".split())
LINK_DIAGNOSTIC_EXTENSIONS=frozenset('lib a obj o res rlib natvis def manifest xml pdb json txt exe dll ico pgd spd ilk tlb winmd'.split())


def rejected_link_input_shape(line,index,label):
    # Fixed structural classes, no path or untrusted text. Hash only a
    # syntactically valid bare filename (public dependency identity candidate),
    # never log an arbitrary basename or resolve an unproven relative input.
    original=line.strip()
    quoted=original.startswith('"') and original.endswith('"')
    value=original[1:-1] if quoted else original
    info={'line':index,'chars':len(value),'quoted':quoted,'label':label}
    if not value:
        info['kind']='empty'
    elif value.startswith(('\\\\','//','\\??\\')):
        info['kind']='unc_or_device'
    elif re.match(r'^[-/][A-Za-z][A-Za-z0-9_-]*:',value):
        info['kind']='linker_option'
        option,argument=value[1:].split(':',1)
        if option.upper() in LINK_OPTION_DIAGNOSTIC_NAMES:
            info['known_option']=option.upper()
            try:
                local=canonical_local_link_input(argument)
            except BuildError:
                info['argument_shape']='not_canonical_local_absolute'
            else:
                info['argument_shape']='local_absolute'
                extension=PureWindowsPath(local).suffix.lower().removeprefix('.')
                info['argument_extension']=extension if extension in LINK_DIAGNOSTIC_EXTENSIONS else 'no_known_extension'
    elif re.match(r'^[A-Za-z]:[\\/]',value):
        info['kind']='drive_with_invalid_character' if re.search(r'[<>:"|?*\x00-\x1f]',value[2:]) else 'drive_other'
        info['additional_colon_count']=value[2:].count(':')
    elif re.match(r'^[A-Za-z]:',value):
        info['kind']='drive_relative'
    elif value.startswith(('\\','/')):
        info['kind']='root_relative'
    elif '\\' not in value and '/' not in value and ':' not in value:
        info['kind']='bare_filename_or_other'
        if re.fullmatch(r'[A-Za-z0-9_.+-]{1,120}\.(?:lib|a|obj|o|res|rlib)',value,re.IGNORECASE):
            info['bare_filename_sha256']=hashlib.sha256(value.lower().encode('ascii')).hexdigest()
            info['extension']=value.rsplit('.',1)[-1].lower()
            info['runtime_alias_pattern']=bool(LINK_RSP_RUNTIME.fullmatch(value))
    else:
        info['kind']='relative_or_mixed_path'
    return info


def link_input_report_shapes(raw):
    """Count fixed structural classes only; never output any path or token."""
    try:lines=link_input_report_text(raw).splitlines()
    except BuildError as exc:return {'encoding_status':str(exc)}
    out={'line_count':len(lines),'quoted_local':0,'bare_local':0,'extended_local':0,
         'blank':0,'invalid_format':0,'not_local_absolute':0,'ambiguous_component':0,
         'natvis_debugger_visualizer':0,'default_library':0,'rejected':[]}
    if not 0<len(lines)<=20000:return out
    for index,line in enumerate(lines,1):
        trimmed=line.strip()
        try:
            row=typed_link_input(line)
            if row['kind']=='natvis-debugger-visualizer':
                out['natvis_debugger_visualizer']+=1
                continue
            if row['kind']=='default-library':
                out['default_library']+=1
                continue
            if re.match(r'^"?(?:\\\\\?\\)[A-Za-z]:\\',trimmed):out['extended_local']+=1
            elif trimmed.startswith('"'):out['quoted_local']+=1
            else:out['bare_local']+=1
        except BuildError as exc:
            label={'FINAL_LINK_INPUT_REPORT_EMPTY_LINE':'blank','FINAL_LINK_INPUT_REPORT_FORMAT':'invalid_format',
                   'FINAL_LINK_INPUT_NOT_LOCAL_ABSOLUTE':'not_local_absolute',
                   'FINAL_LINK_INPUT_AMBIGUOUS_COMPONENT':'ambiguous_component'}.get(str(exc),'invalid_format')
            out[label]+=1
            if len(out['rejected'])<32:
                out['rejected'].append(rejected_link_input_shape(line,index,label))
    return out


def read_link_input_rows(raw):
    lines=link_input_report_text(raw).splitlines()
    require(0<len(lines)<=20000,'FINAL_LINK_INPUT_REPORT_COUNT')
    return [typed_link_input(line) for line in lines]


def read_link_input_report(raw):
    # Existing library/member attribution uses the path projection; all rows,
    # including NatVis (never a .lib) and DEFAULTLIB (actual .lib), remain
    # counted in order and available to the installed-library binding.
    return [row['path'] for row in read_link_input_rows(raw)]

def link_map_runtime_aliases(text):
    rows=set()
    for line in text.splitlines():
        match=re.search(r'(?i)\b([A-Za-z0-9_.-]+):([A-Za-z0-9_.+-]+\.obj)\s*$',line)
        if match and LINK_RSP_RUNTIME.fullmatch(match[1]):
            rows.add((match[1].lower().removesuffix('.lib'),match[2]))
    require(len(rows)<=20000,'FINAL_LINK_RUNTIME_MAP_LIMIT')
    return sorted(rows)

STANDARD_RUNTIME_ALIAS_NAMES=frozenset("""
libcmt libcmtd libcpmt libcpmtd libvcruntime libvcruntimed libucrt libucrtd
msvcrt msvcrtd msvcprt msvcprtd vcruntime vcruntimed vcruntime140
vcruntime140d vcruntime140_1 vcruntime140_1d ucrt ucrtd ucrtbase ucrtbased
oldnames legacy_stdio_definitions legacy_stdio_wide_specifiers
""".split())


def runtime_alias_diagnostic(alias, candidates, selected, mapped):
    # Only fixed runtime identities, safe role names and counts. Keep an
    # unknown alias hashed, never print its arbitrary suffix, object or path.
    result={'candidate_count':len(candidates),'map_member_count':sum(name==alias for name,_ in mapped)}
    if alias in STANDARD_RUNTIME_ALIAS_NAMES:
        result['alias']=alias
    else:
        result['alias_sha256']=hashlib.sha256(alias.encode('ascii')).hexdigest()
    result['selected_standard_runtime_names']=sorted(
        [{'root':x['root'],'name':name} for x in selected
         if x['root'] in {'msvc','windows-sdk','clang','rust-toolchain'} and
         (name:=x['name'].removesuffix('.lib')) in STANDARD_RUNTIME_ALIAS_NAMES],
        key=lambda x:(x['root'],x['name']))
    return result


def link_input_records(paths,roots,map_text,*,desktop):
    # Keep paths only in the private RSP. Public tool identities are relative
    # to the actual verified selected MSVC/SDK/LLVM/Rust installation roots.
    canonical={}
    for role,root in roots.items():
        require(root.is_dir() and root.resolve()==root,'FINAL_LINK_TOOLCHAIN_ROOT_REFUSED')
        canonical[role]=root
    selected={};unknown=0
    for name in paths:
        path=Path(name)
        if path.suffix.lower()!='.lib':continue
        origin=next(((role,root) for role,root in canonical.items() if path.is_relative_to(root)),None)
        if origin is None:
            # Microsoft runtime aliases must not silently resolve to another
            # install, external library, local unreviewed archive or PATH.
            require(not LINK_RSP_RUNTIME.fullmatch(path.name),'FINAL_RUNTIME_INPUT_OUTSIDE_VERIFIED_ROOTS')
            unknown+=1;continue
        role,root=origin;real=path.resolve()
        require(real==path and real.is_file() and real.is_relative_to(root),'FINAL_LINK_SELECTED_LIBRARY_REDIRECTED_OR_MISSING')
        relative=real.relative_to(root).as_posix()
        require(re.fullmatch(r'[A-Za-z0-9_.+/-]{1,320}',relative),'FINAL_LINK_SELECTED_LIBRARY_RELATIVE_PATH')
        key=(role,relative)
        if key not in selected:
            selected[key]={'root':role,'relative_path':relative,'name':real.name.lower(),'sha256':sha(real),'size':real.stat().st_size}
    require(selected,'FINAL_INSTALLED_LINK_LIBRARIES_NOT_IDENTIFIED')
    mapped=link_map_runtime_aliases(map_text);mapped_names={name for name,_ in mapped}
    require(mapped_names & {'libcmt','libcpmt','libvcruntime','libucrt'},
            'FINAL_STATIC_DESKTOP_RUNTIME_OBJECTS_NOT_IDENTIFIED' if desktop else 'FINAL_STATIC_SERVER_RUNTIME_OBJECTS_NOT_IDENTIFIED')
    bindings=[]
    for alias in sorted(mapped_names):
        libs=[value for value in selected.values() if value['name'].removesuffix('.lib')==alias]
        if len(libs)!=1:
            print('FINAL_RUNTIME_MAP_ALIAS_PRIVATE_FACTS '+json.dumps(
                runtime_alias_diagnostic(alias,libs,selected.values(),mapped),sort_keys=True),flush=True)
        require(len(libs)==1,'FINAL_RUNTIME_MAP_ALIAS_INPUT_NOT_UNIQUE_OR_ABSENT')
        bindings.append({'alias':alias,'input':libs[0],'members':[member for name,member in mapped if name==alias]})
    return {'selected_installed_libraries':list(sorted(selected.values(),key=lambda row:(row['root'],row['relative_path']))),'map_runtime_alias_bindings':bindings,'unclassified_library_input_count':unknown,'input_path_count':len(paths)}

def observe_link_inputs(r,root,role,roots,known,map_path,ar):
    import msvc_verbose_link as verbose
    import rights_review_material as rights
    evidence=root/'evidence'
    rsp=locate(evidence/(role+'_link_inputs.rsp'))
    trace=locate(evidence/(role+'_artifacts.jsonl'))
    require(trace.stat().st_size<=verbose.MAX_DIAGNOSTIC,'FINAL_LINK_COMPILER_TRACE_SIZE')
    try:
        body=verbose.rust_verbose_diagnostic(trace.read_bytes(),cargo_target='relayhush-'+role)
        inspector_hash=sha(ar)
        def archive_reader(index,path):
            return r.run('final_runtime_archive_members_'+role+'_'+str(index),[ar,'t',path],seconds=60).read_bytes()
        proof=verbose.prove_runtime_link(role,rsp.read_bytes(),review.read(map_path),body,
            roots,known,archive_reader,rights.observe_local)
        require(sha(ar)==inspector_hash,'FINAL_RUNTIME_MEMBER_INSPECTOR_CHANGED')
    except (verbose.VerboseLinkError,rights.ReviewMaterialError,verbose.builder.BuildError) as exc:
        raise BuildError('FINAL_LINK_RUNTIME_ORIGIN '+str(exc)) from None
    result=proof['observed']
    # Preserve the original exact compiler stdout body and all archive listing
    # bytes in this held private evidence root. Only typed normalized text
    # projections are later eligible for the independent source-text review.
    with (evidence/(role+'_link_search.txt')).open('xb') as f:f.write(proof['verbose_raw'])
    for index,raw in enumerate(proof['archive_listings']):
        with (evidence/(role+'_runtime_archive_'+str(index)+'.txt')).open('xb') as f:f.write(raw)
    print('NOFFMPEG_FINAL_ACTUAL_LINK_INPUTS role='+role+' rsp_sha256='+sha(rsp)+
          ' rsp='+str(result['rsp_input_path_count'])+' search='+str(result['verbose_search_count'])+
          ' installed_libraries='+str(len(result['selected_installed_libraries']))+
          ' runtime_aliases='+str(len(result['map_runtime_alias_bindings']))+' no_export',flush=True)
    return result

def msvc_release_tools(vs):
    # Explicit actual Rust/MSVC linker identity, from the selected VS install's
    # documented default VCToolsVersion file, not ambient PATH or a guessed SDK.
    root=vs.resolve();version_file=locate(root/'VC/Auxiliary/Build/Microsoft.VCToolsVersion.default.txt')
    version=version_file.read_text(encoding='utf-8-sig').strip()
    require(re.fullmatch(r'14\.\d+\.\d+',version) is not None,'MSVC_DEFAULT_VERSION_REFUSED')
    tools=root/'VC/Tools/MSVC'/version/'bin/Hostx64/x64'
    require(tools.is_dir() and tools.resolve()==tools,'MSVC_SELECTED_TOOL_DIR_REFUSED')
    linker,dumpbin=locate(tools/'link.exe'),locate(tools/'dumpbin.exe')
    for exe in (linker,dumpbin):
        require(exe.resolve()==exe,'MSVC_SELECTED_TOOL_REDIRECTED')
        with exe.open('rb') as f:
            header=f.read(64);require(len(header)==64 and header[:2]==b'MZ','MSVC_PE_HEADER')
            offset=struct.unpack_from('<I',header,60)[0];f.seek(offset)
            require(f.read(6)==b'PE\x00\x00\x64\x86','MSVC_SELECTED_TOOL_NOT_X64')
    return linker,dumpbin

def msvc_link_input_preflight(r,linker):
    # LINK /? returns 1100 on the actual VS 17.14.29 runner. Only this
    # documented help command allows that exit, never a real link.
    help_out=r.run('msvc_link_input_report_help',[linker,'/?'],seconds=30,ok=(0,1100))
    help_text=(review.read(help_out)+review.read(r.root/'evidence/msvc_link_input_report_help.stderr')).upper()
    require('LINK [OPTIONS] [FILES] [@COMMANDFILE]' in help_text and '/LINKREPROFULLPATHRSP' in help_text,'FINAL_MSVC_LINK_INPUT_REPORT_UNSUPPORTED')
    fixture=r.root/'msvc-link-input-probe'
    fixture.mkdir()
    compiler=locate(linker.with_name('cl.exe'))
    require(compiler.resolve()==compiler,'MSVC_FIXTURE_COMPILER_REDIRECTED')
    (fixture/'entry.c').write_text('extern int fixture_other(void); int fixture_entry(void) { return fixture_other(); }\n',encoding='ascii')
    (fixture/'other.c').write_text('int fixture_other(void) { return 0; }\n',encoding='ascii')
    objects=[]
    for stem in ('entry','other'):
        obj=fixture/(stem+'.obj')
        r.run('msvc_link_probe_compile_'+stem,[compiler,'/nologo','/c','/TC','/GS-','/Zl','/Fo'+str(obj),fixture/(stem+'.c')],cwd=fixture,seconds=30)
        require(locate(obj).read_bytes()[:2]==b'\x64\x86','MSVC_FIXTURE_COFF_MACHINE')
        objects.append(obj)
    rsp=fixture/'inputs.rsp';pe=fixture/'probe.exe';map_file=fixture/'probe.map'
    r.run('msvc_link_probe',[linker,'/NOLOGO','/NODEFAULTLIB','/ENTRY:fixture_entry','/SUBSYSTEM:CONSOLE','/MACHINE:X64','/OUT:'+str(pe),'/MAP:'+str(map_file),'/LINKREPROFULLPATHRSP:'+str(rsp),*objects],cwd=fixture,seconds=30)
    raw=locate(pe).read_bytes()
    require(len(raw)>64 and raw[:2]==b'MZ' and raw[struct.unpack_from('<I',raw,60)[0]:][:6]==b'PE\x00\x00\x64\x86','MSVC_FIXTURE_PE_MACHINE')
    inputs=read_link_input_report(locate(rsp).read_bytes())
    require(len(inputs)==2 and {str(PureWindowsPath(x)).lower() for x in inputs}=={str(PureWindowsPath(x)).lower() for x in objects},'MSVC_FIXTURE_LINK_INPUT_SET')
    require(locate(map_file).stat().st_size>0,'MSVC_FIXTURE_LINK_MAP_MISSING')
    return fixture,rsp,map_file

SERVER_RUSTFLAGS='-C target-feature=+crt-static'

def check_server_crt(dependents, imports):
    import verify_pe_imports
    names=verify_pe_imports.verify(dependents,imports)
    require(not any(dll[:-4] in verify_pe_imports.CRT or dll.startswith(('api-ms-win-crt-','ext-ms-win-crt-'))
                    for dll in names),'SERVER_DYNAMIC_CRT_IMPORT')

def build_separate_server(r,root,project,cargo,opts,dumpbin,*,capture_inputs=False):
    evidence=root/'evidence';server_target=root/'server-cargo-target'
    require(not server_target.exists(),'SERVER_CARGO_TARGET_NOT_FRESH')
    saved=r.env.copy()
    try:
        r.env.pop('LK_CUSTOM_WEBRTC',None)
        r.env.update(RUSTFLAGS=SERVER_RUSTFLAGS,CARGO_TARGET_DIR=str(server_target),CARGO_BUILD_BUILD_DIR=str(server_target))
        server_map=evidence/'server.map'
        link_args=['--message-format=json','--','-C','link-arg=/MAP:'+str(server_map)]
        if capture_inputs:link_args+=['-C','save-temps=yes','-W','linker-messages','-W','linker-info','-C','link-arg=/VERBOSE:LIB','-C','link-arg=/LINKREPROFULLPATHRSP:'+str(evidence/'server_link_inputs.rsp')]
        trace=r.run('server_link',cargo+['rustc','-p','relayhush-server','--bin','relayhush-server','--no-default-features','--features','sfu-gateway']+opts+link_args,cwd=project,seconds=20*60)
        shutil.copy2(trace,evidence/'server_artifacts.jsonl')
        server_exe=locate(server_target/TARGET/'release/relayhush-server.exe')
        headers=r.run('server_headers',[dumpbin,'/HEADERS',server_exe],seconds=120)
        require(re.search(r'8664 machine \(x64\)',review.read(headers)) is not None,'SERVER_PE_NOT_X64')
        deps=r.run('server_dependents',[dumpbin,'/DEPENDENTS',server_exe],seconds=120)
        imports=r.run('server_imports',[dumpbin,'/IMPORTS',server_exe],seconds=120)
        check_server_crt(review.read(deps),review.read(imports))
        body=review.read(locate(server_map))+'\n'+review.read(imports)+'\n'+review.read(deps)
        require(not re.search(r'(?i)(webrtc\.lib|libwebrtc|livekit[-_]|ffmpeg|openh264|avcodec|avformat|avutil|libvpx|libaom|dav1d|g\.?722)',body),'SERVER_NATIVE_MEDIA_REFERENCE')
        print('NOFFMPEG_SERVER_SEPARATE_PE_SCREENED exe_sha256='+sha(server_exe)+' map_sha256='+sha(server_map),flush=True)
    finally:
        r.env.clear();r.env.update(saved)
def collect_candidate_review(r,root,project,py):
    evidence=root/'evidence';audit=root/'source-review'
    checkout(r,audit,'https://github.com/paintdrip/relayhush.git',AUDIT_SHA,'source_review')
    r.env['RUSTUP_TOOLCHAIN']=RUST
    try:
        result=r.run('source_review_collect',[py,audit/'tools/native-notices/native_package_evidence.py','collect','--project',project,'--build-root',root,'--output',root.parent/(root.name+'-private-review'),'--gn-json',evidence/'gn-default.json','--emit-public-source-summary'],cwd=audit,seconds=15*60,ok=(0,1))
        lines=review.read(result).splitlines()
        # Collector emits only reviewed public-source metadata here, never raw compiler paths or executable bytes.
        for line in lines:
            if line.startswith(('NATIVE_REVIEW_GRAPH_SUMMARY ','NATIVE_REVIEW_HEADINGS ','NATIVE_REVIEW_NOTICE ','NATIVE_REVIEW_GN_LABEL ','NATIVE_REVIEW_GN_SOURCE ','NATIVE_REVIEW_EVIDENCE_HASHES ','NATIVE_DISTRIBUTION_DIAGNOSTIC ')):
                print(line,flush=True)
        require(any(line.startswith('NATIVE_DISTRIBUTION_DIAGNOSTIC ') for line in lines),'SOURCE_REVIEW_DIAGNOSTIC_NOT_OBSERVED')
        print('NOFFMPEG_INDEPENDENT_DISTRIBUTION_REVIEW_DIAGNOSTIC_ONLY; no approval or upload',flush=True)
    finally:
        r.env.pop('RUSTUP_TOOLCHAIN',None)

def manifests(out,graph,default):
    review.check_args(review.read(out/'args.gn'));review.check_graph(review.read(graph));review.check_graph(review.read(default))
    review.check_ninja(review.read(locate(out/'obj/webrtc.ninja')))
    desk=review.read(locate(out/'obj/modules/desktop_capture/desktop_capture.ninja'));review.clean(desk,'desktop_capture.ninja');review.require(not review.MACROS.search(desk),'desktop macro')

def link_both_and_inspect(r,root,source_project,project,cargo,opts,dumpbin,msvc_link,src,target,artifact,temp,ar,map_path):
    """Shared link input observation. Never executes either linked application."""
    build_separate_server(r,root,project,cargo,opts,dumpbin,capture_inputs=True)
    rust_root_info=r.run('final_rust_sysroot',['rustc','+'+RUST,'--print','sysroot'],cwd=project,seconds=30)
    rust_root=Path(review.read(rust_root_info).strip()).resolve()
    input_roots={'msvc':msvc_link.parents[3],'windows-sdk':(Path(os.environ['ProgramFiles(x86)'])/'Windows Kits/10/Lib').resolve(),'clang':(src/'third_party/llvm-build/Release+Asserts').resolve(),'rust-toolchain':rust_root}
    # Path aliases are private build inputs, never part of the public
    # artifact. The complete review projection rehashes each RSP file.
    review_roots={**input_roots,'desktop-target':target.resolve(),'server-target':(root/'server-cargo-target').resolve(),
        'sdk':artifact.resolve(),'build':root.resolve(),'source':source_project.resolve(),'staged-source':project.resolve(),
        'cargo-home':Path(r.env.get('CARGO_HOME',str(Path.home()/'.cargo'))).resolve(),'scratch':Path(r.env.get('TEMP',str(temp))).resolve()}
    if temp.resolve()!=review_roots['scratch']:review_roots['runner-temp']=temp.resolve()
    held_inputs={'desktop':observe_link_inputs(r,root,'desktop',input_roots,review_roots,map_path,ar),
                 'server':observe_link_inputs(r,root,'server',input_roots,review_roots,root/'evidence/server.map',ar)}
    return held_inputs,review_roots

def main(*,final_mode=False,absolute_deadline=None,staged_project=None,archive_diagnostic=False,private_link=False):
    try:
        require(not archive_diagnostic or (not final_mode and staged_project is None),'ORDINARY_ARCHIVE_CANNOT_ENTER_FINAL_SCOPE')
        require(not private_link or (not final_mode and not archive_diagnostic and staged_project is None),'PRIVATE_LINK_ROLE_CANNOT_ENTER_HISTORICAL_SCOPE')
        linked_mode=final_mode or private_link
        if private_link:
            from v021_private_link import verify_build_handoff
            source_project,staged_project=verify_build_handoff()
        elif archive_diagnostic:source_project=verify_archive_diagnostic_checkout(os.environ,sys.platform)
        else:
            scope(os.environ,sys.platform,final_mode=final_mode);source_project=Path(os.environ['GITHUB_WORKSPACE']).resolve()
        temp=Path(os.environ['RUNNER_TEMP']).resolve()
        project=staged_project.resolve() if staged_project is not None else source_project
        require(not linked_mode or (staged_project is not None and project.is_dir() and project!=source_project and project.is_relative_to(source_project.parent)),'FINAL_STAGED_PARTICIPANT_SOURCE_REQUIRED')
        require(gib(project)>=60 and gib(temp)>=8,'FRESH_RUNNER_DISK');run_id=os.environ['GITHUB_RUN_ID'];require(re.fullmatch(r'\d+',run_id) is not None,'RUN_ID_INVALID')
        root=artifact_root(source_project,run_id,fresh=True);root.mkdir();(root/'evidence').mkdir()
        if archive_diagnostic:
            with (root/'evidence/ordinary-archive-scope.json').open('x',encoding='utf-8') as receipt:json.dump(archive_diagnostic_receipt(source_project,os.environ),receipt,sort_keys=True)
        if private_link:
            from v021_private_link import private_builder_env
            r=Runner(root,temp,private_builder_env(os.environ))
        else:r=Runner(root,temp,clean_env(os.environ));
        if absolute_deadline is not None:r.end=min(r.end,absolute_deadline)
        if archive_diagnostic:r.end=min(r.end,time.monotonic()+70*60)
        scripts=source_project/'scripts';sdk=root/'sdk';depot=root/'depot';py=Path(sys.executable)
        patch_file=source_project/'tools/native-sdk/patches/no-g722-builtins.patch';shader_check=None
        if linked_mode:
            from check_gpui_candidate_tools import canonical_tools
            revision=(__import__('v021_private_link').PRODUCT if private_link else os.environ['EXPECTED_PROJECT_SHA'])
            patch_file,shader_check=canonical_tools(source_project,project,revision)

        if private_link:
            from v021_private_link import mark_phase
            mark_phase('SDK')
        ar,nm,inspector_pins=inspector_preflight(r,Path(os.environ['ProgramFiles']))
        print(f'NOFFMPEG_SOURCE_PINS sdk={SDK_SHA} webrtc={WEBRTC_SHA} depot={DEPOT_SHA} deps_sha256={DEPS_SHA}',flush=True)
        checkout(r,sdk,SDK_URL,SDK_SHA,'sdk');checkout(r,depot,DEPOT_URL,DEPOT_SHA,'depot');r.run('prepare',[py,scripts/'prepare_checkout.py',sdk])
        work=sdk/'webrtc-sys/libwebrtc';src=work/'src';out=src/'out-rh-nf';artifact=root/'custom-sdk'
        vswhere=locate(Path(os.environ['ProgramFiles(x86)'])/'Microsoft Visual Studio/Installer/vswhere.exe')
        vs_out=r.run('vs_install',[vswhere,'-latest','-products','*','-version','[17.0,18.0)','-requires','Microsoft.VisualStudio.Component.VC.Tools.x86.x64','-property','installationPath'],seconds=30)
        vs=Path(vs_out.read_text(encoding='utf-8-sig').strip());require(vs.is_dir(),'VS_NOT_FOUND')
        if linked_mode:
            msvc_link,msvc_dumpbin=msvc_release_tools(vs)
            msvc_link_input_preflight(r,msvc_link)
            print('NOFFMPEG_FINAL_LINK_INPUT_REPORT_SUPPORTED',flush=True)
        r.env=gn_build_environment(r.env,depot,vs)
        gclient=locate(depot/'gclient.bat')
        help_output=r.run('gclient_help',[gclient,'help','sync'],cwd=work,seconds=240);help_text=review.read(help_output);require('--jobs' in help_text and '--no-history' in help_text,'UNVERIFIED_GCLIENT_FLAGS')
        r.run('gclient_sync',[gclient,'sync','-D','--no-history','--jobs','4'],cwd=work,seconds=40*60)
        check_head(r,depot,DEPOT_SHA,'depot_after_sync');r.run('verify_source',[py,scripts/'prepare_checkout.py',sdk,'--verify-synced-source'])
        rev=r.run('gclient_revinfo',[gclient,'revinfo','-a'],cwd=work,seconds=120);require(rev.stat().st_size>500,'GCLIENT_REVINFO_INCOMPLETE');print('NOFFMPEG_REVINFO_SHA256 '+sha(rev),flush=True)
        for idx,(dep,commit) in enumerate(PINNED_DEPS.items()):check_head(r,src/dep,commit,f'git_dep_{idx}')
        require('git_revision:'+GN_REV in review.read(src/'DEPS'),'GN_MISSING_FROM_PINNED_DEPS')
        gn=synced_gn(src);gn_info=r.run('gn_version',[gn,'--version'],cwd=src,seconds=30)
        version=gn_revision(review.read(gn_info));print(f'NOFFMPEG_GN revision={version} sha256={sha(gn)} relative={gn.relative_to(src.resolve()).as_posix()}',flush=True)
        depot_found=r.run('verify_license_depot',[py,src/'build/find_depot_tools.py'],cwd=src,seconds=30)
        require(Path(depot_found.read_text(encoding='utf-8-sig').strip()).resolve()==(src/'third_party/depot_tools').resolve(),'LICENSE_DEPOT_PIN_MISMATCH')
        build_timestamp,lastchange_pins=prepare_pinned_lastchange(r,src,py)
        for patch in PATCHES:
            path=locate(work/'patches'/f'{patch}.patch');print(f'NOFFMPEG_PATCH {patch} sha256={sha(path)}',flush=True)
            r.run('patch_check_'+patch,['git','apply','--check','--ignore-space-change','--ignore-whitespace',path],cwd=src,seconds=30)
            r.run('patch_'+patch,['git','apply','--ignore-space-change','--ignore-whitespace','--whitespace=nowarn',path],cwd=src,seconds=30)
        apply_g722_exclusion(r,src,patch_file)
        diff=r.run('patched_diff',['git','diff','--binary'],cwd=src,seconds=60);require(diff.stat().st_size>0,'PATCH_DIFF_EMPTY');print('NOFFMPEG_PATCH_DIFF_SHA256 '+sha(diff),flush=True)
        shutil.copy2(locate(src/'.vpython3'),work/'.vpython3');out.mkdir();shutil.copy2(locate(work/'relayhush-noffmpeg.args.gn'),out/'args.gn')
        r.run('gn_gen',[gn,'gen',out,'--root='+str(src),'--fail-on-unused-args'],cwd=work,seconds=300)
        link_timestamp_count=check_generated_link_timestamps(out,build_timestamp)
        require(all(sha(path)==digest for path,digest in lastchange_pins.items()),'LASTCHANGE_CHANGED_DURING_GN')
        print(f'NOFFMPEG_GENERATED_LINK_TIMESTAMPS verified={link_timestamp_count} build_epoch={build_timestamp}',flush=True)
        eff=r.run('gn_args',[gn,'args',out,'--list','--short'],cwd=src,seconds=120);print('NOFFMPEG_EFFECTIVE_ARGS_SHA256 '+sha(eff),flush=True)
        graph=r.run('gn_webrtc_deps',[gn,'desc',out,'//:webrtc','deps','--all'],cwd=src,seconds=120)
        default=r.run('gn_default_deps',[gn,'desc',out,'//:default','deps','--all'],cwd=src,seconds=120)
        verify_g722_source_files(src,post=True)
        manifests(out,graph,default);print('NOFFMPEG_GN_CLOSURES_SCREENED webrtc_sha256='+sha(graph)+' default_sha256='+sha(default)+f' webrtc_targets={len(re.findall(r"^ *//",review.read(graph),re.M))} default_targets={len(re.findall(r"^ *//",review.read(default),re.M))} opus=present vp8=present ffmpeg_openh264_g722=not_identified',flush=True)
        gn_json=r.run('gn_default_json',[gn,'desc','--format=json',out,'*'],cwd=src,seconds=180)
        graph_text=review.read(gn_json)
        active_labels=review.verify_gn_json_closure(graph_text,review.read(default))
        graph_data=json.loads(graph_text)
        shutil.copy2(gn_json,root/'evidence/gn-default.json');print(f'NOFFMPEG_GN_JSON_TARGETS generated_count={len(graph_data)} active_default_count={len(active_labels)} sha256={sha(gn_json)}',flush=True)
        ninja=locate(src/'third_party/ninja/ninja.exe');clangdir=src/'third_party/llvm-build/Release+Asserts/bin';clang=locate(clangdir/'clang-cl.exe')
        for label,tool in [('ninja',ninja),('clang',clang)]:
            info=r.run(label+'_version',[tool,'--version'],seconds=30);print(f'NOFFMPEG_TOOL {label} sha256={sha(tool)}',flush=True)
            if label in ('clang','ninja'):print('NOFFMPEG_TOOL_VERSION '+info.read_text(encoding='utf-8',errors='replace').splitlines()[0][:200],flush=True)
        protoc_limit=min(15*60,r.end-time.monotonic()-(10 if archive_diagnostic else 55)*60);require(protoc_limit>0,'INSUFFICIENT_PROTOC_BUDGET')
        r.run('ninja_protoc',[ninja,'-C',out,'-j','4','protoc.exe'],cwd=src,seconds=protoc_limit)
        protoc=locate(out/'protoc.exe');actual_protoc_epoch=check_protoc_pe_timestamp(protoc,build_timestamp)
        print(f'NOFFMPEG_PROTOC_PE_TIMESTAMP epoch={actual_protoc_epoch} sha256={sha(protoc)}',flush=True)
        limit=min(120*60,r.end-time.monotonic()-(8 if archive_diagnostic else 35)*60);require(limit>0,'INSUFFICIENT_REMAINING_BUDGET');r.run('ninja_build',[ninja,'-C',out,'-j','4',':default'],cwd=src,seconds=limit)
        r.run('generate_licenses',[py,src/'tools_webrtc/libs/generate_licenses.py','--target',':default',out,out],cwd=src,seconds=300)
        (artifact/'lib').mkdir(parents=True);(artifact/'include').mkdir()
        for source,dest in [(out/'obj/webrtc.lib',artifact/'lib/webrtc.lib'),(out/'args.gn',artifact/'args.gn'),(out/'obj/webrtc.ninja',artifact/'webrtc.ninja'),(out/'obj/modules/desktop_capture/desktop_capture.ninja',artifact/'desktop_capture.ninja'),(out/'LICENSE.md',artifact/'LICENSE.md')]:shutil.copy2(locate(source),dest)
        r.run('copy_sdk_headers',['robocopy.exe',src,artifact/'include','*.h','*.inc','/S','/XJ','/XD','.git','/R:0','/W:0','/NFL','/NDL','/NJH','/NJS'],seconds=420,ok=tuple(range(8)))
        locate(artifact/'include/api/peer_connection_interface.h');lib=artifact/'lib/webrtc.lib';require(lib.stat().st_size>1_000_000,'ARCHIVE_MISSING')
        require(all(sha(tool)==digest for tool,digest in inspector_pins.items()),'INSPECTOR_BYTES_CHANGED')
        members=inspection_run(r,'archive_members',[ar,'t',lib],seconds=240);symbols=inspection_run(r,'archive_symbols',[nm,'--defined-only','--extern-only',lib],seconds=240)
        demangled=inspection_run(r,'archive_demangled_symbols',[nm,'--defined-only','--extern-only','--demangle',lib],seconds=240)
        undefined=inspection_run(r,'archive_undefined_symbols',[nm,'--undefined-only','--extern-only',lib],seconds=240)
        member_text=review.read(members);symbol_text=review.read(symbols);notice_text=review.read(artifact/'LICENSE.md')
        archive_digest=sha(lib);notice_digest=sha(artifact/'LICENSE.md')
        print('NOFFMPEG_ARCHIVE_OBSERVED unscreened sha256='+archive_digest+' notice_sha256='+notice_digest+f' bytes={lib.stat().st_size} members={len(member_text.splitlines())} symbol_lines={len(symbol_text.splitlines())}',flush=True)
        report_symbol_blockers(out,src,symbol_text)
        review.check_objects(member_text);print('NOFFMPEG_ARCHIVE_MEMBERS_SCREENED',flush=True)
        headings=re.findall(r'^# ([a-zA-Z0-9_.-]+)\s*$',notice_text,re.M);print('NOFFMPEG_NATIVE_NOTICE_HEADINGS '+','.join(headings[:80]),flush=True)
        review.check_license(notice_text);print('NOFFMPEG_GENERATED_NOTICES_SCREENED',flush=True)
        verify_g722_source_files(src,post=True)
        review.verify_codec_list_provenance(src,out)
        review.verify_g722_protocol_provenance(src,out)
        reviewed_g722=review.verify_g722_metadata_demangle(symbol_text,review.read(demangled))
        reviewed=review.verify_codec_list_demangle(symbol_text,review.read(demangled))
        for symbol in sorted(reviewed):print('NOFFMPEG_CODEC_LIST_REVIEW '+json.dumps({'raw':symbol,'demangled':review.CODEC_LIST_DEMANGLED[symbol],'member':'codec_vendor.obj','origin':'pc/codec_vendor.cc'},sort_keys=True),flush=True)
        print('NOFFMPEG_CODEC_LIST_SOURCE_PINS '+json.dumps(review.CODEC_LIST_SOURCES,sort_keys=True),flush=True)
        review.check_symbols(symbol_text,reviewed=reviewed,g722_reviewed=reviewed_g722)
        undefined_text=review.read(undefined)
        report_symbol_blockers(out,src,undefined_text,'undefined')
        protocol_undefined=review.observed_g722_undefined(undefined_text)
        review.check_undefined_symbols(undefined_text,reviewed=reviewed,g722_reviewed=reviewed_g722)
        protocol={'status':'exact-passive-static-protocol-data-only','source_pins':review.G722_PROTOCOL_SOURCE_PINS,'defined':review.observed_g722_data_rows(symbol_text,review.read(demangled)),'undefined':protocol_undefined}
        (root/'evidence/g722_protocol_metadata.json').write_text(json.dumps(protocol,sort_keys=True,indent=2)+'\n',encoding='utf-8')
        for row in protocol['defined']:print('NOFFMPEG_G722_PROTOCOL_METADATA_REVIEW '+json.dumps(row,sort_keys=True),flush=True)
        for row in protocol_undefined:print('NOFFMPEG_G722_PROTOCOL_UNDEFINED_REVIEW '+json.dumps(row,sort_keys=True),flush=True)
        print('NOFFMPEG_G722_PROTOCOL_SOURCE_PINS '+json.dumps(review.G722_PROTOCOL_SOURCE_PINS,sort_keys=True),flush=True)
        print(f'NOFFMPEG_UNDEFINED_EXTERNALS_SCREENED lines={len(undefined_text.splitlines())} sha256={sha(undefined)}',flush=True)
        print('NOFFMPEG_ARCHIVE_SCREENED sha256='+archive_digest+' notice_sha256='+notice_digest+f' bytes={lib.stat().st_size} members={len(member_text.splitlines())} symbol_lines={len(symbol_text.splitlines())}',flush=True)
        r.run('rust_toolchain',['rustup','toolchain','install',RUST,'--profile','minimal','--target',TARGET],cwd=project,seconds=300)
        ver=r.run('rustc_version',['rustc','+'+RUST,'-Vv'],cwd=project,seconds=30);require(RUST_COMMIT in review.read(ver),'RUST_PIN_MISMATCH')
        if final_mode:
            import final_evidence_preflight as prereq
            _,rust_root=prereq.rust_version_and_root(r.env);prereq.rust_notice_files(rust_root)
        if archive_diagnostic:
            # This bounded ordinary branch ends here: no production desktop,
            # server, install stage, reviewer refs or binary export. Both real
            # archive/member and graph checks run on the SAME held custom SDK.
            args=[py,scripts/'probe_final_cargo_path.py','--custom-sdk',artifact,'--custom-source-root',src,'--custom-gn-out',out]
            bundle_log=r.run('ordinary_custom_rust_bundle',args,cwd=source_project,seconds=300,ok=(0,1))
            bundle_lines=review.read(bundle_log).splitlines()
            for line in bundle_lines:
                if line.startswith(('RH_FINAL_PATH_FIXTURE_ACTUAL ','RH_FINAL_PATH_FIXTURE_VERIFIED_ACTUAL_CARGO_ARTIFACT','NOFFMPEG_SOURCE_BOUND_BUNDLE_MEMBER ','RH_CUSTOM_TINY_RUST_BUNDLE_PROVEN ','RH_CUSTOM_TINY_RUST_BUNDLE_BLOCKED ')):print(line,flush=True)
            # Reproduce the final independent collector's clean child env,
            # not the builder's mutable depot/VS environment.
            private=Runner(root,temp,clean_env(os.environ));private.end=r.end
            private.env.update(RUSTUP_TOOLCHAIN=RUST,LK_CUSTOM_WEBRTC=str(artifact.resolve()),CARGO_TARGET_DIR=str(root/'cargo-target'),CARGO_BUILD_BUILD_DIR=str(root/'cargo-target'),RUSTFLAGS='-C target-feature=+crt-static',CARGO_PROFILE_RELEASE_DEBUG='0',CARGO_INCREMENTAL='0')
            diagnostic_log=private.run('ordinary_custom_archive_graph',[py,scripts/'probe_custom_archive_graph.py','--root',root],cwd=source_project,seconds=min(20*60,max(1,int(private.end-time.monotonic()))),ok=(0,1))
            diagnostic_lines=review.read(diagnostic_log).splitlines()
            for line in diagnostic_lines:
                if line.startswith(('RH_CUSTOM_ARCHIVE_','RH_CUSTOM_GN_','NATIVE_REVIEW_NATIVE_GRAPH_STAGE ')):print(line,flush=True)
            require(all(sha(tool)==digest for tool,digest in inspector_pins.items()),'INSPECTOR_BYTES_CHANGED')
            require(any(line.startswith('RH_CUSTOM_TINY_RUST_BUNDLE_PROVEN ') for line in bundle_lines) and any(line.startswith('RH_CUSTOM_ARCHIVE_GRAPH_DIAGNOSTIC_COMPLETE ') for line in diagnostic_lines),'ORDINARY_CUSTOM_ARCHIVE_DIAGNOSTIC_BLOCKED')
            print('ORDINARY_CUSTOM_ARCHIVE_ONLY_PASS no_native_artifact no_desktop_server_runtime no_review_or_release',flush=True);return 0
        if private_link:mark_phase('LINK_DESKTOP')
        target=root/'cargo-target';require(not target.exists(),'CARGO_TARGET_NOT_FRESH');r.env.update(LK_CUSTOM_WEBRTC=str(artifact.resolve()),CARGO_TARGET_DIR=str(target),CARGO_BUILD_BUILD_DIR=str(target),RUSTFLAGS='-C target-feature=+crt-static',CARGO_PROFILE_RELEASE_DEBUG='0',CARGO_INCREMENTAL='0')
        cargo=['cargo','+'+RUST];opts=['--locked','--release','--target',TARGET];map_path=root/'evidence/relayhush-desktop.map';exe=target/TARGET/'release/relayhush-desktop.exe'
        feature_args=FINAL_FEATURE_ARGS if linked_mode else 'voice-vp8-only'
        # Preserve both frozen scopes independently of the workspace's normal renderer.
        desktop_opts=opts+['--no-default-features']
        if linked_mode:
            r.env['CARGO_TARGET_X86_64_PC_WINDOWS_MSVC_LINKER']=str(msvc_link)
            print('NOFFMPEG_FINAL_EXPLICIT_LINKER sha256='+sha(msvc_link)+' msvc_version='+msvc_link.parents[3].name,flush=True)

        if linked_mode:
            metadata=r.run('desktop_metadata',cargo+['metadata','--locked','--format-version','1','--manifest-path',project/'crates/desktop/Cargo.toml','--no-default-features','--features',feature_args,'--filter-platform',TARGET],cwd=project,seconds=300)
            review.staged_webrtc_package_id(review.read(metadata),project)
            shutil.copy2(metadata,root/'evidence/desktop_cargo_metadata.json')
        desktop_link_args=['--message-format=json','--','-C','link-arg=/MAP:'+str(map_path)]
        if linked_mode:desktop_link_args+=['-C','save-temps=yes','-W','linker-messages','-W','linker-info','-C','link-arg=/VERBOSE:LIB','-C','link-arg=/LINKREPROFULLPATHRSP:'+str(root/'evidence/desktop_link_inputs.rsp')]
        desktop_trace=r.run('desktop_link',cargo+['rustc','-p','relayhush-desktop','--bin','relayhush-desktop','--features',feature_args]+desktop_opts+desktop_link_args,cwd=project,seconds=25*60);locate(exe);locate(map_path)
        shutil.copy2(desktop_trace,root/'evidence/desktop_artifacts.jsonl')
        found=r.run('locate_dumpbin',[vswhere,'-latest','-products','*','-version','[17.0,18.0)','-requires','Microsoft.VisualStudio.Component.VC.Tools.x86.x64','-find','VC\\Tools\\MSVC\\**\\bin\\Hostx64\\x64\\dumpbin.exe'],seconds=30)
        paths=[Path(line) for line in found.read_text(encoding='utf-8-sig').splitlines() if line.strip()];require(bool(paths),'DUMPBIN_MISSING');dumpbin=msvc_dumpbin if linked_mode else locate(paths[0])
        pe=r.run('pe_headers',[dumpbin,'/HEADERS',exe],seconds=120);require(re.search(r'8664 machine \(x64\)',review.read(pe)) is not None,'PE_NOT_X64')
        deps=r.run('pe_dependents',[dumpbin,'/DEPENDENTS',exe],seconds=120);imports=r.run('pe_imports',[dumpbin,'/IMPORTS',exe],seconds=120)
        combined=root/'evidence/pe-imports-and-dependents.txt';combined.write_bytes(deps.read_bytes()+b'\n'+imports.read_bytes())
        require(all(sha(tool)==digest for tool,digest in inspector_pins.items()),'INSPECTOR_BYTES_CHANGED')
        dlls=sorted(set(x.lower() for x in re.findall(r'(?i)\b[a-z0-9_.-]+\.dll\b',review.read(combined))));require(bool(dlls),'NO_PE_DLL_NAMES')
        if linked_mode:
            r.run('gpui_linked_shaders',[sys.executable,'-B',shader_check,'--target',target,'--exe',exe,'--report',root/'evidence/gpui-linked-shaders.json'],cwd=project,seconds=90)
            r.run('gpui_shader_compiler_binding',[sys.executable,'-B',source_project/'scripts/shader_compiler_binding.py',
                '--target',target,'--exe',exe,'--trace',root/'evidence/desktop_artifacts.jsonl',
                '--held',root/'evidence/gpui-linked-shaders.json','--output',root/'evidence/gpui-shader-compiler-binding.json','--release'],cwd=project,seconds=180)
        print('NOFFMPEG_PE_OBSERVED unscreened exe_sha256='+sha(exe)+' map_sha256='+sha(map_path)+' imports_sha256='+sha(combined)+f' bytes={exe.stat().st_size}',flush=True)
        print('NOFFMPEG_PE_IMPORT_NAMES '+','.join(dlls[:120]),flush=True)
        map_count,map_rows=review.forbidden_map_findings(review.read(map_path))
        if map_count:
            print(f'NOFFMPEG_MAP_RAW_MATCHES count={map_count} reported={len(map_rows)}',flush=True)
            for row in map_rows:print('NOFFMPEG_MAP_RAW_MATCH '+json.dumps(row,ensure_ascii=True,sort_keys=True),flush=True)
        verify_args=[py,scripts/'verify_noffmpeg.py','--sdk',artifact,'--gn-deps',graph,'--gn-default-deps',default,'--gn-json',root/'evidence/gn-default.json','--llvm-ar',ar,'--llvm-nm',nm,'--source-root',src,'--gn-out',out,'--cargo-artifacts',root/'evidence/desktop_artifacts.jsonl','--cargo-target',target,'--map',map_path,'--imports',combined]
        if linked_mode:verify_args+=['--cargo-metadata',root/'evidence/desktop_cargo_metadata.json','--staged-project',project]
        r.run('final_evidence_screen',verify_args,cwd=project,seconds=600)
        require(all(sha(tool)==digest for tool,digest in inspector_pins.items()),'INSPECTOR_BYTES_CHANGED')
        print('NOFFMPEG_PE_SCREENED exe_sha256='+sha(exe)+' map_sha256='+sha(map_path)+' imports_sha256='+sha(combined)+f' bytes={exe.stat().st_size}',flush=True)
        if private_link:
            mark_phase('LINK_SERVER')
            held_inputs,_=link_both_and_inspect(r,root,source_project,project,cargo,opts,dumpbin,msvc_link,src,target,artifact,temp,ar,map_path)
            mark_phase('INSPECT')
            from v021_private_link import finish_link_only
            finish_link_only(r,root,source_project,project,held_inputs,archive_digest,notice_digest)
            return 0
        sc=r.run('desktop_self_check',[exe,'--self-check'],cwd=project,seconds=30);require('native voice compiled: true | OS: windows' in review.read(sc),'SELF_CHECK_MISMATCH')
        if final_mode:check_final_self_check(review.read(sc))
        if final_mode:
            held_inputs,review_roots=link_both_and_inspect(r,root,source_project,project,cargo,opts,dumpbin,msvc_link,src,target,artifact,temp,ar,map_path)
            import msvc_license_identity as legal
            installed_legal=legal.observe(vswhere,vs,msvc_link.parents[3],r.env)
            print('MSVC_INSTALLED_LICENSE_IDENTITY '+json.dumps(installed_legal,sort_keys=True)+' factual_only',flush=True)
            observed={'status':'actual-tools-observed-not-runtime-legal-clearance','msvc_linker':{'version':msvc_link.parents[3].name,'sha256':sha(msvc_link)},'msvc_dumpbin_sha256':sha(dumpbin),'msvc_installation':installed_legal,'clang_sha256':sha(clang),'ninja_sha256':sha(ninja),'gn_sha256':sha(gn),'rustc_commit':RUST_COMMIT,'inspector_sha256':{path.name:digest for path,digest in inspector_pins.items()},'link_inputs':held_inputs,'desktop_features':FINAL_FEATURE_ARGS,'desktop_rustflags':'-C target-feature=+crt-static','server_rustflags':SERVER_RUSTFLAGS,'target':TARGET}
            (root/'evidence/native_toolchain_observed.json').write_text(json.dumps(observed,sort_keys=True,indent=2)+'\n',encoding='utf-8')
            (root/'evidence/rights-private-roots.json').write_text(json.dumps({k:str(v) for k,v in sorted(review_roots.items())},sort_keys=True)+'\n',encoding='utf-8')
        cg=r.run('cargo_graph',cargo+['tree','--locked','--target',TARGET,'-p','relayhush-desktop','--features',feature_args,'-e','normal,build','--prefix','none','--no-default-features'],cwd=project,seconds=90);print('NOFFMPEG_CARGO_GRAPH_SHA256 '+sha(cg),flush=True)
        media_args=cargo+['test','-p','relayhush-media','--features','sfu,vp8-only-screen']+opts
        # Compile all sources/tests, but execute only the reviewed local
        # policy/synthetic-track suite. No --ignored RTC/SFU/DM transport.
        r.run('native_media_compile_all',media_args+['--no-run'],cwd=project,seconds=15*60)
        local_targets=['--lib','--test','direct_policy','--test','policy','--test','quality','--test','screen_delivery']
        mt=r.run('native_media_tests',media_args+local_targets,cwd=project,seconds=8*60)
        results=re.findall(r'test result: ok\. (\d+) passed; 0 failed;',review.read(mt));require(sum(map(int,results))>0,'NATIVE_TESTS_NOT_OBSERVED')
        local_track_tests=('native_pcm_source_reaches_native_track_sink','native_video_source_reaches_bounded_native_track_sink','native_app_audio_stereo_source_preserves_distinct_channels','native_encoder_runtime_reports_software_baseline')
        for index,name in enumerate(local_track_tests):
            track=r.run('native_local_track_'+str(index),media_args+['--test','sfu_lab','--',name,'--exact'],cwd=project,seconds=120)
            require('test result: ok. 1 passed; 0 failed;' in review.read(track),'NATIVE_LOCAL_SYNTHETIC_TRACK_TEST_NOT_OBSERVED')
        print('NOFFMPEG_NATIVE_LOCAL_TESTS_PASSED '+str(sum(map(int,results))+len(local_track_tests)),flush=True)
        ct=r.run('custom_codec_capability',cargo+['test','-p','relayhush-media','--features','sfu,vp8-only-screen','--test','noffmpeg_candidate']+opts+['--','custom_sdk_raw_vp8_and_opus_without_h26x','--ignored','--exact','--nocapture'],cwd=project,seconds=300)
        ct_text=review.read(ct);require('custom_sdk_raw_vp8_and_opus_without_h26x' in ct_text and 'NOFFMPEG_CANDIDATE_CAPABILITIES_VERIFIED' in ct_text and 'NOFFMPEG_CANDIDATE_G722_NOT_ADVERTISED' in ct_text and 'test result: ok. 1 passed; 0 failed;' in ct_text,'CUSTOM_CAPABILITY_TEST_NOT_OBSERVED');print('NOFFMPEG_CANDIDATE_CAPABILITIES_VERIFIED; raw Software/Auto VP8, no H26x; Opus send/receive, no G.722 advertisement, VP8 receive; 1 passed; 0 failed',flush=True)
        run_candidate_opus_loopback(r,project,cargo,opts)
        # A distinct server build and independent source inventory are diagnostic only.
        # Neither produces distributable artifacts or grants legal clearance.
        if not final_mode:
            build_separate_server(r,root,project,cargo,opts,dumpbin)
            collect_candidate_review(r,root,project,py)
        print('NOFFMPEG_BUILD_ONLY_PASS: linked Windows EXE, evidence screening and local native tests passed; not distribution or physical-device clearance',flush=True);return 0
    except (BuildError,review.ReviewError,OSError,UnicodeError,subprocess.SubprocessError,KeyError,ValueError) as e:
        print('NOFFMPEG_BUILD_ONLY_FAIL '+(str(e) if isinstance(e,(BuildError,review.ReviewError)) else type(e).__name__),flush=True);return 1
if __name__=='__main__':raise SystemExit(main())
