"""One fixed synthetic test of frequency support, never linked into a member."""
from __future__ import annotations
import ctypes as C
import hashlib
import importlib.util
import shlex
import subprocess
import sys
from pathlib import Path
import numpy as np

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
PARENT = "41355137d601af60bbcd4c4ffeb0512a0944e68bcc4de15758250c43e3e04d97"
NATIVE = "5cd3f45346f85cd394202984600678fee599c8a36647569c3e680ee3a6dbfc4e"
ECHO = {4, 7, 8, 9, 10, 11, 12, 13, 14}


def checked(path, digest):
    if path.resolve() != path or not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != digest:
        raise ValueError("unrecognized pinned input")
    return path


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


def control(base):
    src, _ = base.derive()
    src = base.once(src, "shape>10", "shape>14")
    src = base.once(src, '#include <algorithm>', '''#include <algorithm>
extern "C" __attribute__((weak)) void rh_support_phase(int phase);''')
    src = base.once(src, '    delay[k%6][j]=far[j];continue;', '''    if(shape>=11){
     const double narrow=tone(697,t+.00057,3100)+tone(953,t+.0013,2700)+1900*std::sin(tau*1321*t);
     far[j]=sample(shape==14 && k<at ? 6000*filtered+.7*far_speech[(k*480+j)%far_n] : narrow);
     const auto old=[&](int ago){return double(long_echo[(k+19-ago)%19][j]);};
     const double turn=old(shape==13&&k>=at?9:6);
     in[j]=shape==11?sample(.35*turn):shape==14?sample(.30*old(3)-.14*old(6)+.085*old(11)+.045*old(18)):
         sample(6300*std::tanh(1.7*turn/6300));
     long_echo[k%19][j]=far[j];
    }
    delay[k%6][j]=far[j];continue;''')
    src = base.once(src, 'if((shape==7||shape==10)&&k>=at-150', 'if((shape==7||shape==10||shape==13)&&k>=at-150')
    src = base.once(src, 'if(((shape==7||shape==10)?', 'if(((shape==7||shape==10||shape==13)?')
    return base.once(src, '  if(p->ProcessReverseStream(', '''  if(rh_support_phase)rh_support_phase(k==0?-1:(k>=at+125 && k*480 < (at+125)*480+n ? 1:0));
  if(p->ProcessReverseStream(''')


def alternative(base, original, entire):
    prefix = '''#include "support.h"
namespace {
thread_local int rh_phase = 0;
thread_local unsigned long rh_seen = 0, rh_eligible = 0;
}
extern "C" __attribute__((visibility("default"))) void rh_support_phase(int p) {
  if (p<0) { rh_seen=0; rh_eligible=0; }
  rh_phase=p;
}
extern "C" __attribute__((visibility("default"))) unsigned long rh_support_stat(int i) {
  return i ? rh_eligible : rh_seen;
}
'''
    old = '\n      AddReverb(R2);\n      AddReverb(R2_unbounded);'
    body = '''
      if (rh_phase == 1) ++rh_seen;
      bool use = num_capture_channels == 1 && num_render_channels_ == 1 && !aec_state.SaturatedEcho();
      rh_support::Result mask;
      if (use) {
        rh_support::Band x{};
        EchoGeneratingPower(num_render_channels_,render_buffer.GetSpectrumBuffer(),
                            config_.echo_model,aec_state.MinDirectPathFilterDelay(),x);
        mask=rh_support::classify(x,Y2[0]);
      }
      if (!mask.eligible) {
        AddReverb(R2);
        AddReverb(R2_unbounded);
      } else {
        if (rh_phase == 1) ++rh_eligible;
        BODY
      }'''
    selective = '''const auto before=R2[0], before_unbounded=R2_unbounded[0];
        AddReverb(R2);
        AddReverb(R2_unbounded);
        for (size_t k=1;k+1<before.size();++k) if (!mask.support[k]) {
          R2[0][k]=before[k]; R2_unbounded[0][k]=before_unbounded[k];
        }'''
    return prefix + base.once(original, old, body.replace('BODY', '/* discriminating whole-band control */' if entire else selective))


