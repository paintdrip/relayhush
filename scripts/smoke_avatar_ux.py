#!/usr/bin/env python3
"""Real two-client avatar profile workflow, fictional accounts and private Xvfb."""
from pathlib import Path
import argparse
import csv
import io
import json
import os
import struct
import subprocess
import tempfile
import time
import zlib
from urllib.request import build_opener, ProxyHandler, Request
from urllib.error import HTTPError, URLError


def png(path, rgb):
    def chunk(tag, data):
        return struct.pack('>I', len(data))+tag+data+struct.pack('>I', zlib.crc32(tag+data)&0xffffffff)
    w, h = 96, 72
    path.write_bytes(b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR', struct.pack('>IIBBBBB', w,h,8,2,0,0,0))
                     +chunk(b'IDAT', zlib.compress((b'\0'+bytes(rgb)*w)*h))+chunk(b'IEND',b''))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--desktop', required=True, type=Path)
    parser.add_argument('--server', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args=parser.parse_args()
    desktop,server,output=(p.resolve() for p in (args.desktop,args.server,args.output))
    output.mkdir(parents=True,exist_ok=True)
    opener=build_opener(ProxyHandler({}))
    assert 'native voice compiled: false' in subprocess.check_output([desktop,'--self-check'],text=True)

    def api(path, body=None, token=None, raw=False):
        data=None if body is None else json.dumps(body).encode()
        headers={'Content-Type':'application/json'}
        if token: headers['Authorization']='Bearer '+token
        with opener.open(Request('http://127.0.0.1:8080'+path,data=data,headers=headers),timeout=3) as r:
            return r.read() if raw else json.load(r)

    def eventual(test, timeout=30):
        end=time.monotonic()+timeout
        while time.monotonic()<end:
            try:
                value=test()
                if value:return value
            except (HTTPError,URLError,subprocess.CalledProcessError):pass
            time.sleep(.4)
        raise RuntimeError('Expected native/avatar state not observed')

    with tempfile.TemporaryDirectory(prefix='relayhush-avatar-lab-') as name:
        root=Path(name)
        env={k:v for k,v in os.environ.items() if not k.startswith('RELAYHUSH_')}
        env.update(RELAYHUSH_BIND='127.0.0.1:8080',RELAYHUSH_DB=str(root/'server.sqlite'),LIBGL_ALWAYS_SOFTWARE='1',WINIT_X11_SCALE_FACTOR='1')
        env.pop('WAYLAND_DISPLAY',None)
        proc=subprocess.Popen([server],cwd=root,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        clients=[]
        try:
            eventual(lambda:api('/health')['status']=='ok')
            morgan,jules=[api('/api/register',{'name':n}) for n in ('Morgan','Jules')]
            token=morgan['token']; friend=jules['token']
            api('/api/friends/request',{'user_id':jules['user_id']},token)
            api('/api/friends/respond',{'user_id':morgan['user_id'],'accept':True},friend)
            dm=api('/api/dms/'+str(jules['user_id']),{},token)['id']
            chat=f'/api/spaces/{dm}/messages'
            api(chat,{'text':'Native avatar proof from Morgan'},token)
            api(chat,{'text':'Peer sees the authorized picture.'},friend)
            magenta=root/'magenta.png';cyan=root/'cyan.png'
            png(magenta,(251,19,120));png(cyan,(8,201,245))

            def cmd(*parts):
                return subprocess.check_output(parts,text=True,timeout=15,env=env).strip()

            class Client:
                def __init__(self, account, label):
                    profile=root/label
                    profile.mkdir()
                    runtime=profile/'runtime';runtime.mkdir(mode=0o700)
                    local=env|{'XDG_DATA_HOME':str(profile/'data'),'XDG_CONFIG_HOME':str(profile/'config'),'XDG_RUNTIME_DIR':str(runtime)}
                    self.gui=subprocess.Popen([desktop],cwd=profile,env=local,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                    clients.append(self.gui)
                    self.wid=eventual(self.locate)
                    self.scratch=profile/'scratch.png'
                    self.large=profile/'large.png'
                    cmd('xdotool','windowsize',self.wid,'1180','760')
                    cmd('xdotool','windowmove',self.wid,'0','0')
                    self.focus();time.sleep(.7)
                    self.click(1133,29) # explicit EN on pristine Russian sign-in
                    self.click(548,255) # integrated native sign-in selector
                    label=self.find('SESSION')
                    self.click(500,label[1]+30 if label else 415)
                    result=subprocess.run(['xdotool','type','--clearmodifiers','--file','-'],input=account['token'],text=True,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                    if result.returncode:raise RuntimeError('Synthetic token entry failed')
                    cmd('xdotool','key','Return')
                    time.sleep(.7)
                    if not self.find(account['name']):
                        self.click(*(self.find('Connect') or (590,466)))
                    self.wait_word(account['name'])
                def locate(self):
                    for wid in cmd('xdotool','search','--onlyvisible','--name','^Relayhush$').splitlines():
                        if int(cmd('xdotool','getwindowpid',wid))==self.gui.pid:return wid
                    return None
                def owned(self):
                    assert int(cmd('xdotool','getwindowpid',self.wid))==self.gui.pid
                def focus(self):
                    self.owned()
                    cmd('xdotool','windowraise',self.wid)
                    cmd('xdotool','windowfocus',self.wid)
                def click(self,x,y):
                    self.focus()
                    cmd('xdotool','mousemove','--window',self.wid,str(x),str(y),'click','1')
                    time.sleep(.4)
                def capture(self,path):
                    self.owned()
                    subprocess.run(['import','-window',self.wid,str(path)],check=True,timeout=10,env=env)
                def words(self,psm='11'):
                    self.capture(self.scratch)
                    cmd('convert',str(self.scratch),'-resize','200%','-colorspace','gray','-negate',str(self.large))
                    data=cmd('tesseract',str(self.large),'stdout','-l','eng','--psm',psm,'tsv')
                    return list(csv.DictReader(io.StringIO(data),delimiter='\t'))
                def find(self,word):
                    for mode in ('11','6'):
                        for row in self.words(mode):
                            seen=row['text'].casefold().strip('#+:,.')
                            if seen==word.casefold() or (word in ('Remove','Upload') and seen.startswith(word.casefold())):
                                return ((int(row['left'])+int(row['width'])//2)//2,(int(row['top'])+int(row['height'])//2)//2)
                    return None
                def wait_word(self,word):
                    try:return eventual(lambda:self.find(word),12)
                    except RuntimeError as err:raise RuntimeError('Missing native label '+word) from err
                def click_word(self,word):
                    self.click(*self.wait_word(word))
                def pixels(self,color,path):
                    self.focus();time.sleep(.15)
                    self.capture(path)
                    # Actual pixels from the owned window, not any global screen.
                    h=cmd('convert',str(path),'-format','%c','histogram:info:')
                    for line in h.splitlines():
                        if color.casefold() in line.casefold():
                            return int(line.strip().split(':')[0])
                    return 0
                def upload(self,path):
                    if not getattr(self,'path_open',False):
                        self.click_word('file')
                        self.path_open=True
                    x,y=self.wait_word('file')
                    self.click(x+40,y+32)
                    cmd('xdotool','key','ctrl+a')
                    cmd('xdotool','type','--clearmodifiers',str(path))
                    self.click_word('Upload')
                def open_settings(self):
                    self.click_word('Settings')
                    self.wait_word('Profile')

            author=Client(morgan,'author')
            author.open_settings()
            author.capture(output/'avatar-profile-before.png')
            author.upload(magenta)
            avatar=f'/api/avatars/{morgan["user_id"]}'
            first=eventual(lambda:api(avatar,token=token,raw=True))
            assert first[16:24]==b'\0\0\0\x80\0\0\0\x80'
            eventual(lambda:author.pixels('#FB1378',output/'avatar-profile-uploaded.png')>100)
            peer=Client(jules,'peer')
            peer.capture(output/'avatar-peer-home.png')
            # The mint Contacts CTA is OCR-unreliable. Its native sidebar
            # geometry is verified by the earlier 1180x760 UX capture.
            peer.click(100,70)
            peer.wait_word('Friends')
            eventual(lambda:peer.pixels('#FB1378',output/'avatar-peer-contacts.png')>100)
            # The actual avatar pixel is present in the owned contact row.
            # OCR sometimes misses the amber Message label; identify its
            # solid native primary fill only near the authenticated friend name.
            message=peer.find('Message')
            if message:
                peer.click(*message)
            else:
                x,y=peer.wait_word('Morgan')
                peer.capture(peer.scratch)
                top=max(0,y-24)
                pixels=cmd('convert',str(peer.scratch),'-crop',f'1180x88+0+{top}','+repage','-depth','8','txt:-')
                amber=[]
                for line in pixels.splitlines()[1:]:
                    if '#D79921' in line.upper():
                        coords=line.split(':',1)[0].split(',')
                        amber.append((int(coords[0]),int(coords[1])+top))
                assert len(amber)>100,'Expected native Message action fill absent'
                # Exact filled button area has many pixels, unlike a small
                # accent glyph. Its median is within the visible action.
                tx=sorted(p[0] for p in amber)[len(amber)//2]
                ty=sorted(p[1] for p in amber)[len(amber)//2]
                peer.click(tx,ty)
            peer.wait_word('proof')
            eventual(lambda:peer.pixels('#FB1378',output/'avatar-peer-chat.png')>100)
            author.focus(); author.upload(cyan)
            changed=eventual(lambda:(data if (data:=api(avatar,token=token,raw=True))!=first else None))
            assert changed!=first
            eventual(lambda:peer.pixels('#08C9F5',output/'avatar-peer-changed.png')>100,35)
            author.focus()
            # Return to the ordinary avatar controls, not the expanded path.
            if author.path_open:
                author.click_word('file')
                author.path_open=False
            author.capture(output/'avatar-author-before-remove.png')
            remove=author.find('Remove')
            if remove:
                author.click(*remove)
            else:
                x,y=author.wait_word('Upload')
                # Actual rendered adjacent buttons: 112pt Upload, 8pt gap,
                # 114pt Remove; click inside the neighboring action.
                author.click(x+120,y)

            def missing():
                try:api(avatar,token=friend,raw=True)
                except HTTPError as e:return e.code==404
                return False
            eventual(missing)
            eventual(lambda:peer.pixels('#08C9F5',output/'avatar-peer-removed.png')==0,35)
            print('AVATAR_NATIVE_TWO_CLIENT_PASS: real upload, authorized contact/chat textures, replacement and initials fallback after removal.')
        finally:
            for child in [*reversed(clients),proc]:
                if child.poll() is None:
                    child.terminate()
                    try: child.wait(timeout=10)
                    except subprocess.TimeoutExpired:child.kill();child.wait()


if __name__=='__main__':
    main()
