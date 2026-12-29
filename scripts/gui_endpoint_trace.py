"""Disposable Linux fixture only: read numeric state of the two owned fake-device servers.
No stream setup, Pulse mutation, waveform, name, PID, path or source identifier leaves this module."""
import json
import os
from pathlib import Path
import re
import selectors
import stat
import subprocess as sp
import sys
import threading
import time

_PERMITTED=None
_KINDS=('sources','source-outputs','sinks','sink-inputs')
def permit_private(host_inode):
    from run_sfu_loopback_lab import require_isolation
    global _PERMITTED
    if sys.platform!='linux':raise ValueError('Refused non-fixture platform')
    require_isolation(host_inode,'testnet')
    _PERMITTED=(os.getpid(),os.stat('/proc/self/ns/net').st_ino)
def safe_label(s):
    return type(s) is str and re.fullmatch(r'[A-Z0-9_]{1,60}',s) is not None
def flag(value):
    if value is True or value=='yes':return 1
    if value is False or value=='no':return 0
    return -1
def numeric_volume(obj):
    try:
        vs=[c['value'] for c in obj['volume'].values()]
        if not 1<=len(vs)<=8 or any(type(v) is not int or not 0<=v<=262144 for v in vs) or len(set(vs))!=1:return -1
        return vs[0]
    except (AttributeError,KeyError,TypeError):return -1
def summarize(data,pid):
    if type(pid) is not int or pid<2 or set(data)!=set(_KINDS):raise ValueError()
    if any(type(rows) is not list or len(rows)>128 or any(type(row) is not dict for row in rows) for rows in data.values()):raise ValueError()
    def exact(kind,name):
        matches=[row for row in data[kind] if row.get('name')==name]
        if len(matches)!=1 or type(matches[0].get('index')) is not int:raise ValueError()
        return matches[0]
    source,sink=exact('sources','mic'),exact('sinks','out')
    def owner(kind,key,at):
        return [r for r in data[kind] if r.get(key)==at and
                isinstance(r.get('properties'),dict) and r['properties'].get('application.process.id')==str(pid)]
    cap=owner('source-outputs','source',source['index']);play=owner('sink-inputs','sink',sink['index'])
    c=cap[0] if len(cap)==1 else {};p=play[0] if len(play)==1 else {}
    sdk_state={'RUNNING':1,'IDLE':0,'SUSPENDED':2}
    return {'mic_pa':numeric_volume(source),'mic_muted':flag(source.get('mute')),'mic_count':len(cap),
            'mic_stream_pa':numeric_volume(c),'mic_corked':flag(c.get('corked')),'mic_stream_muted':flag(c.get('mute')),
            'out_state':sdk_state.get(sink.get('state'),-1),'out_pa':numeric_volume(sink),'out_count':len(play),
            'out_corked':flag(p.get('corked')),'out_stream_pa':numeric_volume(p),'out_stream_muted':flag(p.get('mute'))}

class Owned:
    def __init__(self,root,role,proc,env):
        self.role=role;self.root=Path(root);self.dir=self.root/role;self.proc=proc
        if (sys.platform!='linux' or _PERMITTED!=(os.getpid(),os.stat('/proc/self/ns/net').st_ino)
            or role not in ('a','b') or self.root.parent!=Path('/tmp') or not self.root.name.startswith('rhgui-')
            or any(p.resolve()!=p or not p.is_dir() or p.stat().st_uid!=os.geteuid() or p.stat().st_mode & 0o077 for p in (self.root,self.dir))):
            raise ValueError('Refused non-fixture endpoint')
        sock=self.dir/'pulse.sock';cfg=self.dir/'client.conf'
        if (env.get('PULSE_SERVER')!='unix:'+str(sock) or env.get('PULSE_CLIENTCONFIG')!=str(cfg) or
            not cfg.is_file() or cfg.is_symlink() or cfg.stat().st_uid!=os.geteuid() or cfg.stat().st_mode & 0o077 or
            cfg.stat().st_nlink!=1 or cfg.stat().st_size>64 or cfg.read_bytes()!=b'autospawn = no\n' or
            not isinstance(proc.args,list) or len(proc.args)!=1 or Path(proc.args[0]).name!='relayhush-desktop'):
            raise ValueError('Refused non-fixture endpoint')
        self.sock=sock;self.socket_id=self.token()
        self.env={'PULSE_SERVER':'unix:'+str(sock),'PULSE_CLIENTCONFIG':str(cfg),'LC_ALL':'C',
                  'XDG_RUNTIME_DIR':str(self.dir),'HOME':str(self.dir),'PATH':'/usr/bin:/bin'}
    def token(self):
        st=self.sock.lstat()
        if (not stat.S_ISSOCK(st.st_mode) or st.st_uid!=os.geteuid() or self.proc.poll() is not None
            or Path('/proc',str(self.proc.pid),'exe').resolve()!=Path(self.proc.args[0]).resolve()):
            raise ValueError('Lost fixture endpoint')
        return (st.st_dev,st.st_ino)
    def rows(self,kind):
        if kind not in _KINDS or self.token()!=self.socket_id:raise ValueError()
        p=sp.Popen(['/usr/bin/pactl','-f','json','list',kind],stdin=sp.DEVNULL,stdout=sp.PIPE,stderr=sp.DEVNULL,
                   env=self.env,cwd=self.dir)
        data=bytearray();end=time.monotonic()+.55
        try:
            with selectors.DefaultSelector() as sel:
                sel.register(p.stdout,selectors.EVENT_READ)
                while len(data)<=196608:
                    wait=end-time.monotonic()
                    if wait<=0 or not sel.select(wait):raise ValueError()
                    chunk=os.read(p.stdout.fileno(),min(16384,196609-len(data)))
                    if not chunk:break
                    data.extend(chunk)
                if len(data)>196608 or p.wait(timeout=.15)!=0:raise ValueError()
            return json.loads(data)
        finally:
            if p.poll() is None:p.kill();p.wait(timeout=.5)
            p.stdout.close()
    def take(self):
        return summarize({k:self.rows(k) for k in _KINDS},self.proc.pid)

class Trace:
    def __init__(self,owned,times):
        self.owned=owned;self.times=times;self.rows=[];self.stop=threading.Event()
    def __enter__(self):
        self.start=time.monotonic()
        def run():
            for offset in self.times:
                if self.stop.wait(max(0,self.start+offset-time.monotonic())):return
                t=time.monotonic()
                try:r=self.owned.take()
                except (ValueError,OSError,TypeError,KeyError,sp.SubprocessError):r=None
                finish=time.monotonic()
                self.rows.append((round(1000*(t-self.start)),round(1000*(finish-self.start)),r))
        threading.Thread(target=run,daemon=True).start()
        return self
    def __exit__(self,*_):
        self.stop.set() # Do not delay the original stimulus, receive checks or mic privacy gates.
    def report(self,label):
        if not safe_label(label):return
        for start,end,row in list(self.rows)[:8]:
            if 0<=start<=end<=15000:
                print(f'DISPOSABLE_PRIVATE_PA {label} {self.owned.role} begin_ms={start} end_ms={end} '+
                      (' '.join(f'{k}={row[k]}' for k in sorted(row)) if row else 'UNKNOWN'),flush=True)
