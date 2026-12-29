"""Private fixed-count rows only. Never read arbitrary paths, devices or PCM."""
import os,re,stat,struct
from statistics import median_low
from pathlib import Path
ROW=struct.Struct('<IIQIIII');CAP=512
def reduce(raw,start,stop):
    if type(raw)!=bytes or len(raw)!=ROW.size*CAP or not (type(start)==type(stop)==int and 780<=stop-start<=1450):return None
    samples=[]
    for i,(first,rate,ms,rms,tone,n,last) in enumerate(ROW.iter_unpack(raw)):
        # 100-ms frames must fit entirely inside the measured range; also show a separate 400-ms pre-roll.
        if (first and first==last and first%CAP==i and rate in (8000,16000,32000,48000) and n==10 and
            0<=rms<=65536 and 0<=tone<=131072 and start-400+100<=ms<=stop):
            samples.append((ms,first,rate,rms,tone))
    samples.sort()
    if not samples or len({r[2] for r in samples})!=1:return None
    def totals(rows,a,b):
        if not rows or rows[0][0]>a+190 or rows[-1][0]<b-160:return None
        if not all(45<=v[0]-u[0]<=185 and v[1]==u[1]+1 for u,v in zip(rows,rows[1:])):return None
        if not 6<=len(rows)<=19:return None
        def stat3(idx):
            vs=[v[idx] for v in rows];return (min(vs),median_low(vs),max(vs))
        return (len(rows),*stat3(3),*stat3(4))
    a=totals([r for r in samples if r[0]>=start+100],start,stop)
    b=totals(samples,start-400,stop)
    return (a,b) if a and b else None
def snapshot(c,start,stop):
    out={};uid=os.geteuid()
    if not uid or c.name!='c' or c.parent.parent!=Path('/tmp') or not re.fullmatch('rhgui-[a-z0-9_]{8}',c.parent.name):return out
    for role in 'ab':
        d=c.parent/role
        try:
            if any(not stat.S_ISDIR(p.lstat().st_mode) or p.resolve()!=p or p.lstat().st_mode&0o077 or p.lstat().st_uid!=uid for p in (c.parent,d)):continue
            vals=[]
            for i in range(4):
                try:fd=os.open(d/f'post-apm-{i}.counts',os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC)
                except FileNotFoundError:continue
                with os.fdopen(fd,'rb') as f:
                    s=os.fstat(f.fileno())
                    if not stat.S_ISREG(s.st_mode) or s.st_nlink!=1 or s.st_uid!=uid or s.st_mode&0o077 or s.st_size!=ROW.size*CAP:continue
                    v=reduce(f.read(ROW.size*CAP+1),start,stop)
                    if v:vals.append(v)
            if len(vals)==1:out[role]=vals[0]
        except (OSError,ValueError,TypeError):pass
    return out
def report(label,data):
    if not re.fullmatch('[A-Z0-9_]{1,75}',label):return
    for role in 'ab':
        v=data.get(role)
        if not v:print(f'GPUI_POST_APM_{role.upper()}_{label} UNKNOWN',flush=True);continue
        for tag,stats in zip(('CORE','CORE_WITH_400MS_HISTORY'),v):
            print(f'GPUI_POST_APM_{role.upper()}_{label} {tag} '+' '.join(f'{k}={x}' for k,x in zip(('n','rms_min','rms_med','rms_max','tone_min','tone_med','tone_max'),stats)),flush=True)