def main(sdk, clang, zipf, native, work):
    base = load('fixed_reverb_comparison', checked(HERE.parent/'apm-reverb-control/compare.py', PARENT))
    prior = base.parent()
    sources = prior.pinned_sources()
    src = REPO/'tools/apm-speech-transfer'
    sys.path.insert(0,str(src))
    source = load('fixed_speech', sources['tools/apm-speech-transfer/run.py'])
    from protocol import clean_source, retained, echo_safe
    original = checked(native,NATIVE).read_text()
    verify = source.module('verified_sdk',REPO/'tools/apm-window-control/run.py',source.VERIFY)
    verify.verify(sdk,clang,zipf)
    scorer = source.module('speech',REPO/'scripts/gui_speech_witness.py',source.WITNESS)
    voices = source.utterances(scorer)
    prior.safe_work(work)
    subprocess.run(['c++','-std=c++20','-Wall','-Wextra','-Werror',str(HERE/'check.cc'),'-o',str(work/'guard')],check=True)
    subprocess.run([str(work/'guard')],check=True)
    (work/'control.cc').write_text(control(base))
    (work/'upstream.cc').write_text(original)
    (work/'band.cc').write_text(alternative(base,original,False))
    (work/'whole.cc').write_text(alternative(base,original,True))
    flags = [x.split(' = ',1)[1] for x in (sdk/'webrtc.ninja').read_text().splitlines() if x.startswith('defines = ')]
    if len(flags)!=1: raise ValueError('unknown upstream definitions')
    defs=shlex.split(flags[0])
    if not defs or not all(f.startswith('-D') for f in defs): raise ValueError('unknown build flags')
    inc=sdk/'include'
    command=[str(clang/'bin/clang++'),'-shared','-fPIC','-fvisibility=hidden','-Wl,--exclude-libs,ALL','-Wl,-z,defs',
        '-std=c++20','-O2','-fno-exceptions','-fno-rtti','-nostdinc++','-fuse-ld=lld',*defs,'-DWEBRTC_APM_DEBUG_DUMP=0',
        '-isystem',str(inc/'buildtools/third_party/libc++'),'-isystem',str(inc/'third_party/libc++/src/include'),
        '-I'+str(inc),'-I'+str(inc/'third_party/abseil-cpp'),'-I'+str(inc/'out-x64-release/gen'),'-I'+str(HERE)]
    short=C.POINTER(C.c_int16)
    def ptr(x): return x.ctypes.data_as(short)
    libs={}
    for name in ('archive','upstream','band','whole'):
        args=[str(work/'control.cc')]+([] if name=='archive' else [str(work/(name+'.cc'))])
        out=work/(name+'.so')
        subprocess.run([*command,*args,str(sdk/'lib/libwebrtc.a'),'-pthread','-ldl','-lm','-o',str(out)],check=True)
        lib=C.CDLL(str(out))
        run=lib.synthetic_case;run.restype=C.c_int;run.argtypes=[C.c_int,C.c_int,C.c_int,short,C.c_int,short,C.c_int,short,short,C.c_int,C.POINTER(C.c_double)]
        if name in ('band','whole'):
            lib.rh_support_stat.restype=C.c_ulong;lib.rh_support_stat.argtypes=[C.c_int]
        libs[name]=(lib,run)
    exact_total=0;cases=0;bad={'band':[],'whole':[]}
    for model in range(15):
        ref=voices['b' if model in ECHO else 'a'];far=voices['b'];n=480*((120000+len(ref)+479)//480)
        for pct in ((100,) if model in ECHO else (100,25)):
            cases+=1;raw=stock=metrics=None
            for name,(lib,run) in libs.items():
                inp=np.empty(n,dtype='<i2');out=np.empty_like(inp);v=(C.c_double*4)()
                if run(model,0,pct,ptr(ref),len(ref),ptr(far),len(far),ptr(inp),ptr(out),n,v):raise ValueError('native source refused')
                if name=='archive':raw=inp.copy();stock=out.copy();metrics=list(v);continue
                if not np.array_equal(inp,raw) or (name=='upstream' and (not np.array_equal(out,stock) or list(v)!=metrics)):
                    raise ValueError('inconclusive: unknown source or rebuilt stock differs from archive')
                if name=='upstream':exact_total+=len(out);continue
                srcrow=scorer.match(ref.tobytes(),inp.tobytes());rr=scorer.match(ref.tobytes(),out.tobytes())
                rr['thirds']=tuple(row['hit'] for row in scorer.section_matches(ref.tobytes(),out.tobytes()))
                passed=(echo_safe(v[2],metrics[2]) and echo_safe(v[3],metrics[3])) if model in ECHO else retained(rr,srcrow)
                if not passed:bad[name].append(f'{model}:{pct}')
                print(f'FAR_SUPPORT model={model} voice={pct} candidate={name} stock_exact=1 raw_score={srcrow["score"]:.3f} source_ok={int(clean_source(srcrow))} '
                      +f'output_score={rr["score"]:.3f} thirds='+','.join(str(int(t)) for t in rr['thirds'])
                      +f' stock_echo={metrics[2]:.5f}/{metrics[3]:.5f} alternative_echo={v[2]:.5f}/{v[3]:.5f} '
                      +f'eligible_blocks={lib.rh_support_stat(1)}/{lib.rh_support_stat(0)} condition={int(passed)}',flush=True)
    print(f'FAR_SUPPORT_COMPLETE cases={cases} native_control_sample_matches={exact_total} band_failed_or_unknown={",".join(bad["band"])} '
          +f'whole_failed_or_unknown={",".join(bad["whole"])} no_member_change',flush=True)

if __name__=='__main__':
    if len(sys.argv)!=6:raise SystemExit('usage: run.py SDK_DIR CLANG_DIR SDK_ZIP EXACT_UPSTREAM_CC FRESH_PRIVATE_DIR')
    main(*(Path(x).absolute() for x in sys.argv[1:]))
