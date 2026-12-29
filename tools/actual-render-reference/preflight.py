"""Private numeric, no microphone, no server, no user data. Never copy or export the executable."""
import importlib.util,os,shlex,socket,subprocess,sys,tempfile
from pathlib import Path
from report import ROW,CAP,reduce,snapshot
HERE=Path(__file__).resolve().parent
def check(ok,why):
    if not ok:raise ValueError(why)
def build(sdk,clang,dest,archive,headers):
    sp=importlib.util.spec_from_file_location('offline_official',HERE.parent/'apm-window-control/run.py');v=importlib.util.module_from_spec(sp);sp.loader.exec_module(v)
    v.verify(sdk.resolve(),clang.resolve(),archive.resolve())
    vals=[line.split(' = ',1)[1] for line in (sdk/'webrtc.ninja').read_text().splitlines() if line.startswith('defines = ')]
    check(len(vals)==1,'official compiler definitions missing');flags=shlex.split(vals[0]);check(flags and all(s.startswith('-D') for s in flags),'expected defines')
    inc=sdk/'include'
    cmd=[str(clang/'bin/clang++'),'-std=c++20','-O2','-fno-exceptions','-fno-rtti','-nostdinc++','-fuse-ld=lld',*flags,
         '-isystem',str(inc/'buildtools/third_party/libc++'),'-isystem',str(inc/'third_party/libc++/src/include'),'-I'+str(inc),
         '-I'+str(inc/'third_party/abseil-cpp'),'-I'+str(inc/'out-x64-release/gen'),'-I'+str(headers),str(HERE/'self_check.cc'),
         str(sdk/'lib/libwebrtc.a'),'-pthread','-ldl','-lm','-o',str(dest)]
    subprocess.run(cmd,check=True)
    for variant in ('coherent','alternate'):subprocess.run([str(dest),'memory',variant],check=True)
def gated(exe):
    check(os.geteuid()==os.getuid()!=0,'ordinary runner required')
    with tempfile.TemporaryDirectory(prefix='rhgui-',dir='/tmp') as td:
        root=Path(td);a=root/'a';c=root/'c';a.mkdir(mode=0o700);c.mkdir(mode=0o700)
        ev=dict(os.environ,XDG_RUNTIME_DIR=str(a),PULSE_SERVER='unix:'+str(a/'pulse.sock'))
        with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as sock:
            sock.bind(str(a/'pulse.sock'))
            def go(phase):subprocess.run([str(exe),'gated',phase],cwd=a,env=ev,check=True)
            go('coherent');check(not list(a.glob('*.counts')),'numeric file without explicit fixture consent')
            f=a/'allow-only-synthetic-post-apm';fd=os.open(f,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600);os.write(fd,b'1');os.close(fd)
            for phase in ('coherent','alternate'):
                go(phase);r=a/'render-ref-0.counts';raw=r.read_bytes();check(len(raw)==2*CAP*ROW.size,'full bounded ring required')
                ten=[r for r in ROW.iter_unpack(raw) if r[0] and r[0]==r[-1] and r[0]<=13]
                check(len(ten)>=26,'missing capture/reverse callback');stop=max(r[2] for r in ten)+1
                val=snapshot(c,stop-1001,stop).get('a');check(val is not None and 6<=val['n']<=10 and val['flags']==7,'bounded real APM reader window')
                check(abs(val['input_own']-6000)<=2 and abs(val['render_own']-72)<=2 and abs(val['render_other']-4000)<=2,'S16/amplitude/order')
                check(val['phase_ppm']>990000 if phase=='coherent' else 0<=val['phase_ppm']<210000,'phase/order')
                print('GPUI_GATED_NATIVE_REFERENCE '+phase+' '+str(val),flush=True);r.unlink()
if __name__=='__main__':
    check(sys.argv[1] in ('build','gated'),'known operation')
    if sys.argv[1]=='build':build(*(Path(i).resolve() for i in sys.argv[2:]))
    else:gated(Path(sys.argv[2]).resolve())
