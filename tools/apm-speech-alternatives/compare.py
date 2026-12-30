"""Reproduce the exact off-device gate with a reported delay and two established alternative APIs."""
import hashlib
import os
from pathlib import Path, PurePosixPath
import stat
import subprocess
import sys
import tarfile

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
PINS = {
 'tools/apm-speech-transfer/check.cc':'74abce45625870f0a78acf6b3e146df5c7039dd66b9589ef00511d7ae3e0af6a',
 'tools/apm-speech-transfer/run.py':'33806628bb34dcef836ebad66a6c3c0222422ac4dfb2d59e9a69ac7bde45564d',
 'tools/apm-speech-transfer/protocol.py':'1d8c939910f9404b26306397ae31755f9570f29db7cb5fa6d4095f13f6afabe5',
 'tools/apm-window-control/run.py':'5a09a3bad92a64d0bea4455e67ebcb7c67eedf68a10bea89790eb8b05fdf4967',
 'scripts/gui_speech_witness.py':'7564deae2af54d6e46940e3e5672316ec87b7c4885dc74507a0baf2b22d275a7',
}
XIPH = '8c777343e4a6399569c72abc38a95b24db56882c83dbdb6c6424a5f4aeb54d3d'

def checked(p, sha):
    if p.is_symlink() or p != p.resolve() or not p.is_file():
        raise ValueError('not the known regular input')
    with p.open('rb') as f:
        if hashlib.file_digest(f,'sha256').hexdigest() != sha:
            raise ValueError('unknown source bytes')
    return p

def safe_work(p):
    if p != p.resolve():
        raise ValueError('unknown working directory')
    p.mkdir(mode=0o700,parents=False,exist_ok=False)
    if p.stat().st_uid != os.geteuid() or stat.S_IMODE(p.stat().st_mode) != 0o700:
        raise ValueError('not owned private working directory')

def once(s,old,new):
    if s.count(old) != 1:
        raise ValueError('unknown native comparison source')
    return s.replace(old,new)

def pinned_sources():
    return {k:checked(REPO/k,v) for k,v in PINS.items()}

def derive():
    roots = pinned_sources()
    c = roots['tools/apm-speech-transfer/check.cc'].read_text()
    c = once(c,'#include <algorithm>','#include "reference.h"\n#include <algorithm>')
    c = once(c,'policy>4','(policy!=0&&(policy<5||policy>10))')
    c = once(c,'auto env=webrtc::CreateEnvironment();',"""auto env=policy==10 ? webrtc::CreateEnvironment(std::make_unique<HeadsetTrial>()) : webrtc::CreateEnvironment();
 if(env.field_trials().IsEnabled("WebRTC-Aec3TransparentModeHmm")!=(policy==10))return -10;""")
    c = once(c,'if(policy>=3) {','if(policy==5) {')
    c = once(c,'if(policy==3)ec.echo_audibility.use_stationarity_properties=true;',
             'ec.delay.use_external_delay_estimator=true;')
    c = once(c,'  if(policy==4)ec.suppressor.dominant_nearend_detection.use_unbounded_echo_spectrum=false;\n','')
    c = once(c,'cfg.echo_canceller.enabled=policy!=2;','cfg.echo_canceller.enabled=(policy<=5||policy==10);')
    c = once(c,'actual.echo_canceller.enabled!=(policy!=2)','actual.echo_canceller.enabled!=(policy<=5||policy==10)')
    c = once(c,'webrtc::StreamConfig format(48000,1);','Alternative alt;if(!alt.open(policy))return -8;\n webrtc::StreamConfig format(48000,1);')
    c = once(c,'if(p->ProcessReverseStream(far.data()', 'alt.render(far.data());\n  if(p->ProcessReverseStream(far.data()')
    c = once(c,'p->ProcessStream(in.data()','p->ProcessStream(alt.capture(in.data(),far.data())')
    py = roots['tools/apm-speech-transfer/run.py'].read_text()
    py = once(py,'(0,1,2,3,4)','(0,5,6,7,8,9,10)')
    py = once(py,"'-I'+str(inc),","'-I'+str(inc),'-I'+str(HERE.parents[1]/'speexdsp-1.2.1/include'),")
    py = once(py,"str(sdk/'lib/libwebrtc.a'),", "str(sdk/'lib/libwebrtc.a'),str(HERE.parents[1]/'speexdsp-1.2.1/libspeexdsp/.libs/libspeexdsp.a'),")
    return c,py

def build_speex(archive, work):
    checked(archive,XIPH)
    with tarfile.open(archive, 'r:gz') as f:
        rows = f.getmembers()
        if (len(rows) != 170 or len({p.name for p in rows}) != len(rows)
                or sum(p.size for p in rows)>7_500_000 or
                any(not PurePosixPath(p.name).parts or PurePosixPath(p.name).parts[0]!='speexdsp-1.2.1'
                    or '..' in PurePosixPath(p.name).parts or not (p.isfile() or p.isdir()) for p in rows)):
            raise ValueError('not the expected upstream source tree')
        f.extractall(work,filter='data')
    source = work/'speexdsp-1.2.1'
    subprocess.run(['./configure','--disable-shared','--enable-static','CFLAGS=-O2 -fPIC'],cwd=source,check=True)
    subprocess.run(['make','-C','libspeexdsp','-j2'],cwd=source,check=True)

def main(sdk,clang,sdk_zip,xiph_zip,work):
    roots = pinned_sources()
    safe_work(work)
    build_speex(xiph_zip,work)
    c,py = derive()
    for name,p in roots.items():
        dest = work/name
        dest.parent.mkdir(parents=True,exist_ok=True)
        dest.write_bytes(p.read_bytes())
    folder = work/'tools/apm-speech-transfer'
    (folder/'check.cc').write_text(c)
    (folder/'run.py').write_text(py)
    (folder/'reference.h').write_bytes((HERE/'reference.h').read_bytes())
    subprocess.run([sys.executable,'-B',str(folder/'run.py'),str(sdk),str(clang),str(work/'private-elf'),str(sdk_zip)],check=True)

if __name__ == '__main__':
    if len(sys.argv) != 6:
        raise SystemExit('usage: compare.py SDK_DIR CLANG_DIR SDK_ZIP XIPH_SOURCE_TGZ FRESH_PRIVATE_DIR')
    main(*(Path(x).absolute() for x in sys.argv[1:]))
