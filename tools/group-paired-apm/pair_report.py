"""Private, bounded, same-call aggregate rows. Never opens a device or PCM."""
import os, re, stat, struct
from pathlib import Path
from pair_counts_core import CAP, ROW as SINGLE, reduce
ROW=struct.Struct('<IIQIIIIIIII')
def reduce_pair(raw,start,stop):
    if (type(raw)!=bytes or len(raw)!=ROW.size*CAP or not (type(start)==type(stop)==int and 780<=stop-start<=1450)):return None
    small=[bytearray(SINGLE.size*CAP),bytearray(SINGLE.size*CAP)];flags=set()
    for i,(q,rate,ms,ir,it,orr,ot,f,n,paired,end) in enumerate(ROW.iter_unpack(raw)):
        if not (q and q%CAP==i and q==end and paired==1 and f<=7 and rate in (8000,16000,32000,48000)
                and start-300<=ms<=stop and n==10 and max(ir,orr)<=65536 and max(it,ot)<=131072):continue
        flags.add(f)
        for b,r,bnd in zip(small,(ir,orr),(it,ot)):
            SINGLE.pack_into(b,i*SINGLE.size,q,rate,ms,r,bnd,n,q)
    before,after=(reduce(bytes(b),start,stop) for b in small)
    return {'in':before,'out':after,'flags':next(iter(flags))} if len(flags)==1 and before and after else None
def snapshot(c,start,stop):
    results={};uid=os.geteuid()
    if not uid or uid!=os.getuid() or c.name!='c' or c.parent.parent!=Path('/tmp') or not re.fullmatch(r'rhgui-[a-z0-9_]{8}',c.parent.name):return results
    for role in 'ab':
        folder=c.parent/role
        try:
            if any(not stat.S_ISDIR(p.lstat().st_mode) or p.resolve()!=p or p.lstat().st_mode&0o077 or p.lstat().st_uid!=uid for p in (c.parent,c,folder)):continue
            live=[]
            for i in range(4):
                try:fd=os.open(folder/f'pair-apm-{i}.counts',os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC)
                except FileNotFoundError:continue
                with os.fdopen(fd,'rb') as f:
                    s=os.fstat(f.fileno())
                    if not stat.S_ISREG(s.st_mode) or s.st_nlink!=1 or s.st_uid!=uid or s.st_mode&0o077 or s.st_size!=ROW.size*CAP:continue
                    v=reduce_pair(f.read(ROW.size*CAP+1),start,stop)
                    if v:live.append(v)
            if len(live)==1:results[role]=live[0]
        except (OSError,ValueError,TypeError):pass
    return results
def report(label,data):
    if not isinstance(label,str) or not re.fullmatch('[A-Z0-9_]{1,75}',label):return
    for role in 'ab':
        v=data.get(role)
        if not v:print(f'GPUI_PAIRED_APM_{role.upper()}_{label} UNKNOWN',flush=True);continue
        f=v['flags']
        for k,r in enumerate(('CORE','CORE_WITH_400MS_HISTORY')):
            a,b=v['in'][k],v['out'][k]
            print(f'GPUI_PAIRED_APM_{role.upper()}_{label} {r} aec={f&1} ns={(f>>1)&1} agc={(f>>2)&1} n={a[0]} '+
                  ' '.join(x+'='+str(y) for x,y in zip(('in_rms_min','in_rms_med','in_rms_max','in_tone_min','in_tone_med','in_tone_max',
                  'out_rms_min','out_rms_med','out_rms_max','out_tone_min','out_tone_med','out_tone_max'),a[1:]+b[1:])),flush=True)
