"""One exact causal stage on synthetic speech/echo; do not use or distribute the private ELFs."""
import ctypes as C
from pathlib import Path
import shlex,subprocess,sys
import numpy as np
from compare import checked,derive,parent,skip_late_addition,REPO

PIN='5cd3f45346f85cd394202984600678fee599c8a36647569c3e680ee3a6dbfc4e'
def main(sdk,clang,zipf,native,work):
    m=parent();roots=m.pinned_sources();c,_=derive()
    src=REPO/'tools/apm-speech-transfer';sys.path.insert(0,str(src))
    import run as source
    from protocol import clean_source, retained, echo_safe
    original=checked(native,PIN).read_text()
    verify=source.module('verified_sdk',REPO/'tools/apm-window-control/run.py',source.VERIFY)
    verify.verify(sdk,clang,zipf)
    witness=source.module('speech',REPO/'scripts/gui_speech_witness.py',source.WITNESS);voices=source.utterances(witness)
    m.safe_work(work);(work/'control.cc').write_text(c);(work/'original.cc').write_text(original)
    (work/'add-only.cc').write_text(skip_late_addition(original))
    defs=[x.split(' = ',1)[1] for x in (sdk/'webrtc.ninja').read_text().splitlines() if x.startswith('defines = ')]
    if len(defs)!=1:raise ValueError('unknown definition list')
    df=shlex.split(defs[0]);
    if not df or not all(v.startswith('-D') for v in df):raise ValueError('unknown definition')
    inc=sdk/'include';flags=[str(clang/'bin/clang++'),'-shared','-fPIC','-fvisibility=hidden','-Wl,--exclude-libs,ALL','-Wl,-z,defs',
        '-std=c++20','-O2','-fno-exceptions','-fno-rtti','-nostdinc++','-fuse-ld=lld',*df,'-DWEBRTC_APM_DEBUG_DUMP=0','-isystem',str(inc/'buildtools/third_party/libc++'),'-isystem',str(inc/'third_party/libc++/src/include'),'-I'+str(inc),'-I'+str(inc/'third_party/abseil-cpp'),'-I'+str(inc/'out-x64-release/gen')]
    short=C.POINTER(C.c_int16);ptr=lambda x:x.ctypes.data_as(short)
    libs=[]
    for name in ('from-archive','original','add-only'):
        args=[str(work/'control.cc')]+([str(work/(name+'.cc'))] if name!='from-archive' else [])
        so=work/(name+'.so');subprocess.run([*flags,*args,str(sdk/'lib/libwebrtc.a'),'-pthread','-ldl','-lm','-o',str(so)],check=True)
        lib=C.CDLL(str(so));f=lib.synthetic_case;f.restype=C.c_int;f.argtypes=[C.c_int,C.c_int,C.c_int,short,C.c_int,short,C.c_int,short,short,C.c_int,C.POINTER(C.c_double)]
        libs.append((lib,f))
    echo_models={4,7,8,9,10}
    for model in range(11):
        ref=voices['b' if model in echo_models else 'a'];far=voices['b'];n=480*((120000+len(ref)+479)//480)
        for pct in ((100,) if model in echo_models else (100,25)):
            raw=stock=metrics=None
            for idx,(_,f) in enumerate(libs):
                inp=np.empty(n,dtype='<i2');out=np.empty_like(inp);v=(C.c_double*4)()
                if f(model,0,pct,ptr(ref),len(ref),ptr(far),len(far),ptr(inp),ptr(out),n,v):raise ValueError('native source refused')
                if idx==0:raw=inp.copy();stock=out.copy();metrics=list(v);continue
                if not np.array_equal(inp,raw) or (idx==1 and (not np.array_equal(out,stock) or list(v)!=metrics)):
                    raise ValueError('inconclusive: external original not identical to archive')
                if idx==1:continue
                src=witness.match(ref.tobytes(),inp.tobytes());rr=witness.match(ref.tobytes(),out.tobytes());rr['thirds']=tuple(row['hit'] for row in witness.section_matches(ref.tobytes(),out.tobytes()))
                passed=(echo_safe(v[2],metrics[2]) and echo_safe(v[3],metrics[3])) if model in echo_models else retained(rr,src)
                print(f'SEPARATE_LATE_ADDITION model={model} voice={pct} archive_samples={n} stock_exact=1 raw_score={src["score"]:.3f} source_ok={int(clean_source(src))} '
                      +f'late_skipped_score={rr["score"]:.3f} thirds='+','.join(str(int(t)) for t in rr['thirds'])
                      +f' stock_echo={metrics[2]:.5f}/{metrics[3]:.5f} alternative_echo={v[2]:.5f}/{v[3]:.5f} condition={int(passed)}',flush=True)
if __name__=='__main__':
    if len(sys.argv)!=6:raise SystemExit('usage: stage.py SDK_DIR CLANG_DIR SDK_ZIP EXACT_UPSTREAM_CC NEW_PRIVATE_DIR')
    main(*(Path(x).absolute() for x in sys.argv[1:]))
