"""Only the explicit synthetic experiment uses this stage. No runtime override, observer or processing of PCM here."""
from pathlib import Path
import ast, hashlib, importlib.util, json, os, shutil, sys
HERE=Path(__file__).resolve().parent
def module(name,path):
    spec=importlib.util.spec_from_file_location(name,path);obj=importlib.util.module_from_spec(spec);spec.loader.exec_module(obj);return obj
before=module('fixed_gain_input_preflight',HERE.parent/'fixed-gain-member-preflight'/'prepare.py')
demand=before.require
GENTLE='da4839585e6da32f71bbe0ed07c881f1a5152ec78f803d80bf60b971d92b997c'
HEADER='4fce4a8256433f3a4b372d39c8bd7a6a81a65388540a445f3d9b05b83f37bf3a'
BEFORE="    except (ValueError,TypeError):raise LabError('FAIL_RESIDENT_SAME_TIME_COVERAGE') from None"
AFTER="""    except (ValueError,TypeError) as original_error:
        from rh_timing_failure import report
        try:report(observer,round(timer.origin*NS),secs,original_error)
        except (ValueError,TypeError,ArithmeticError):print('GPUI_WINDOW_COVERAGE_DETAIL_UNAVAILABLE',flush=True)
        raise LabError('FAIL_RESIDENT_SAME_TIME_COVERAGE') from None"""
def compose(fixed,kind):
    demand(kind in ('fixed-high','gentle') and before.digest(fixed)==before.FIXED,'known fixed-gain source required')
    if kind=='fixed-high':return fixed
    header=(HERE/'gentle_apm.h').read_bytes();demand(before.digest(header)==HEADER,'unexpected policy header')
    header=before.once(header,b'#pragma once\n',b'')
    inc=b'#include "livekit/peer_connection_factory.h"'
    s=before.once(fixed,inc,inc+b'\n'+header)
    s=before.once(s,b'std::make_unique<webrtc::BuiltinAudioProcessingBuilder>();',b'std::make_unique<rh_speech::Builder>();')
    demand(before.digest(s)==GENTLE,'unexpected candidate bytes');return s
def copy_normal(member,dest):
    demand(not dest.exists() and not dest.is_symlink(),'fresh normal fixture needed')
    src=member/'scripts'
    for k,h in before.HASH.items():demand(before.digest((src/k).read_bytes())==h,'fixed normal fixture required')
    demand(not any(p.is_symlink() for p in src.rglob('*')),'source must be regular')
    shutil.copytree(src,dest/'scripts',ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
READER_HASH={'normal':before.HASH['gui_speech_window.py'],
             'quarter':'218b53ecb0e7f706fdd1745b6d987e70051742da8bf7d4356ed697a7af3010dc'}
def add_failure_details(dest,profile):
    p=dest/'scripts/gui_speech_window.py'
    demand(profile in READER_HASH and not p.is_symlink() and before.digest(p.read_bytes())==READER_HASH[profile],'unexpected original reader')
    helper=p.with_name('rh_timing_failure.py')
    demand(not helper.exists() and not helper.is_symlink(),'unexpected observer helper')
    new=before.once(p.read_text(),BEFORE,AFTER)
    ast.parse(new);p.write_text(new)
    shutil.copyfile(HERE/'timing_failure.py',helper)
def prep(kind):
    demand(kind in ('fixed-high','gentle'),'predeclared alternatives only')
    tmp=Path(os.environ['RUNNER_TEMP']).resolve()
    before.main('candidate')
    stage=tmp/'rh-gain-gui-stage';root=stage/'source/patched-upstream/webrtc-sys-0.4.2';p=root/before.REL
    prov=json.loads((stage/'stage-prov.json').read_text())
    rec=[x for x in prov['path_packages'] if (x['name'],x['version'])==('webrtc-sys','0.4.2')]
    demand(len(rec)==1 and prov['source_commit']==before.SOURCE,'unknown stage')
    inp=p.read_bytes();out=compose(inp,kind)
    if inp!=out:p.write_bytes(out)
    actual={x.relative_to(root).as_posix():before.digest(x.read_bytes()) for x in root.rglob('*') if x.is_file()}
    demand(not any(x.is_symlink() for x in root.rglob('*')) and actual==rec[0]['patched_files']|{before.REL:before.digest(out)},'unaccounted source mutation')
    normal=tmp/'rh-gentle-normal-diagnostics';copy_normal(Path.cwd(),normal)
    add_failure_details(normal,'normal');add_failure_details(tmp/'rh-quiet-preflight','quarter')
    print(f'GPUI_NOISE_POLICY_MEMBER mode={kind} factory={before.digest(out)} echo_and_noise_on fixed_gain no_recording_observer',flush=True)
def hold(action,kind):
    demand(action in ('hold','verify') and kind in ('fixed-high','gentle'),'unrecognized compiled-file check')
    sys.path.insert(0,str(Path.cwd()/'scripts'));from run_native_gui_mix_lab import exact_binary
    tmp=Path(os.environ['RUNNER_TEMP']).resolve();factory=tmp/'rh-gain-gui-stage/source/patched-upstream/webrtc-sys-0.4.2'/before.REL
    demand(before.digest(factory.read_bytes())==({'gentle':GENTLE,'fixed-high':before.FIXED}[kind]),'factory drift')
    known={}
    for prefix,name in [('desktop','relayhush-desktop'),('control','relayhush-server')]:
        p=exact_binary(tmp/('relayhush-'+prefix+'-build.jsonl'),name)
        demand(not p.is_symlink() and 1024*1024<p.stat().st_size<256*1024*1024,'unexpected development file')
        with p.open('rb') as f:h=hashlib.file_digest(f,'sha256').hexdigest()
        known[name]=[h,p.stat().st_size]
    token=json.dumps(known,sort_keys=True);save=tmp/'rh-gentle-member-digests.json'
    if action=='hold':
        with save.open('x') as out:out.write(token)
        print('GPUI_POLICY_HELD_DEVELOPMENT_MEMBER '+kind+' '+token,flush=True)
    else:demand(token==save.read_text(),'member or server changed')
if __name__=='__main__':
    demand(len(sys.argv)==3,'only fixed member experiments')
    if sys.argv[1]=='prepare':prep(sys.argv[2])
    else:hold(*sys.argv[1:])
