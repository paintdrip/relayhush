"""Strict exact-source diagnostic; only real explicit device calls may request a new processing stream."""
import ast,hashlib,importlib.util,json,os,shutil,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
def module(name,path):
    spec=importlib.util.spec_from_file_location(name,path);obj=importlib.util.module_from_spec(spec);spec.loader.exec_module(obj);return obj
before=module('fixed_input_for_one_reopen_experiment',HERE.parent/'fixed-gain-member-preflight'/'prepare.py')
demand,once,digest=before.require,before.once,before.digest
SOURCE='72b60952f0e1df0bf4318b1bcba6ca32b2feda84'
demand(before.SOURCE=='6fa79612ea991a0719d5618861b611b6b3181d68' and before.HASH['gui_speech_window.py']=='699032202acaf2018c81e4303a592ada88f99299439366a4d60d64103d3ffdd1','unexpected prior controlled recipe')
before.SOURCE=SOURCE;before.HASH=before.HASH|{'gui_speech_window.py':'12bc4dad2fb63e2e5dbdbbed321803b37b01855c742db9e1ba3b13b4803500ec'}
FACTORY=before.REL;CTRL='src/audio_device_controller.cpp';H='include/livekit/audio_device_controller.h'
ORIG={FACTORY:before.FIXED,CTRL:'68796162b9e450588ab82ab151ac96ffc6a749f25115b9241db0eb64660a1732',H:'6eb774ae3db5fcc6b09c3971692106e56a2de0bfa35d012f4ddcb348b65edb21'}
HEADERS={'receipt_rule.h':'251aab23831667147c10d5c6c706894cd842d0ae47d67bffb656b3bc76c8aad5','capture_epoch.h':'b377d65217ec5894e06e18e87ef2e692895eb33d340a16163d3d3e0e9f69df46'}
EXPECTED={'count-only': {'src/peer_connection_factory.cpp': '869caad956acaa1ecba56eed01a74e77de2f34c4fa0d1b1cced31fb8bfdb2bd5', 'src/audio_device_controller.cpp': '263618d7272fca456cab5243c4007649f9a7d5ebba2eaefc26195062047e35c2', 'include/livekit/audio_device_controller.h': 'feb2db0e36c1b4ae83d8dad7574234e7e49674131e38fb0aabc28becef677f74'}, 'conditional': {'src/peer_connection_factory.cpp': '5fa2cfc3689d3c9b7f3c6e0b3dd4202321d390e7951034fa3575549eb9cd5e04', 'src/audio_device_controller.cpp': '263618d7272fca456cab5243c4007649f9a7d5ebba2eaefc26195062047e35c2', 'include/livekit/audio_device_controller.h': 'feb2db0e36c1b4ae83d8dad7574234e7e49674131e38fb0aabc28becef677f74'}}
DRAIN='88331bee3313a4071042b36af6fa9098b6f2d4d09931f743d3d4136f58c94e9a'
def compose(inputs,mode):
    demand(mode in ('count-only','conditional') and set(inputs)==set(ORIG) and all(digest(v)==ORIG[k] for k,v in inputs.items()),'unrecognized three reviewed original source files')
    ss={k:v.decode() for k,v in inputs.items()}
    for n,h in HEADERS.items():demand(digest((HERE/n).read_bytes())==h,'unexpected first-party header')
    rule=once((HERE/'receipt_rule.h').read_text(),'#pragma once\n','')
    hdr=once(once((HERE/'capture_epoch.h').read_text(),'#pragma once\n',''),'#include "receipt_rule.h"',rule)
    fac=once(ss[FACTORY],'#include "livekit/peer_connection_factory.h"','#include "livekit/peer_connection_factory.h"\n'+hdr)
    n='true' if mode=='conditional' else 'false'
    fac=once(fac,'  audio_device_ =\n      std::make_shared<AudioDeviceController>(rtc_runtime_, adm_proxy_);',
             '  auto epoch = std::make_shared<rh_epoch::State>('+n+');\n  audio_device_ = std::make_shared<AudioDeviceController>(rtc_runtime_, adm_proxy_,\n      [epoch] { return epoch->before_start(); },\n      [epoch](bool open) { epoch->rule.confirmed(open); });')
    fac=once(fac,'std::make_unique<webrtc::BuiltinAudioProcessingBuilder>();','std::make_unique<rh_epoch::Builder>(epoch);')
    hh=once(ss[H],'#include <memory>','#include <functional>\n#include <memory>')
    hh=once(hh,'webrtc::scoped_refptr<AdmProxy> adm_proxy);','webrtc::scoped_refptr<AdmProxy> adm_proxy,\n                        std::function<bool()> before_start, std::function<void(bool)> confirmed);')
    hh=once(hh,'  webrtc::scoped_refptr<AdmProxy> adm_proxy_;','  webrtc::scoped_refptr<AdmProxy> adm_proxy_;\n  std::function<bool()> rh_before_;\n  std::function<void(bool)> rh_confirm_;')
    control=once(ss[CTRL],'#include "livekit/audio_device_controller.h"','#include "livekit/audio_device_controller.h"\n#include "livekit/webrtc.h"\n#include "rtc_base/thread.h"')
    control=once(control,'webrtc::scoped_refptr<AdmProxy> adm_proxy)\n    : rtc_runtime_(std::move(rtc_runtime)), adm_proxy_(std::move(adm_proxy)) {}',
                  'webrtc::scoped_refptr<AdmProxy> adm_proxy,\n    std::function<bool()> before_start, std::function<void(bool)> confirmed)\n    : rtc_runtime_(std::move(rtc_runtime)), adm_proxy_(std::move(adm_proxy)),\n      rh_before_(std::move(before_start)), rh_confirm_(std::move(confirmed)) {}')
    for start in (True,False):
        api='StartRecording' if start else 'StopRecording';state='true' if start else 'false'
        check='    if (!rh_before_()) return false;\n' if start else ''
        control=once(control,'  return adm_proxy_->'+api+'() == 0;',
           '  const auto operation = [this] {\n'+check+'    const bool success = adm_proxy_->'+api+'() == 0;\n    if (success) rh_confirm_('+state+');\n    return success;\n  };\n  auto* worker = rtc_runtime_->worker_thread();\n  return worker->IsCurrent() ? operation() : worker->BlockingCall(operation);')
    return {FACTORY:fac.encode(),CTRL:control.encode(),H:hh.encode()}
