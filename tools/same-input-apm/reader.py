"""One fixed synthetic sender, current original recording only; missing or unmatched is unknown."""
import os,re,stat,struct
from statistics import median
from pathlib import Path
CAP=512
ROW=struct.Struct('<IIQ16I')
NAMES=('input','actual','stock','linear','zero_decay','no_aec','err_rms','actual_rms','stock_rms')
def reduce(raw,start,stop):
 if len(raw)!=CAP*ROW.size or not 750<=stop-start<=1500:return None
 vv=[]
 for idx,row in enumerate(ROW.iter_unpack(raw)):
  seq,rate,ms,flags,n,samples,changed,*rest=row
  *levels,analog,delay,last=rest
  if not seq or seq!=last or idx!=seq%CAP or rate not in (8000,16000,32000,48000) or n!=10 or samples!=rate//10 or not start<=ms-95<=ms<=stop:continue
  if flags!=7 or changed>samples or len(levels)!=len(NAMES) or any(t>92000 for t in levels) or analog>256 or delay>501:continue
  vv.append((ms,seq,rate,changed,samples,levels,analog,delay))
 vv.sort()
 if len(vv)<6 or len({r[2] for r in vv})!=1 or any(b[1]!=a[1]+1 or not 45<=b[0]-a[0]<=175 for a,b in zip(vv,vv[1:])):return None
 valid=all(abs(t[1]-t[2])<=max(5,.07*max(t[1],t[2])) and t[6]<=max(12,.12*max(t[7],t[8])) for *_,t,analog,delay in vv)
 n=len(vv)
 return dict(n=n,valid_mirror=int(valid),**dict(zip(NAMES,[int(round(median(r[5][i] for r in vv))) for i in range(len(NAMES))])),
             changed_ppm=round(1e6*sum(r[3] for r in vv)/sum(r[4] for r in vv)),
             analog_min=min(r[6] for r in vv),analog_max=max(r[6] for r in vv),delay_min=min(r[7] for r in vv),delay_max=max(r[7] for r in vv))
def snapshot(c,start,stop):
 uid=os.geteuid();out={};folder=c.parent/'a'
 if not uid or uid!=os.getuid() or c.name!='c' or c.parent.parent!=Path('/tmp') or not re.fullmatch(r'rhgui-[a-z0-9_]{8}',c.parent.name):return out
 try:
  if any(not stat.S_ISDIR(p.lstat().st_mode) or p.resolve()!=p or stat.S_IMODE(p.lstat().st_mode)!=0o700 or p.lstat().st_uid!=uid for p in (c.parent,c,folder)):return out
  known=[]
  for i in range(4):
   try:fd=os.open(folder/f'zero-decay-apm-{i}.counts',os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC)
   except FileNotFoundError:continue
   with os.fdopen(fd,'rb') as f:
    s=os.fstat(f.fileno())
    if not stat.S_ISREG(s.st_mode) or s.st_nlink!=1 or s.st_uid!=uid or stat.S_IMODE(s.st_mode)!=0o600 or s.st_size!=ROW.size*CAP:continue
    v=reduce(f.read(ROW.size*CAP+1),start,stop)
    if v:known.append(v)
  if len(known)==1:out['a']=known[0]
 except (OSError,ValueError,TypeError):return {}
 return out
def report(label,data):
 if not re.fullmatch('[A-Z0-9_]{1,75}',label):return
 r=data.get('a')
 print('GPUI_NATIVE_SAME_INPUT '+label+' a '+('UNKNOWN' if r is None else ' '.join(k+'='+str(n) for k,n in r.items())),flush=True)
