"""Private known-generated fixture only: a passive endogenous estimator observation with exact audio guards."""
import ctypes as C
import sys,shlex,subprocess
from pathlib import Path
import numpy as np
from compare import checked, once as one, parent, REPO as repo

if len(sys.argv)!=6:
    raise SystemExit('usage: observe.py SDK_DIR CLANG_DIR SDK_ZIP EXACT_UPSTREAM_CC NEW_PRIVATE_DIR')
sdk,clang,zipf,native,scratch=(Path(x).absolute() for x in sys.argv[1:])
m=parent();roots=m.pinned_sources()
material=checked(native,'5cd3f45346f85cd394202984600678fee599c8a36647569c3e680ee3a6dbfc4e').read_text()
src=repo/'tools/apm-speech-transfer';sys.path.insert(0,str(src))
import run as ctl
control=roots['tools/apm-speech-transfer/check.cc'].read_text()
ver=ctl.module('mat',repo/'tools/apm-window-control/run.py',ctl.VERIFY);ver.verify(sdk,clang,zipf)
m.safe_work(scratch);(scratch/'upstream.cc').write_text(material)
w=ctl.module('speech',repo/'scripts/gui_speech_witness.py',ctl.WITNESS);voices=ctl.utterances(w)
control=one(control,'namespace {','''#include "api/field_trials_view.h"
#include <memory>
class ObserverTrial final : public webrtc::FieldTrialsView {
 public: std::string Lookup(absl::string_view k)const override{return k=="WebRTC-Aec3TransparentModeHmm"?"Enabled":"";}
 std::unique_ptr<webrtc::FieldTrialsView> CreateCopy()const override{return std::make_unique<ObserverTrial>();}
};
extern "C" void phase_of_private_control(int);
namespace {''')
control=one(control,'policy>4','(policy!=0&&policy!=10)')
control=one(control,'auto env=webrtc::CreateEnvironment();','auto env=policy==10?webrtc::CreateEnvironment(std::make_unique<ObserverTrial>()):webrtc::CreateEnvironment();')
control=one(control,'if(policy>=3) {','if(policy==3||policy==4) {')
control=one(control,'for(int j=0;j<480;j++){\n   const double t=','phase_of_private_control(k>=1400&&k<1500?1:k>=at-100&&k<at?2:k>=at+125&&k<at+125+n/480?3:0);\n  for(int j=0;j<480;j++){\n   const double t=')
control=one(control,'return 0;\n}', 'phase_of_private_control(0);return 0;\n}')
(scratch/'control.cc').write_text(control)
decl='extern "C" void private_estimate(bool,bool,bool,bool,float,float,const float*,const float*,const float*,const float*);\n'
decl+='extern "C" void private_reverberant(int,const float*,const float*,const float*);\n'
observed=one(material,'namespace webrtc {',decl+'namespace webrtc {')
for linear,marker in ((True,'      AddReverb(R2);\n      AddReverb(R2_unbounded);'),(False,'        AddReverb(R2);\n        AddReverb(R2_unbounded);')):
 if observed.count(marker)!=1: raise ValueError('audited shape mismatch')
 indent=' '*(6 if linear else 8)
 observed=one(observed,marker,indent+'if(R2.size()==1) private_reverberant('+str(int(linear))+',R2[0].data(),echo_reverb_.reverb().data(),E2[0].data());\n'+marker)

anchor='\n}\n\nvoid ResidualEchoEstimator::Reset() {'
observed=one(observed,anchor,'''\n  if(R2.size()==1)
    private_estimate(aec_state.UsableLinearEstimate(),aec_state.TransparentModeActive(),dominant_nearend,aec_state.SaturatedEcho(),
      GetEchoPathGain(aec_state,true),aec_state.ErlTimeDomain(),Y2[0].data(),E2[0].data(),S2_linear[0].data(),R2[0].data());'''+anchor)
