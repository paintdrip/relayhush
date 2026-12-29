"""Compile one device-free numeric test with the release's own checked C++ ABI. Never export its native output."""
import os,shlex,subprocess,sys
from pathlib import Path
src=Path(__file__).resolve().parent
def run(sdk,clang,dest):
    sdk=sdk.resolve();inc=sdk/'include';dest=dest.resolve()
    lines=(sdk/'webrtc.ninja').read_text().splitlines();values=[l.split(' = ',1)[1] for l in lines if l.startswith('defines = ')]
    if len(values)!=1 or not (inc/'api/audio/audio_processing.h').is_file():raise ValueError('unknown pinned SDK')
    flags=shlex.split(values[0])
    if not flags or not all(v.startswith('-D') for v in flags):raise ValueError('expected only SDK preprocessor flags')
    cmd=[str(clang.resolve()/'bin'/'clang++'),'-std=c++20','-O2','-fno-exceptions','-fno-rtti','-nostdinc++',
         '-fuse-ld=lld',*flags,'-isystem',str(inc/'buildtools/third_party/libc++'),'-isystem',str(inc/'third_party/libc++/src/include'),
         '-I'+str(inc),'-I'+str(inc/'third_party/abseil-cpp'),'-I'+str(inc/'out-x64-release/gen'),
         str(src/'check.cc'),str(sdk/'lib/libwebrtc.a'),'-pthread','-ldl','-lm','-o',str(dest)]
    subprocess.run(cmd,check=True)
    subprocess.run([str(dest)],check=True)
if __name__=='__main__':run(*(Path(p) for p in sys.argv[1:]))
