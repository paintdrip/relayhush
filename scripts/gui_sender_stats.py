"""Only typed aggregates from the isolated synthetic sender-stat feature.

No user identity, plaintext token, path, PCM, or arbitrary SDK JSON in output.
The original numeric gate remains authoritative; missing marker/data is UNKNOWN.
"""
from pathlib import Path
import json
import os
import time

FIELDS={'elapsed_ms':(1000,4000),'duration_ms':(500,4000),'rms_ppm':(0,1_000_000),
        'packets':(1,1000),'bytes':(1,10_000_000)}


def checked_result(value,seq):
    if not isinstance(value,dict) or type(value.get('seq')) is not int or value['seq']!=seq:
        return None
    if value.get('status')!='known' or set(value)!={'seq','status',*FIELDS}:
        return None
    if any(type(value[k]) is not int or not lo<=value[k]<=hi for k,(lo,hi) in FIELDS.items()):
        return None
    if abs(value['duration_ms']-value['elapsed_ms'])>500:
        return None
    return {k:value[k] for k in FIELDS}


class SenderBrackets:
    def __init__(self,root,envs,accounts,call,host_netns):
        self.root=Path(root)
        self.roles=('a','b')
        if self.root.parent!=Path('/tmp') or not self.root.name.startswith('rhgui-') or self.root.resolve()!=self.root:
            raise ValueError('private sender fixture scope')
        if type(host_netns) is not int or host_netns<=0:
            raise ValueError('private namespace proof')
        actual=os.stat('/proc/self/ns/net').st_ino
        if actual==host_netns:raise ValueError('private namespace proof')
        room=call.split('/')
        if len(room)!=5 or room[:3]!=['','api','spaces'] or room[4]!='call':
            raise ValueError('exact private room')
        room_id=int(room[3])
        if room_id<=0:raise ValueError('exact private room')
        for role in self.roles:
            directory=self.root/role
            if (directory.resolve()!=directory or not directory.is_dir() or
                any(p.stat().st_uid!=os.geteuid() or p.stat().st_mode&0o077 for p in (self.root,directory)) or
                not (directory/'pulse.sock').is_socket() or
                envs[role].get('PULSE_SERVER')!='unix:'+str(directory/'pulse.sock')):
                raise ValueError('private sender fixture scope')
            uid=accounts[role]['user_id']
            if type(uid) is not int or uid<=0:raise ValueError('exact fixture account')
            scope={'user_id':uid,'room_id':room_id,'host_netns':host_netns,'private_netns':actual}
            with (directory/'sender-scope.json').open('x',encoding='ascii') as marker:
                json.dump(scope,marker,separators=(',',':'))
            envs[role]['RH_SYNTHETIC_SENDER_DIR']=str(directory)

    def marker(self,seq,part):
        if type(seq) is not int or not 1<=seq<=64 or part not in ('begin','end'):
            return
        for role in self.roles:
            try:
                # The sender recorder never waits for these diagnostics.
                with (self.root/role/f'sender-{seq}-{part}').open('xb') as f:f.write(b'1')
            except OSError:
                # Absence will be printed as UNKNOWN, never recovered by a retry.
                pass

    def report(self,label,seq):
        if (type(seq) is not int or not 1<=seq<=64 or not isinstance(label,str)
            or not label.isascii() or not 1<=len(label)<=60
            or any(c not in 'ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_' for c in label)):
            return
        # Called only after the actual measured interval has finished.
        until=time.monotonic()+1.
        while time.monotonic()<until and not all((self.root/role/f'sender-{seq}-result').is_file() for role in self.roles):
            time.sleep(.025)
        for role in self.roles:
            value=None
            try:
                directory=self.root/role
                path=directory/f'sender-{seq}-result'
                ack=directory/f'sender-{seq}-ack'
                if (not path.is_symlink() and path.is_file() and 0<path.stat().st_size<=512 and
                    not ack.is_symlink() and ack.is_file() and ack.stat().st_size==1 and ack.read_bytes()==b'1'):
                    value=checked_result(json.loads(path.read_text(encoding='ascii')),seq)
            except (OSError,ValueError,TypeError):
                pass
            fields=' '.join(f'{key}={value[key]}' for key in FIELDS) if value else 'UNKNOWN'
            print(f'GPUI_PRIVATE_SENDER_SOURCE_{role.upper()} {label} {fields}',flush=True)
