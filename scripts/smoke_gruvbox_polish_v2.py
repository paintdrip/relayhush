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
    parser.add_argument('--scale', type=float, choices=[1.0,1.25], default=1.0)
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
                   XDG_RUNTIME_DIR=str(root/'runtime'),LIBGL_ALWAYS_SOFTWARE='1',WINIT_X11_SCALE_FACTOR=str(args.scale))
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
                cmd('xdotool','windowsize',wid,str(round(w*args.scale)),str(round(h*args.scale)))
                cmd('xdotool','windowmove',wid,'0','0')
                cmd('xdotool','windowfocus',wid)
                time.sleep(.7)
                geometry=cmd('xdotool','getwindowgeometry','--shell',wid)
                fields=dict(line.split('=',1) for line in geometry.splitlines() if '=' in line)
                assert int(fields['WIDTH'])==round(w*args.scale) and int(fields['HEIGHT'])==round(h*args.scale), 'Actual native window size mismatch'
            def click(x,y):
                own()
                cmd('xdotool','mousemove','--window',wid,str(x),str(y),'click','1')
                time.sleep(.45)
            def capture(path):
                own()
                subprocess.run(['import','-window',wid,str(path)],check=True,timeout=10,env=env)
            scratch=root/'ocr.png';large=root/'ocr-large.png'
            lang='rus+eng'
            def words(psm='11'):
                capture(scratch)
                level=float(cmd('convert',str(scratch),'-colorspace','gray','-format','%[fx:mean]','info:'))
                parts=['convert',str(scratch),'-resize','200%','-colorspace','gray']
                if level<.5:parts+=['-negate']
                cmd(*parts,str(large))
                data=cmd('tesseract',str(large),'stdout','-l',lang,'--psm',psm,'tsv')
                return list(csv.DictReader(io.StringIO(data),delimiter='\t'))
            def find(word):
                for psm in ['11','6']:
                    for row in words(psm):
                        if row['text'].casefold().strip('#+:,.')==word.casefold() or (word.casefold() in {'sign','session','write'} and row['text'].casefold().startswith(word.casefold())):
                            return ((int(row['left'])+int(row['width'])//2)//2,(int(row['top'])+int(row['height'])//2)//2)
                return None
            def wait_word(word):
                try:return eventually(lambda:find(word),15)
                except RuntimeError as err:
                    raise RuntimeError('Missing native label '+word) from err
            def click_word(word):click(*wait_word(word))
            def mean(path,light):
                capture(path)
                level=float(cmd('convert',str(path),'-colorspace','gray','-format','%[fx:mean]','info:'))
                assert level>.62 if light else level<.40, 'Unexpected actual theme luminance '+path.name
            size(1180,760)
            mean(output/'polish-entry-ru.png',False)
            # Actual language button in right-hand header.
            click(round(1137*args.scale),round(25*args.scale));lang='eng'
            wait_word('Updates')
            mean(output/'polish-entry-en.png',False)
            click(round(550*args.scale),round(255*args.scale))
            x,y=wait_word('SESSION')
            click(x+round(65*args.scale),y+round(30*args.scale))
            own()
            result=subprocess.run(['xdotool','type','--clearmodifiers','--file','-'],input=token,text=True,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=12)
            assert result.returncode==0,'Native input failed'
            cmd('xdotool','key','Return')
            eventually(lambda:find('Morgan'),20)
            click_word('Night')
            click_word('general')
            wait_word('Welcome')
            click_word('Write')
            cmd('xdotool','type','--clearmodifiers','Native Gruvbox composer smoke')
            cmd('xdotool','key','Return')
            eventually(lambda:any(m['text']=='Native Gruvbox composer smoke' for m in api(chat,token=token)),12)
            sizes=[(1600,900),(1000,700),(760,520)] if args.scale==1.0 else [(760,520)]
            for w,h in sizes:
                size(w,h);wait_word('general')
                mean(output/f'polish-chat-dark-{w}.png',False)
            for w,h in sizes:
                size(w,h);click(round((w-64)*args.scale),round(22*args.scale))
                capture(output/f'polish-settings-dark-{w}.png')
                wait_word('Theme')
                mean(output/f'polish-settings-dark-{w}.png',False)
                cmd('xdotool','key','Escape');time.sleep(.4)
            size(1000,700)
            click(round((1000-64)*args.scale),round(22*args.scale));wait_word('Theme');click_word('Light')
            mean(output/'polish-theme-switch.png',True)
            cmd('xdotool','key','Escape');time.sleep(.4)
            for w,h in sizes:
                size(w,h);wait_word('general')
                mean(output/f'polish-chat-light-{w}.png',True)
            for w,h in sizes:
                size(w,h);click(round((w-64)*args.scale),round(22*args.scale))
                capture(output/f'polish-settings-light-{w}.png')
                wait_word('Theme')
                mean(output/f'polish-settings-light-{w}.png',True)
                cmd('xdotool','key','Escape');time.sleep(.4)
            size(1400,900) if args.scale==1.0 else size(1000,700)
            w=1400 if args.scale==1.0 else 1000
            click(round((w-64)*args.scale),round(22*args.scale));wait_word('Theme')
            # Modal left column is the only settings navigation; avoid chat Voice label.
            def nav(label):
                for ps in ('11','6'):
                    for row in words(ps):
                        x=(int(row['left'])+int(row['width'])//2)//2
                        y=(int(row['top'])+int(row['height'])//2)//2
                        left=(w-min(w-48,920))/2*args.scale
                        if left<x<left+210*args.scale and row['text'].casefold().strip('#+:,.')==label.casefold():
                            return (x,y)
                return None
            click(*eventually(lambda:nav('Voice'),15))
            wait_word('devices')
            capture(output/'polish-voice-settings.png')
            click(*eventually(lambda:nav('Account'),15));wait_word('Theme')
            lang='rus+eng';click_word('Русский');wait_word('Оформление')
            capture(output/'polish-settings-light-ru.png')
            cmd('xdotool','key','Escape');time.sleep(.4)
            wait_word('Отправить')
            capture(output/'polish-chat-light-ru.png')
            print('NATIVE_GRUVBOX_POLISH_PASS: owned window, actual composer delivery, visible theme switch, logical sizes and scale', args.scale)
        finally:
            for child in (gui,proc):
                if child and child.poll() is None:
                    child.terminate()
                    try:child.wait(timeout=10)
                    except subprocess.TimeoutExpired:child.kill();child.wait()


if __name__=='__main__':main()
