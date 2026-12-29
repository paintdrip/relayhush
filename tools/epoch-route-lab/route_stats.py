"""Private hosted-fixture device lifecycle. Never reads an audio sample or a process log."""
import os
import re
import stat
import struct
from pathlib import Path

RECORD=struct.Struct('<BBHI')
BOUND=192
KEYS='factories processors api_start api_stop native_start native_stop switch_start switch_stop terminated native_closed reopened eligible max_closed'.split()
FIELDS={3:'api_start',4:'api_stop',5:'native_start',6:'native_stop',7:'switch_start',8:'switch_stop',9:'terminated'}

def reduce_events(raw):
    if not raw or len(raw)%RECORD.size or len(raw)>=BOUND*RECORD.size:raise ValueError('incomplete or over-limit event file')
    result=dict.fromkeys(KEYS,0);closed=False
    for i,(tag,flags,count,seq) in enumerate(RECORD.iter_unpack(raw),1):
        if seq!=i or not 1<=tag<=9 or (tag==1)!=(i==1) or count>9999:raise ValueError('unexpected event')
        if tag==9:
            if flags or count:raise ValueError('unknown termination metadata')
            result['terminated']+=1;closed=False;continue
        if tag<=4:
            if flags or count:raise ValueError('unexpected metadata')
            name={1:'factories',2:'processors'}.get(tag,FIELDS.get(tag))
            result[name]+=1
            if tag==2 and result[name]!=1:raise ValueError('ambiguous capture processors in one factory')
            continue
        result[FIELDS[tag]]+=1
        present,ok,was,now,paired=(bool(flags&(1<<n)) for n in range(5))
        if flags>=32 or (not present and (was or now or not ok)) or (count and not paired):raise ValueError('unknown device flags')
        open_edge=tag in (5,7) and present and ok and not was and now
        stop_edge=tag in (6,8) and present and ok and was and not now
        if paired!=(open_edge and closed):raise ValueError('unpaired device interval')
        if paired:
            result['reopened']+=1;result['eligible']+=int(count>=20)
            result['max_closed']=max(result['max_closed'],count)
            if not result['processors']:raise ValueError('no measured capture processor')
        if stop_edge:closed=True;result['native_closed']+=1
        # A live driver without a certified transition invalidates a prior closed interval.
        if now:closed=False
    return result

def owned_dir(p):
    s=p.lstat()
    return bool(stat.S_ISDIR(s.st_mode) and s.st_uid==os.geteuid() and stat.S_IMODE(s.st_mode)==0o700)

def valid_root(root,role):
    root=Path(root)
    if os.getuid()!=os.geteuid() or not os.geteuid() or role not in ('a','b','c') or root.parent!=Path('/tmp') or not re.fullmatch(r'rhgui-[a-zA-Z0-9_]{8}',root.name) or not owned_dir(root) or not owned_dir(root/role):raise ValueError('not an isolated role')

def enable(root,role,env):
    valid_root(root,role)
    folder=Path(root)/role;sock=folder/'pulse.sock';s=sock.lstat()
    if env.get('XDG_RUNTIME_DIR')!=str(folder) or env.get('PULSE_SERVER')!='unix:'+str(sock) or not stat.S_ISSOCK(s.st_mode) or s.st_uid!=os.geteuid():raise ValueError('not the isolated device')
    with os.fdopen(os.open(folder/'allow-ephemeral-device-route',os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_WRONLY,0o600),'wb') as f:f.write(b'1')

def read_leaf(dirfd,name):
    # Fixed basename + no links, same uid/mode/nlink, strict bounded read.
    if not re.fullmatch(r'device-route-[0-3]\.bin',name):raise ValueError('unknown owned numeric table')
    fd=os.open(name,os.O_NOFOLLOW|os.O_NONBLOCK|os.O_RDONLY,dir_fd=dirfd)
    with os.fdopen(fd,'rb') as f:
        s=os.fstat(f.fileno())
        if not stat.S_ISREG(s.st_mode) or stat.S_IMODE(s.st_mode)!=0o600 or s.st_nlink!=1 or s.st_uid!=os.geteuid() or s.st_size>=BOUND*RECORD.size:raise ValueError('invalid numeric table')
        return reduce_events(f.read(BOUND*RECORD.size))

def summarize(root,roles,emit=print):
    complete=True
    for role in roles:
        try:
            valid_root(root,role);folder=Path(root)/role
            fd=os.open(folder,os.O_DIRECTORY|os.O_NOFOLLOW|os.O_RDONLY)
            try:
                tables=sorted(n for n in os.listdir(fd) if n.startswith('device-route-'))
                if not tables or tables!=[f'device-route-{i}.bin' for i in range(len(tables))]:raise ValueError('missing factory receipts')
                rows=[read_leaf(fd,n) for n in tables]
            finally:os.close(fd)
            totals={k:(max if k=='max_closed' else sum)(row[k] for row in rows) for k in KEYS}
            emit('GPUI_DEVICE_ROUTE '+role+' '+' '.join(k+'='+str(totals[k]) for k in KEYS),flush=True)
            if not totals['processors'] or (role in 'ab' and not totals['reopened']):complete=False
        except (OSError,ValueError):
            emit('GPUI_DEVICE_ROUTE_MISSING '+role,flush=True);complete=False
    return complete
