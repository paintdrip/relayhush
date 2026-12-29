"""Private per-tone aggregates only; do not export numerical records, waveform or wall clock."""
import math,os,re,stat,struct
from statistics import median
from pathlib import Path
ROW=struct.Struct('<IIQIII8iI')
CAP=512
def reduce(raw,start,stop,hz):
    if hz not in (400,700) or len(raw)!=2*CAP*ROW.size or not 750<=stop-start<=1500:return None
    data=[[],[]]
    for slot,row in enumerate(ROW.iter_unpack(raw)):
        seq,rate,ms,flags,n,ch,*values,last=row
        if not seq or seq!=last or (slot%CAP)!=seq%CAP or rate not in (8000,16000,32000,48000) or flags>7 or n!=10 or ch not in (1,2) or not start<=ms-95<=ms<=stop:continue
        if any(abs(v)>65536 for v in values):continue
        data[slot//CAP].append((ms,seq,rate,flags,ch,[complex(values[i],values[i+1]) for i in range(0,8,2)]))
    cc,rr=[sorted(r) for r in data]
    if min(len(cc),len(rr))<6:return None
    if any(len({(v[2],v[3],v[4]) for v in lane})!=1 or any(b[1]!=a[1]+1 or not 40<=b[0]-a[0]<=175 for a,b in zip(lane,lane[1:])) for lane in (cc,rr)):return None
    if cc[0][3]!=rr[0][3]:return None
    pairs=[];used=set()
    for c in cc:
        d=sorted((abs(r[0]-c[0]),i) for i,r in enumerate(rr))
        if d[0][0]>45 or d[0][0]==d[1][0]:continue
        skew,i=d[0]
        if i in used:return None
        used.add(i);pairs.append((c[5],rr[i][5],skew))
    if len(pairs)<6:return None
    own,other=(0,1) if hz==400 else (1,0)
    def mid(fn):return int(round(median(fn(a,b) for a,b,_ in pairs)))
    phase=[]
    for a,b,_ in pairs:
        x=a[own];y=b[own]
        if abs(x)>=40 and abs(y)>=5:phase.append(x.conjugate()*y/(abs(x)*abs(y)))
    level=mid(lambda a,b:abs(a[own]));ref=mid(lambda a,b:abs(b[own]))
    return dict(n=len(pairs),flags=cc[0][3],capture_channels=cc[0][4],reverse_channels=rr[0][4],
                max_skew_ms=max(t for _,_,t in pairs),input_own=level,input_other=mid(lambda a,b:abs(a[other])),
                render_own=ref,render_other=mid(lambda a,b:abs(b[other])),output_own=mid(lambda a,b:abs(a[2+own])),
                output_other=mid(lambda a,b:abs(a[2+other])),own_ppm=round(1e6*ref/level) if level>=40 else -1,
                phase_ppm=min(1000000,round(abs(sum(phase)/len(phase))*1e6)) if len(phase)==len(pairs) else -1)

def snapshot(c,start,stop):
    out={};uid=os.geteuid()
    if not uid or uid!=os.getuid() or c.name!='c' or c.parent.parent!=Path('/tmp') or not re.fullmatch(r'rhgui-[a-z0-9_]{8}',c.parent.name):return out
    for role,hz in [('a',400),('b',700)]:
        folder=c.parent/role
        try:
            if any(not stat.S_ISDIR(p.lstat().st_mode) or p.resolve()!=p or stat.S_IMODE(p.lstat().st_mode)!=0o700 or p.lstat().st_uid!=uid for p in (c.parent,c,folder)):continue
            live=[]
            for i in range(4):
                try:fd=os.open(folder/f'render-ref-{i}.counts',os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC)
                except FileNotFoundError:continue
                with os.fdopen(fd,'rb') as f:
                    s=os.fstat(f.fileno())
                    if not stat.S_ISREG(s.st_mode) or s.st_nlink!=1 or s.st_uid!=uid or stat.S_IMODE(s.st_mode)!=0o600 or s.st_size!=2*ROW.size*CAP:continue
                    row=reduce(f.read(2*ROW.size*CAP+1),start,stop,hz)
                    if row is not None:live.append(row)
            if len(live)==1:out[role]=live[0]
        except (OSError,ValueError,TypeError):continue
    return out

def report(label,data):
    if not re.fullmatch('[A-Z0-9_]{1,75}',label):return
    for role in 'ab':
        v=data.get(role)
        print('GPUI_NATIVE_RENDER_REF '+label+' '+role+' '+('UNKNOWN' if not v else ' '.join(k+'='+str(n) for k,n in v.items())),flush=True)
