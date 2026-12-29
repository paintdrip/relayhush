"""One private, counting-only native build; every source input and replacement is pinned."""
import ast,hashlib,importlib.util,json,os,shutil,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path);obj=importlib.util.module_from_spec(spec);spec.loader.exec_module(obj);return obj
old=load('known_capture_epoch',HERE.parent/'capture-epoch-lab/prepare_epoch.py')
before=old.before;require,once,digest=old.demand,old.once,old.digest
FACTORY,CTRL=old.FACTORY,old.CTRL
PROXY='src/adm_proxy.cpp';H='include/livekit/adm_proxy.h'
ORIG={FACTORY:old.ORIG[FACTORY],CTRL:old.ORIG[CTRL],PROXY:'91e2a03a4187cfe8eb048850110798db80905cbac354c4a435a505eaf34be25a',H:'c4e1c2ae417b317e544a150419c1256f71f985631a7e6808f87286ce16321521'}
EXPECTED={'src/peer_connection_factory.cpp': 'a0c2ed7acaf7b607e474d3a729f81583e82b4456a3b35ad9831e742d1ee43b9c', 'src/audio_device_controller.cpp': '555abf1b77adce531b37cd1d376ec3f875cac8cff1800a4fb08563842c7fef62', 'src/adm_proxy.cpp': 'ea6b4e5d5e6beb353b216bc1d273950e5da71323ecd0d49505fac183361d8a81', 'include/livekit/adm_proxy.h': 'e8150b18fc82bcea1cae72223d05361c1569740ebc2d095eff5786704f00d8bf'}
PINS={'gpui_fixture_controls.py':'656be56790f75ce48b7dc467af3cf8a555c4ea0f7c60a967529a87db3aed6278','run_native_gui_mix_lab.py':'e47becf6a3c57852d9c64f2b544fa3e06397e43bbbaa68aba781ca169e65ea9d'}
def compose(raw):
    require(set(raw)==set(ORIG) and all(digest(v)==ORIG[k] for k,v in raw.items()),'unrecognized pinned bridge')
    fac,ctrl,proxy,h=[raw[k].decode() for k in (FACTORY,CTRL,PROXY,H)]
    vv=(HERE.parent/'capture-epoch-lab/capture_epoch.h').read_bytes()
    require(digest(vv)==old.HEADERS['capture_epoch.h'],'unrecognized counted forwarding API')
    wrap=vv.decode().split('class Counted :',1)[1]
    inc=vv.decode().split('#include "api/audio/builtin_audio_processing_builder.h"',1)[1].split('struct State {',1)[0].replace('namespace rh_epoch','namespace rh_route')
    header=(HERE/'route_state.h').read_text().replace('#pragma once\n','')+'\n#include "api/audio/builtin_audio_processing_builder.h"'+inc+'class Counted :'+wrap
    require('Initialize()==0' not in header and header.count('rule.callback();return inner_->ProcessStream')==2,'observer must only forward audio')
    fac=once(fac,'#include "livekit/peer_connection_factory.h"','#include "livekit/peer_connection_factory.h"\n'+header)
    fac=once(fac,'  audio_device_ =\n','''  auto route = std::make_shared<rh_route::State>();
  adm_proxy_->rh_set([route] {return route->rule.snapshot();},
      [route](unsigned kind,unsigned flags,uint64_t before) {route->event(kind,flags,before);});
  audio_device_ =
''')
    fac=once(fac,'std::make_unique<webrtc::BuiltinAudioProcessingBuilder>();','std::make_unique<rh_route::Builder>(route);')
    h=once(h,'#include <optional>','#include <cstdint>\n#include <functional>\n#include <optional>')
    h=once(h,'  ~AdmProxy() override;','''  ~AdmProxy() override;
  void rh_set(std::function<uint64_t()> count,std::function<void(unsigned,unsigned,uint64_t)> event);
  int32_t rh_api(bool start);''')
    h=once(h,'  // All mutable state below is owned by the worker thread.','''  int32_t rh_native(unsigned kind,webrtc::AudioDeviceModule* adm) RTC_RUN_ON(worker_thread_);
  std::function<uint64_t()> rh_count_ RTC_GUARDED_BY(worker_thread_);
  std::function<void(unsigned,unsigned,uint64_t)> rh_event_ RTC_GUARDED_BY(worker_thread_);
  // All mutable state below is owned by the worker thread.''')
    proxy=once(proxy,'void AdmProxy::SwitchRecordingAdm() {','''void AdmProxy::rh_set(std::function<uint64_t()> count,std::function<void(unsigned,unsigned,uint64_t)> event) {
  RunOnWorker([&]{
    RTC_DCHECK_RUN_ON(worker_thread_);
    rh_count_=std::move(count);rh_event_=std::move(event);
  });
}
int32_t AdmProxy::rh_api(bool start) {
  return RunOnWorker([&]{
    RTC_DCHECK_RUN_ON(worker_thread_);
    if(rh_event_)rh_event_(start?3:4,0,0);
    return start?StartRecording():StopRecording();
  });
}
int32_t AdmProxy::rh_native(unsigned kind,webrtc::AudioDeviceModule* adm) {
  const bool start=kind==5||kind==7;
  if(!rh_event_)return adm?(start?adm->StartRecording():adm->StopRecording()):0;
  bool was=adm&&adm->Recording();
  auto before=rh_count_();
  auto rc=adm?(start?adm->StartRecording():adm->StopRecording()):0;
  bool now=adm&&adm->Recording();
  rh_event_(kind,(adm?1u:0u)|(rc==0?2u:0u)|(was?4u:0u)|(now?8u:0u),before);
  return rc;
}
void AdmProxy::SwitchRecordingAdm() {''')
    proxy=once(proxy,'  if (platform_adm_) platform_adm_->StopRecording();','  if (platform_adm_) rh_native(8,platform_adm_.get());')
    proxy=once(proxy,'    adm->InitRecording();\n    adm->StartRecording();','    adm->InitRecording();\n    rh_native(7,adm);')
    proxy=once(proxy,'      // Recording not available - return success to avoid breaking WebRTC\n      return 0;','      // Recording not available - return success to avoid breaking WebRTC\n      return rh_native(5,nullptr);')
    proxy=once(proxy,'    recording_ = true;\n    return adm->StartRecording();','    recording_ = true;\n    return rh_native(5,adm);')
    proxy=once(proxy,'    if (adm) {\n      return adm->StopRecording();\n    }\n    return 0;','    return rh_native(6,adm);')
    proxy=once(proxy,'      platform_adm_->Terminate();\n      platform_adm_ = nullptr;','      if(rh_event_)rh_event_(9,0,0); // teardown is not a measured StopRecording\n      platform_adm_->Terminate();\n      platform_adm_ = nullptr;')
    proxy=once(proxy,'      int32_t platform_result = platform_adm_->Terminate();','      if(rh_event_)rh_event_(9,0,0); // do not infer a stopped device across Terminate\n      int32_t platform_result = platform_adm_->Terminate();')
    ctrl=once(ctrl,'return adm_proxy_->StartRecording() == 0;','return adm_proxy_->rh_api(true) == 0;');ctrl=once(ctrl,'return adm_proxy_->StopRecording() == 0;','return adm_proxy_->rh_api(false) == 0;')
    return {k:v.encode() for k,v in [(FACTORY,fac),(CTRL,ctrl),(PROXY,proxy),(H,h)]}

