#!/usr/bin/env python3
"""Real native Gruvbox workbench, both themes and desktop widths."""
from pathlib import Path
import argparse
import csv
import io
import json
import os
import subprocess
import tempfile
import time
from urllib.request import build_opener, ProxyHandler, Request
from urllib.error import URLError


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

    def api(path,body=None,token=None):
        data=None if body is None else json.dumps(body).encode()
        headers={'Content-Type':'application/json'}
        if token:headers['Authorization']='Bearer '+token
        with opener.open(Request('http://127.0.0.1:8080'+path,data=data,headers=headers),timeout=3) as r:
            return json.load(r)

    def eventually(fn,timeout=18):
        end=time.monotonic()+timeout
        while time.monotonic()<end:
            try:
                value=fn()
                if value:return value
            except (URLError,subprocess.CalledProcessError):pass
            time.sleep(.35)
        raise RuntimeError('Expected native workbench state not observed')

    with tempfile.TemporaryDirectory(prefix='relayhush-gruvbox-') as name:
        root=Path(name)
        env={k:v for k,v in os.environ.items() if not k.startswith('RELAYHUSH_')}
        env.update(RELAYHUSH_BIND='127.0.0.1:8080',RELAYHUSH_DB=str(root/'server.sqlite'),
                   XDG_DATA_HOME=str(root/'data'),XDG_CONFIG_HOME=str(root/'config'),
                   XDG_RUNTIME_DIR=str(root/'runtime'),LIBGL_ALWAYS_SOFTWARE='1',WINIT_X11_SCALE_FACTOR='1')
        (root/'runtime').mkdir(mode=0o700)
        env.pop('WAYLAND_DISPLAY',None)
        proc=subprocess.Popen([server],cwd=root,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        gui=None
        try:
            eventually(lambda:api('/health')['status']=='ok')
            morgan,jules,riley=[api('/api/register',{'name':n}) for n in ('Morgan','Jules','Riley')]
            token=morgan['token']; group=api('/api/spaces',{'name':'Night Crew'},token)['id']
            base=f'/api/spaces/{group}'
            for person in (jules,riley):
                invite=api(base+'/invite',{},token)['code']
                api('/api/join',{'code':invite},person['token'])
                api('/api/friends/request',{'user_id':person['user_id']},token)
                api('/api/friends/respond',{'user_id':morgan['user_id'],'accept':True},person['token'])
                api('/api/dms/'+str(person['user_id']),{},token)
            channels={}
            for n,k in [('general','text'),('game-plan','text'),('voice lobby','voice'),('raid night','voice')]:
                channels[n]=api(base+'/channels',{'name':n,'kind':k},token)['id']
            chat=f'/api/spaces/{channels["general"]}/messages'
            for person,text in [(morgan,'Welcome to Night Crew! Let’s play co-op tonight.'),
                (jules,'Sounds good. I have the map ready.'),
                (riley,'I’ll join the voice lobby at 20:30.'),
                (morgan,'Use game-plan for loadouts and notes; keep this channel for short check-ins and anything the group needs during the match.')]:
                api(chat,{'text':text},person['token'])

            def cmd(*parts):
                return subprocess.check_output(parts,text=True,timeout=15,env=env).strip()
            gui=subprocess.Popen([desktop],cwd=root,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            def window():
                for wid in cmd('xdotool','search','--onlyvisible','--name','^Relayhush$').splitlines():
                    if int(cmd('xdotool','getwindowpid',wid))==gui.pid:return wid
                return None
            wid=eventually(window)
            def own():
                assert int(cmd('xdotool','getwindowpid',wid))==gui.pid
            def size(w,h):
                own()
                cmd('xdotool','windowsize',wid,str(w),str(h))
                cmd('xdotool','windowmove',wid,'0','0')
                cmd('xdotool','windowfocus',wid)
                time.sleep(.7)
            def click(x,y):
                own()
                cmd('xdotool','mousemove','--window',wid,str(x),str(y),'click','1')
                time.sleep(.45)
            def capture(path):
                own()
                subprocess.run(['import','-window',wid,str(path)],check=True,timeout=10,env=env)
            scratch=root/'ocr.png';large=root/'ocr-large.png'
            lang='rus+eng'
            def words():
                capture(scratch)
                level=float(cmd('convert',str(scratch),'-colorspace','gray','-format','%[fx:mean]','info:'))
                parts=['convert',str(scratch),'-resize','200%','-colorspace','gray']
                if level<.5:parts+=['-negate']
                cmd(*parts,str(large))
                data=cmd('tesseract',str(large),'stdout','-l',lang,'--psm','11','tsv')
                return list(csv.DictReader(io.StringIO(data),delimiter='\t'))
            def find(word):
                for row in words():
                    if row['text'].casefold().strip('#+:,.')==word.casefold():
                        return ((int(row['left'])+int(row['width'])//2)//2,(int(row['top'])+int(row['height'])//2)//2)
                return None
            def wait_word(word):
                try:return eventually(lambda:find(word),15)
                except RuntimeError as err:
                    capture(output/'gruvbox-diagnostic.png')
                    raise RuntimeError('Missing native label '+word) from err
            def click_word(word):click(*wait_word(word))
            def mean(path,light):
                capture(path)
                level=float(cmd('convert',str(path),'-colorspace','gray','-format','%[fx:mean]','info:'))
                assert level>.62 if light else level<.40, 'Unexpected actual theme luminance '+path.name
            size(1180,760)
            mean(output/'gruvbox-login-dark.png',False)
            # Actual pass-one login at 1180x760 has the language switch at (1137,27).
            click(1137,27);lang='eng'
            wait_word('Updates')
            click_word('Sign')
            x,y=wait_word('SESSION')
            click(x+65,y+30)
            cmd('xdotool','type','--clearmodifiers',token)
            cmd('xdotool','key','Return')
            # The exact button geometry is checked if Return did not complete.
            time.sleep(1)
            if not find('Morgan'):
                button=find('Connect')
                if button:click(*button)
                else:click(590,y+82)
            wait_word('Morgan')
            mean(output/'gruvbox-home-dark.png',False)
            click_word('Night')
            click_word('general')
            wait_word('Welcome')
            mean(output/'gruvbox-chat-dark.png',False)
            editor=find('Write')
            if editor:click(*editor)
            else:click(350,632)
            cmd('xdotool','type','--clearmodifiers','Native Gruvbox composer smoke')
            cmd('xdotool','key','Return')
            try:
                eventually(lambda:any(m['text']=='Native Gruvbox composer smoke' for m in api(chat,token=token)),12)
            except RuntimeError:
                capture(output/'gruvbox-diagnostic.png')
                raise
            size(760,520)
            mean(output/'gruvbox-compact-dark.png',False)
            # Collapse explicitly; top-left native menu button remains stable.
            click(58,22)
            wait_word('Show')
            mean(output/'gruvbox-collapsed-dark.png',False)
            click(58,22)
            size(1600,900)
            mean(output/'gruvbox-wide-dark.png',False)
            click_word('Settings')
            wait_word('Theme')
            mean(output/'gruvbox-settings-dark.png',False)
            click_word('Light')
            wait_word('Profile')
            mean(output/'gruvbox-settings-light.png',True)
            cmd('xdotool','key','Escape')
            wait_word('general')
            mean(output/'gruvbox-wide-light.png',True)
            size(760,520)
            mean(output/'gruvbox-compact-light.png',True)
            click(58,22);wait_word('Show')
            mean(output/'gruvbox-collapsed-light.png',True)
            print('NATIVE_GRUVBOX_PASS: true native dark/light, 1600/1180/760 widths, actual composer server round trip, menu collapse and theme switch.')
        finally:
            for child in (gui,proc):
                if child and child.poll() is None:
                    child.terminate()
                    try:child.wait(timeout=10)
                    except subprocess.TimeoutExpired:child.kill();child.wait()


if __name__=='__main__':main()
