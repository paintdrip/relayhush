"""Use the exact already checked SDK and compiler; do not download or export either."""
import hashlib,shlex,subprocess,sys,zipfile
from pathlib import Path
src=Path(__file__).resolve().parent
SDK_ZIP='f132b5744dc5b3d0a4a5cf5e06b8331a0a71fc955e73901cacb9f0ca027031fa'
COMPILER='0001eafa8314c3448b8be72836bb40f6512c4828de275983737d11a081ae6077'
LINKER='1e469c81b29d741d7ff7a6ff776c2f7378ec43935c4bb4a96fc7f9b505a50528'
def hash_file(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def verify(sdk,clang,archive):
    if hash_file(archive)!=SDK_ZIP or hash_file(clang/'bin/clang++')!=COMPILER or hash_file(clang/'bin/ld.lld')!=LINKER:raise ValueError('not the recorded SDK archive, Clang and linker')
    with zipfile.ZipFile(archive) as z:
        prefix='linux-x64-release/'
        items={i.filename[len(prefix):]:i for i in z.infolist() if i.filename.startswith(prefix) and not i.is_dir()}
        if len(items)!=sum(i.filename.startswith(prefix) and not i.is_dir() for i in z.infolist()):raise ValueError('unexpected duplicate identity')
        for k,r in items.items():
            f=sdk/k
            if not f.is_file() or f.is_symlink() or f.resolve().parent!=f.parent or (f.stat().st_size!=r.file_size):raise ValueError('unexpected local SDK file')
            with z.open(r) as check:
                if hashlib.file_digest(check,'sha256').hexdigest()!=hash_file(f):raise ValueError('local SDK differs from official archive')
        if any(f.is_symlink() or f.is_file() and str(f.relative_to(sdk)) not in items for f in sdk.rglob('*')):raise ValueError('unexpected additional SDK input')
def run(sdk,clang,dest,archive):
    sdk=sdk.resolve();inc=sdk/'include';dest=dest.resolve()
    verify(sdk,clang.resolve(),archive.resolve())
    lines=(sdk/'webrtc.ninja').read_text().splitlines();values=[l.split(' = ',1)[1] for l in lines if l.startswith('defines = ')]
    if len(values)!=1 or not (inc/'api/audio/audio_processing.h').is_file():raise ValueError('unknown pinned SDK')
    flags=shlex.split(values[0])
    if not flags or not all(v.startswith('-D') for v in flags):raise ValueError('expected preprocessor flags only')
    cmd=[str(clang.resolve()/'bin'/'clang++'),'-std=c++20','-O2','-fno-exceptions','-fno-rtti','-nostdinc++',
         '-fuse-ld=lld',*flags,'-isystem',str(inc/'buildtools/third_party/libc++'),'-isystem',str(inc/'third_party/libc++/src/include'),
         '-I'+str(inc),'-I'+str(inc/'third_party/abseil-cpp'),'-I'+str(inc/'out-x64-release/gen'),
         str(src/'check.cc'),str(sdk/'lib/libwebrtc.a'),'-pthread','-ldl','-lm','-o',str(dest)]
    subprocess.run(cmd,check=True)
    subprocess.run([str(dest)],check=True)
if __name__=='__main__':run(*(Path(p) for p in sys.argv[1:]))