(scratch/'observed.cc').write_text(observed)
(scratch/'meter.cc').write_text('''#include <algorithm>
#include <cmath>
#include <cstddef>
struct Group{double v[15]{};};static thread_local Group g[4],add[4][2];static thread_local int where;
extern "C" void phase_of_private_control(int v){where=v;}
extern "C" void private_estimate(bool linear,bool transparent,bool dominant,bool saturated,float gain,float erl,const float* y,const float* e,const float* est,const float* r){
 if(where<1||where>3)return;auto& a=g[where].v;a[0]++;a[1]+=linear;a[2]+=transparent;a[3]+=dominant;a[4]+=saturated;a[5]+=gain;a[6]+=erl;
 for(int k=2;k<=32;k++) { if(k>4&&k<8)continue;int i=k<=4?7:11;a[i]+=y[k];a[i+1]+=e[k];a[i+2]+=est[k];a[i+3]+=r[k];}
}
extern "C" void private_reverberant(int lin,const float* before,const float* tail,const float* e){if(where<1||where>3||lin<0||lin>1)return;
 auto& a=add[where][lin].v;++a[0];for(int k=2;k<=32;k++){if(k>4&&k<8)continue;int i=k<=4?1:4;a[i]+=before[k];a[i+1]+=tail[k];a[i+2]+=e[k];}}
extern "C" __attribute__((visibility("default"))) void reverb_result(int phase,int lin,double* out){auto& a=add[phase][lin];std::copy_n(a.v,7,out);a=Group{};}
extern "C" __attribute__((visibility("default"))) void private_result(int phase,double* out,bool clear){
 if(phase<1||phase>3||!out)return;auto& source=g[phase];std::copy_n(source.v,15,out);if(clear)source=Group{};
}''')
inc=sdk/'include';df=shlex.split(next(x.split(' = ',1)[1] for x in (sdk/'webrtc.ninja').read_text().splitlines() if x.startswith('defines = ')))
if not df or not all(v.startswith('-D') for v in df):raise ValueError('unknown compile definitions')
flags=[str(clang/'bin/clang++'),'-shared','-fPIC','-fvisibility=hidden','-Wl,--exclude-libs,ALL','-Wl,-z,defs','-std=c++20','-O2','-fno-exceptions','-fno-rtti','-nostdinc++','-fuse-ld=lld',*df,'-DWEBRTC_APM_DEBUG_DUMP=0','-isystem',str(inc/'buildtools/third_party/libc++'),'-isystem',str(inc/'third_party/libc++/src/include'),'-I'+str(inc),'-I'+str(inc/'third_party/abseil-cpp'),'-I'+str(inc/'out-x64-release/gen')]
funcs=[];short=C.POINTER(C.c_int16);ptr=lambda x:x.ctypes.data_as(short)
for kind in ('stock','recompiled','instrument'):
 so=scratch/(kind+'.so');sources=[scratch/'control.cc',scratch/'meter.cc']
 if kind!='stock':sources.append(scratch/('upstream.cc' if kind=='recompiled' else 'observed.cc'))
 subprocess.run([*flags,*map(str,sources),str(sdk/'lib/libwebrtc.a'),'-pthread','-ldl','-lm','-o',str(so)],check=True)
 lib=C.CDLL(str(so));f=lib.synthetic_case;f.restype=C.c_int;f.argtypes=[C.c_int,C.c_int,C.c_int,short,C.c_int,short,C.c_int,short,short,C.c_int,C.POINTER(C.c_double)]
 rv=lib.reverb_result;rv.argtypes=[C.c_int,C.c_int,C.POINTER(C.c_double)];rv.restype=None
 res=lib.private_result;res.restype=None;res.argtypes=[C.c_int,C.POINTER(C.c_double),C.c_bool];funcs.append((lib,f,res))
for shape in (0,1,2,3,4,7):
 for policy in (0,10):
  ref=voices['b' if shape in (4,7) else 'a'];far=voices['b'];n=480*((120000+len(ref)+479)//480)
  expect=raw=None
  for idx,(lib,f,result) in enumerate(funcs):
   x=np.empty(n,dtype='<i2');o=np.empty_like(x);v=(C.c_double*4)()
   if f(shape,policy,100,ptr(ref),len(ref),ptr(far),len(far),ptr(x),ptr(o),n,v)!=0:raise ValueError('native source refused fixed case')
   if idx==0:raw=x.copy();expect=o.copy()
   match=np.array_equal(x,raw) and np.array_equal(o,expect)
   print(f'RESIDUAL_IDENTICAL model={shape} policy={policy} build={idx} exact={int(match)} changed_samples={np.count_nonzero(o!=expect)} n={n}',flush=True)
   if not match:raise SystemExit('INCONCLUSIVE_UNEQUAL_NATIVE_OUTPUT')
   for p in (1,2,3):
    a=(C.c_double*15)();result(p,a,True)
    pair=[(C.c_double*7)() for _ in range(2)]
    for lin,vals in enumerate(pair):lib.reverb_result(p,lin,vals)
    if idx<2:
     if a[0] or any(vals[0] for vals in pair):raise ValueError('unobserved build has measurements')
     continue
    if a[0]<=200:
     print(f'RESIDUAL_MODEL model={shape} policy={policy} phase={p} UNKNOWN blocks={int(a[0])}',flush=True);continue
    if not all(np.isfinite(a)) or min(a)<0:raise ValueError('invalid native observation')
    count,lin,tr,near,sat,gain,erl=a[:7];bands=[]
    for off in (7,11):
     y,e,s2,r=a[off:off+4];bands.append(f'linear_fraction={e/max(1.,y):.4g} est_over_linear={s2/max(1.,e):.4g} residual_over_linear={r/max(1.,e):.4g}')
    print(f'RESIDUAL_MODEL model={shape} policy={policy} phase={p} blocks={int(count)} usable={lin/count:.3f} transparent={tr/count:.3f} dominant={near/count:.3f} saturated={sat/count:.3f} nonlinear_assumed_gain={gain/count:.4f} erl={erl/count:.4g} near_band={bands[0]} upper_band={bands[1]}',flush=True)

    for lin,v in enumerate(pair):
     if not v[0]:continue
     if not all(np.isfinite(v)) or min(v)<0 or v[0]>count:raise ValueError('invalid paired count')
     if v[0]<=200:
      print(f'REVERB_PATH model={shape} policy={policy} phase={p} usable={lin} UNKNOWN blocks={v[0]:.0f}',flush=True);continue
     def rel(off):
      before,tail,err=v[off:off+3]
      return f'tail_fraction={tail/max(1.,before+tail):.6g},before_over_error={before/max(1.,err):.6g},tail_over_error={tail/max(1.,err):.6g}'
     print(f'REVERB_PATH model={shape} policy={policy} phase={p} usable={lin} blocks={v[0]:.0f} near={rel(1)} upper={rel(4)}',flush=True)
