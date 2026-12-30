"""Only locally generated deterministic frames; the native ordinary output must stay byte-for-byte identical."""
import hashlib,importlib.util,os,shlex,socket,subprocess,sys,tempfile
from pathlib import Path
from reader import CAP,ROW,snapshot
HERE=Path(__file__).resolve().parent
def check(ok,why):
 if not ok:raise ValueError(why)
def build(sdk,clang,dest,archive,headers):
 p=HERE.parent/'apm-window-control/run.py'
 check(hashlib.sha256(p.read_bytes()).hexdigest()=='5a09a3bad92a64d0bea4455e67ebcb7c67eedf68a10bea89790eb8b05fdf4967','original verify routine changed')
 sp=importlib.util.spec_from_file_location('compare_official',p);m=importlib.util.module_from_spec(sp);sp.loader.exec_module(m);m.verify(sdk,clang,archive)
 vals=[line.split(' = ',1)[1] for line in (sdk/'webrtc.ninja').read_text().splitlines() if line.startswith('defines = ')]
 check(len(vals)==1,'official definitions');df=shlex.split(vals[0]);check(df and all(v.startswith('-D') for v in df),'defines only');inc=sdk/'include'
 cmd=[str(clang/'bin/clang++'),'-std=c++20','-O2','-fno-exceptions','-fno-rtti','-nostdinc++','-fuse-ld=lld',*df,'-isystem',str(inc/'buildtools/third_party/libc++'),'-isystem',str(inc/'third_party/libc++/src/include'),'-I'+str(inc),'-I'+str(inc/'third_party/abseil-cpp'),'-I'+str(inc/'out-x64-release/gen'),'-I'+str(headers),str(HERE/'self_check.cc'),str(sdk/'lib/libwebrtc.a'),'-pthread','-ldl','-lm','-o',str(dest)]
 subprocess.run(cmd,check=True)
 for fmt in ('s16','float','stereo-s16','stereo-float','two-threads','zero-decay'):subprocess.run([str(dest),'memory',fmt],check=True)
def gated(exe):
 check(os.geteuid()==os.getuid()!=0,'ordinary runner required')
 with tempfile.TemporaryDirectory(prefix='rhgui-',dir='/tmp') as td:
  root=Path(td);a=root/'a';b=root/'b';c=root/'c'
  for p in (a,b,c):p.mkdir(mode=0o700)
  def go(p,fmt):subprocess.run([str(exe),'gated',fmt],cwd=p,env=dict(os.environ,XDG_RUNTIME_DIR=str(p),PULSE_SERVER='unix:'+str(p/'pulse.sock')),check=True)
  def flag(p):
   fd=os.open(p/'allow-only-synthetic-post-apm',os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600);os.write(fd,b'1');os.close(fd)
  with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as sa,socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as sb:
   sa.bind(str(a/'pulse.sock'));sb.bind(str(b/'pulse.sock'))
   go(a,'s16');check(not list(a.glob('*.counts')),'no flag must be inert')
   flag(b);go(b,'s16');check(not list(b.glob('*.counts')),'another player must remain untouched')
   flag(a);go(a,'s16');raw=(a/'zero-decay-apm-0.counts').read_bytes();check(len(raw)==CAP*ROW.size,'one numeric ring')
   rr=[r for r in ROW.iter_unpack(raw) if r[0] and r[0]==r[-1]];check(len(rr)>=8,'real SDK frames missing')
   stop=max(r[2] for r in rr)+1;v=snapshot(c,stop-1001,stop).get('a')
   check(v and v['n']>=6 and v['valid_mirror']==1 and abs(v['input']-6000)<=2 and v['changed_ppm']==0 and v['analog_min']==212,'complete gated SDK mirror qualification')
   print('GPUI_GATED_NATIVE_SAME_INPUT '+' '.join(str(k)+'='+str(t) for k,t in v.items()),flush=True)
if __name__=='__main__':
 check(sys.argv[1] in ('build','gated'),'known operation')
 if sys.argv[1]=='build':build(*(Path(i).resolve() for i in sys.argv[2:]))
 else:gated(Path(sys.argv[2]).resolve())
