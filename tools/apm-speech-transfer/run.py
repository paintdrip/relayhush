"""Private, known-synthetic audio in RAM only; export aggregate numerical diagnostics."""
import ctypes as C
import hashlib
import importlib.util
import os
from pathlib import Path
import shlex
import subprocess
import sys

import numpy as np
from protocol import clean_source, retained, echo_safe, candidate

HERE = Path(__file__).resolve().parent
WITNESS = '7564deae2af54d6e46940e3e5672316ec87b7c4885dc74507a0baf2b22d275a7'
VERIFY = '5a09a3bad92a64d0bea4455e67ebcb7c67eedf68a10bea89790eb8b05fdf4967'
VOICES = (('a','slt','a1268a25edfa863c3a24d97a4f7f569d2c3ba5ddd5a7d6c4dc5495ed4d70de19'),
          ('b','rms','5264768b48ab1d21dc29f711a7321c83ad8c397ab5910e179fe300220d28f7c2'))
ECHO = {4,7,8}

def require(ok, message):
    if not ok:
        raise ValueError(message)

def module(name, path, sha):
    require(not path.is_symlink() and hashlib.sha256(path.read_bytes()).hexdigest() == sha, 'unexpected first-party source')
    spec = importlib.util.spec_from_file_location(name, path)
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result

def build(sdk, clang, scratch, archive):
    verifier = module('original_material_verifier', HERE.parent/'apm-window-control/run.py', VERIFY)
    verifier.verify(sdk, clang, archive)
    scratch.mkdir(mode=0o700, parents=False, exist_ok=False)
    require(scratch.resolve() == scratch and scratch.stat().st_mode & 0o077 == 0, 'not a fresh private destination')
    flags = [x.split(' = ',1)[1] for x in (sdk/'webrtc.ninja').read_text().splitlines() if x.startswith('defines = ')]
    require(len(flags) == 1, 'unknown SDK build flags')
    defs = shlex.split(flags[0])
    require(defs and all(x.startswith('-D') for x in defs), 'expected only preprocessor definitions')
    inc = sdk/'include'
    so = scratch/'private-control.so'
    subprocess.run([str(clang/'bin/clang++'),'-shared','-fPIC','-fvisibility=hidden','-Wl,--exclude-libs,ALL','-Wl,-z,defs',
                    '-std=c++20','-O2','-fno-exceptions','-fno-rtti','-nostdinc++','-fuse-ld=lld',*defs,
                    '-isystem',str(inc/'buildtools/third_party/libc++'),'-isystem',str(inc/'third_party/libc++/src/include'),
                    '-I'+str(inc),'-I'+str(inc/'third_party/abseil-cpp'),'-I'+str(inc/'out-x64-release/gen'),
                    str(HERE/'check.cc'),str(sdk/'lib/libwebrtc.a'),'-pthread','-ldl','-lm','-o',str(so)],check=True)
    return so

def utterances(witness):
    samples = {}
    for role, voice, wanted in VOICES:
        gen = subprocess.run(['ffmpeg','-nostdin','-v','error','-f','lavfi','-i','flite=voice='+voice+':text='+witness.TEXT[role],
                              '-t','5.5','-ar','48000','-ac','1','-c:a','pcm_s16le','-f','s16le','pipe:1'],
                             capture_output=True, check=True, timeout=12)
        signal = np.frombuffer(gen.stdout,dtype='<i2').astype(float)
        require(48000 <= len(signal) <= 235200 and np.max(np.abs(signal)) > 32, 'unknown artificial voice')
        x = (signal * (10000 / np.max(np.abs(signal)))).astype('<i2')
        require(hashlib.sha256(x.tobytes()).hexdigest() == wanted, 'unrecognized synthesized phrase')
        samples[role] = x
    return samples

def main(sdk, clang, scratch, archive):
    so = C.CDLL(str(build(sdk,clang,scratch,archive)))
    witness = module('original_speech_witness', HERE.parents[1]/'scripts/gui_speech_witness.py', WITNESS)
    samples = utterances(witness)
    fn = so.synthetic_case
    short = C.POINTER(C.c_int16)
    fn.restype = C.c_int
    fn.argtypes = [C.c_int,C.c_int,C.c_int,short,C.c_int,short,C.c_int,short,short,C.c_int,C.POINTER(C.c_double)]
    decisions = {p:{} for p in (0,1,2,3,4)}
    needed = {(s,v) for s in (0,5,6) for v in (25,100)} | {(s,100) for s in (1,2,3,4,7,8)}
    ptr = lambda x: x.ctypes.data_as(short)
    for shape in range(9):
        for strength in ((100,) if shape in ECHO else (100,25)):
            ref,far = samples['b' if shape in ECHO else 'a'],samples['b']
            size = 480*((120000+len(ref)+479)//480)
            stock = None
            for policy in decisions:
                inp = np.empty(size,dtype='<i2')
                out = np.empty_like(inp)
                values = (C.c_double*4)()
                require(fn(shape,policy,strength,ptr(ref),len(ref),ptr(far),len(far),ptr(inp),ptr(out),size,values) == 0,'native call failed')
                a = witness.match(ref.tobytes(),inp.tobytes())
                b = witness.match(ref.tobytes(),out.tobytes())
                b['thirds'] = tuple(s['hit'] for s in witness.section_matches(ref.tobytes(),out.tobytes()))
                if policy == 0:
                    stock = list(values)
                if shape in ECHO:
                    ok = echo_safe(values[2],stock[2]) and echo_safe(values[3],stock[3])
                else:
                    ok = retained(b,a)
                decisions[policy][shape,strength] = ok
                print(f'SYNTHETIC_PHRASE model={shape} policy={policy} voice_pct={strength} source_qualified={int(clean_source(a))} '
                      f'input={a["score"]:.3f} final={b["score"]:.3f} foil={b["foil"]:.3f} near_level={a["band_level"]:.1f} '
                      f'out_level={b["band_level"]:.1f} hit={int(b["hit"])} thirds='+','.join(str(int(v)) for v in b['thirds'])
                      +f' old_carrier={values[0]:.1f} new_carrier={values[1]:.1f} rms_transfer={values[2]:.5f} '
                      +f'first_quarter_transfer={values[3]:.5f} condition={int(ok)}',flush=True)
                inp.fill(0)
                out.fill(0)
    for p, results in decisions.items():
        misses = ','.join(f'{s}:{v}' for s,v in sorted(needed) if not results.get((s,v)))
        print(f'SYNTHETIC_POLICY_RESULT policy={p} eligible_for_further_trial={int(candidate(results,needed))} '
              +f'failed_or_unknown={misses or "none"} no_member_change',flush=True)
if __name__ == '__main__':
    require(len(sys.argv)==5,'expected SDK CLANG FRESH_PRIVATE_DIR ORIGINAL_ZIP')
    main(*(Path(x).absolute() for x in sys.argv[1:]))