def files(root):return {p.relative_to(root).as_posix():digest(p.read_bytes()) for p in root.rglob('*') if p.is_file()}
def add_count_only_parser(dest):
    p=dest/'scripts/run_native_gui_voice_lab.py';source=p.read_bytes()
    demand(not p.is_symlink() and digest(source)==DRAIN,'unrecognized native fixture')
    old=source.decode();new=once(old,'        def drain():','        from rh_owned_counts import Numeric\n        public_counts=Numeric(self.role)\n        def drain():')
    new=once(new,"                    if b'Duplicate a11y node id' in data:","                    public_counts.feed(data)\n                    if b'Duplicate a11y node id' in data:")
    ast.parse(new);p.write_text(new)
    dest=p.with_name('rh_owned_counts.py');demand(not dest.exists() and not dest.is_symlink(),'unexpected parser')
    shutil.copyfile(HERE/'numbered.py',dest)
def prep(mode):
    tmp=Path(os.environ['RUNNER_TEMP']).resolve();member=Path.cwd()
    before.main('candidate')
    stage=tmp/'rh-gain-gui-stage';root=stage/'source/patched-upstream/webrtc-sys-0.4.2';prov=json.loads((stage/'stage-prov.json').read_text())
    rec=[x for x in prov['path_packages'] if (x['name'],x['version'])==('webrtc-sys','0.4.2')]
    demand(len(rec)==1 and prov['source_commit']==SOURCE,'unknown immutable source')
    out=compose({n:(root/n).read_bytes() for n in ORIG},mode)
    demand({n:digest(b) for n,b in out.items()}==EXPECTED[mode],'unreviewed measurement build bytes')
    for k,b in out.items():(root/k).write_bytes(b)
    demand(not any(p.is_symlink() for p in root.rglob('*')) and files(root)==rec[0]['patched_files']|EXPECTED[mode],'unaccounted file')
    normal=tmp/'rh-epoch-normal';src=member/'scripts'
    demand(not normal.exists() and not any(p.is_symlink() for p in src.rglob('*')) and all(digest((src/k).read_bytes())==h for k,h in before.HASH.items()),'exact ordinary checks only')
    shutil.copytree(src,normal/'scripts',ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
    for dst in (normal,tmp/'rh-quiet-preflight'):add_count_only_parser(dst)
    print('GPUI_EPOCH_SOURCE '+mode+' '+json.dumps(EXPECTED[mode],sort_keys=True),flush=True)
def hold(action,mode):
    demand(mode in EXPECTED and action in ('hold','verify'),'unknown mode or operation')
    sys.path.insert(0,str(Path.cwd()/'scripts'));from run_native_gui_mix_lab import exact_binary
    tmp=Path(os.environ['RUNNER_TEMP']).resolve();root=tmp/'rh-gain-gui-stage/source/patched-upstream/webrtc-sys-0.4.2'
    demand(all(digest((root/n).read_bytes())==h for n,h in EXPECTED[mode].items()),'source drift')
    known={}
    for prefix,name in [('desktop','relayhush-desktop'),('control','relayhush-server')]:
        p=exact_binary(tmp/('relayhush-'+prefix+'-build.jsonl'),name)
        demand(not p.is_symlink() and 1024*1024<p.stat().st_size<256*1024*1024,'unexpected development file')
        with p.open('rb') as f:h=hashlib.file_digest(f,'sha256').hexdigest()
        known[name]=[h,p.stat().st_size]
    token=json.dumps(known,sort_keys=True);save=tmp/'rh-epoch-held.json'
    if action=='hold':
        with save.open('x') as out:out.write(token)
        print('GPUI_EPOCH_HELD '+mode+' '+token,flush=True)
    else:demand(token==save.read_text(),'member or server changed')
if __name__=='__main__':
    demand(len(sys.argv)==3,'only fixed explicit compare modes')
    if sys.argv[1]=='prepare':prep(sys.argv[2])
    else:hold(*sys.argv[1:])