def shadow(src,dst):
    require(not dst.exists() and not dst.is_symlink() and not any(p.is_symlink() for p in src.rglob('*')) and all(digest((src/k).read_bytes())==v for k,v in before.HASH.items()|PINS.items()),'only exact original fixtures')
    shutil.copytree(src,dst/'scripts',ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
    for filename in PINS:
        p=dst/'scripts'/filename;s=p.read_text()
        if filename=='gpui_fixture_controls.py':
            s=once(s,'        super().__init__(role,desktop,root,private,processes)','        from rh_owned_route import enable\n        enable(root,role,private)\n        super().__init__(role,desktop,root,private,processes)')
        else:
            needle='                for process in reversed(processes):\n                    sfu.terminate_group(process)'
            s=once(s,needle,needle+'''
                # Preserve all original media assertions and their verdict if both fail.
                import sys as _sys
                from rh_owned_route import summarize
                routeOk=summarize(root,'abc' if workload=='speech-covered' else 'ab')
                if not routeOk:
                    print('FAIL_GPUI_DEVICE_ROUTE_NOT_VERIFIED missing_or_unpaired_not_a_zero_callback_claim',flush=True)
                    if _sys.exc_info()[0] is None:raise LabError('FAIL_GPUI_DEVICE_ROUTE_NOT_VERIFIED')''')
        ast.parse(s);p.write_text(s)
    target=dst/'scripts/rh_owned_route.py';require(not target.exists(),'unexpected collector');shutil.copyfile(HERE/'route_stats.py',target)

def prepare():
    member=Path.cwd();tmp=Path(os.environ['RUNNER_TEMP']).resolve()
    before.main('candidate')
    stage=tmp/'rh-gain-gui-stage';root=stage/'source/patched-upstream/webrtc-sys-0.4.2';prov=json.loads((stage/'stage-prov.json').read_text())
    rec=[x for x in prov['path_packages'] if (x['name'],x['version'])==('webrtc-sys','0.4.2')]
    require(len(rec)==1 and prov['source_commit']==old.SOURCE,'unknown staging input')
    out=compose({n:(root/n).read_bytes() for n in ORIG})
    require({n:digest(b) for n,b in out.items()}==EXPECTED,'unreviewed observer source')
    for n,b in out.items():(root/n).write_bytes(b)
    require(not any(p.is_symlink() for p in root.rglob('*')) and old.files(root)==rec[0]['patched_files']|EXPECTED,'unaccounted file')
    shadow(member/'scripts',tmp/'rh-route-normal')
    print('GPUI_ROUTE_SOURCE '+json.dumps(EXPECTED,sort_keys=True)+' count_only no_sample_no_reinitialization',flush=True)

def binary(action):
    import mmap
    require(action in ('hold','verify'),'unknown operation')
    sys.path.insert(0,str(Path.cwd()/'scripts'));from run_native_gui_mix_lab import exact_binary
    tmp=Path(os.environ['RUNNER_TEMP']).resolve();root=tmp/'rh-gain-gui-stage/source/patched-upstream/webrtc-sys-0.4.2'
    require(all(digest((root/n).read_bytes())==h for n,h in EXPECTED.items()),'bridge changed')
    known={}
    for prefix,name in [('desktop','relayhush-desktop'),('control','relayhush-server')]:
        p=exact_binary(tmp/('relayhush-'+prefix+'-build.jsonl'),name)
        require(not p.is_symlink() and 1024*1024<p.stat().st_size<256*1024*1024,'unexpected development file')
        with p.open('rb') as f:
            if prefix=='desktop':
                with mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as data:require(data.find(b'allow-ephemeral-device-route')>=0 and data.find(b'device-route-overflow')>=0,'instrumented dependency absent from real member')
            h=hashlib.file_digest(f,'sha256').hexdigest()
        known[name]=[h,p.stat().st_size]
    token=json.dumps(known,sort_keys=True);save=tmp/'rh-route-held.json'
    if action=='hold':
        with save.open('x') as out:out.write(token)
        print('GPUI_ROUTE_HELD_ELF '+token+' checked_observer_linked',flush=True)
    else:require(save.read_text()==token,'member or server changed')
if __name__=='__main__':
    require(len(sys.argv)==2,'single count-only mode')
    if sys.argv[1]=='prepare':prepare()
    else:binary(sys.argv[1])
