#!/usr/bin/env python3
"""Owned X11 desktop registration with a full synthetic invitation link."""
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
    p=argparse.ArgumentParser(description=__doc__)
    for arg in ('desktop','server','output'):p.add_argument('--'+arg,type=Path,required=True)
    args=p.parse_args()
    desktop,server,output=(x.resolve() for x in (args.desktop,args.server,args.output))
    output.mkdir(parents=True,exist_ok=True)
    endpoint='http://127.0.0.1:8080'
    opener=build_opener(ProxyHandler({}))
    def api(path,body=None,token=None):
        data=None if body is None else json.dumps(body).encode()
        headers={'Content-Type':'application/json'}
        if token:headers['Authorization']='Bearer '+token
        with opener.open(Request(endpoint+path,data=data,headers=headers),timeout=3) as r:
            return json.load(r)
    def until(fn,label,timeout=20):
        end=time.monotonic()+timeout
        while time.monotonic()<end:
            try:
                value=fn()
                if value:return value
            except (URLError,subprocess.CalledProcessError):pass
            time.sleep(.35)
        raise RuntimeError('Unobserved native condition: '+label)
    def stop(process):
        if process and process.poll() is None:
            process.terminate()
            try:process.wait(timeout=10)
            except subprocess.TimeoutExpired:process.kill();process.wait()
    with tempfile.TemporaryDirectory(prefix='relayhush-invite-native-') as name:
        root=Path(name)
        env={k:v for k,v in os.environ.items() if not k.startswith('RELAYHUSH_')}
        env.update(RELAYHUSH_BIND='127.0.0.1:8080',RELAYHUSH_DB=str(root/'server.sqlite'),
                   XDG_RUNTIME_DIR=str(root/'runtime'),LIBGL_ALWAYS_SOFTWARE='1',WINIT_X11_SCALE_FACTOR='1')
        (root/'runtime').mkdir(mode=0o700)
        env.pop('WAYLAND_DISPLAY',None)
        server_process=subprocess.Popen([server],cwd=root,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        gui=None
        try:
            until(lambda: api('/health')['status']=='ok','server healthy')
            owner=api('/api/register',{'name':'Fixture Owner'})['token']
            group=api('/api/spaces',{'name':'Moon Crew'},owner)['id']
            base=f'/api/spaces/{group}'
            channel=api(base+'/channels',{'name':'welcome','kind':'text'},owner)['id']
            chat=f'/api/spaces/{channel}/messages'
            api(chat,{'text':'Moonbase arrival briefing.'},owner)
            for lang,person in [('eng','Nora'),('rus','Lena')]:
                invite=endpoint+'/invite#'+api(base+'/invite',{},owner)['code']
                profile=root/person;profile.mkdir()
                gui_env={**env,'XDG_DATA_HOME':str(profile/'data'),'XDG_CONFIG_HOME':str(profile/'config')}
                gui=subprocess.Popen([desktop],cwd=profile,env=gui_env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                def cmd(*parts):
                    return subprocess.check_output(parts,text=True,timeout=15,env=gui_env).strip()
                def find_window():
                    for wid in cmd('xdotool','search','--onlyvisible','--name','^Relayhush$').splitlines():
                        if int(cmd('xdotool','getwindowpid',wid))==gui.pid:return wid
                    return None
                wid=until(find_window,'owned native X11 window')
                def own():
                    assert int(cmd('xdotool','getwindowpid',wid))==gui.pid
                def click(x,y):
                    own();cmd('xdotool','mousemove','--window',wid,str(x),str(y),'click','1');time.sleep(.45)
                def capture(path):
                    own();subprocess.run(['import','-window',wid,str(path)],check=True,timeout=10,env=gui_env)
                def secret_type(value):
                    own()
                    # No token/invitation in test output even when xdotool fails.
                    try:
                        result=subprocess.run(['xdotool','type','--clearmodifiers',value],env=gui_env,timeout=12,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                    except subprocess.TimeoutExpired:
                        raise RuntimeError('Native text insertion timed out') from None
                    if result.returncode:raise RuntimeError('Native text insertion failed')
                def read_words(psm='11',language=None):
                    raw=profile/'ocr.png';large=profile/'large.png';capture(raw)
                    level=float(cmd('convert',str(raw),'-colorspace','gray','-format','%[fx:mean]','info:'))
                    parts=['convert',str(raw),'-resize','200%','-colorspace','gray']
                    if level<.5:parts+=['-negate']
                    cmd(*parts,str(large))
                    data=cmd('tesseract',str(large),'stdout','-l',language or (lang if lang=='eng' else 'rus+eng'),'--psm',psm,'tsv')
                    return list(csv.DictReader(io.StringIO(data),delimiter='\t'))
                def word(label,min_y=0):
                    for psm in ('11','6'):
                        for row in read_words(psm, 'eng' if label.isascii() else None):
                            if (int(row['top'])+int(row['height'])//2)//2>=min_y and row['text'].casefold().strip('#+:,.')==label.casefold():
                                return ((int(row['left'])+int(row['width'])//2)//2,(int(row['top'])+int(row['height'])//2)//2)
                    return None
                def seen(label):return until(lambda:word(label),label)
                def field(label):
                    x,y=seen(label);click(x+50,y+30);return y
                cmd('xdotool','windowsize',wid,'1180','760');cmd('xdotool','windowmove',wid,'0','0');cmd('xdotool','windowfocus',wid);time.sleep(.8)
                # Explicit user language switch. Measured on 1180x760 owned sign-in header.
                click(1137 if lang=='eng' else 1090,27)
                label='INVITATION' if lang=='eng' else 'ПРИГЛАШЕНИЕ'
                invitation_y=field(label);secret_type(invite)
                # Invitation input switches to masked as soon as the fragment is present;
                # only capture/store signed-in synthetic data, never this input or token.
                # egui name field follows the measured invitation label by the same
                # one-line origin + 40pt field rhythm in both languages. OCR may
                # merge DISPLAY NAME, so use the known visible form geometry.
                name=word('DISPLAY' if lang=='eng' else 'ИМЯ')
                name_y=name[1] if name else invitation_y+91
                click(500,name_y+30);secret_type(person)
                # Verify the form now reports invite mode before submitting through its native button.
                join_label='join' if lang=='eng' else 'войти'
                submit=until(lambda:word(join_label,min_y=name_y+35),'invite-mode primary action')
                click(*submit)
                seen(person);seen('Moon');click(*seen('Moon'))
                click(*seen('welcome'));seen('Moonbase')
                # At this point the actual signed-in conversation—not any secret input—is visible.
                capture(output/f'invite-joined-{lang}.png')
                if lang=='eng':
                    cmd('xdotool','windowsize',wid,'760','520');time.sleep(.8)
                    capture(output/'gruvbox-compact-dark.png')
                    cmd('xdotool','windowsize',wid,'1600','900');time.sleep(.8)
                    capture(output/'gruvbox-wide-dark.png')
                    cmd('xdotool','windowsize',wid,'1180','760');time.sleep(.8)
                # Use real composer editor (wide and compact workbench provide visible Write label).
                target=word('Write' if lang=='eng' else 'Напишите')
                if target:click(*target)
                else:click(350,632)
                message=f'Native invitation confirmed by {person}'
                secret_type(message);cmd('xdotool','key','Return')
                until(lambda:any(m['text']==message for m in api(chat,token=owner)), 'owner received new member message')
                print(f'NATIVE_INVITE_{lang.upper()}_PASS: owner invitation consumed, named client entered shared channel, owner sees actual message')
                if lang=='eng':
                    # Settings is the native header control. Save unmodified whole-window evidence
                    # only after the actual palette switch (no private session reveal click).
                    click(*seen('Settings'));seen('Theme')
                    capture(output/'gruvbox-settings-dark.png')
                    click(*seen('Light'));seen('Profile');time.sleep(.6)
                    capture(output/'gruvbox-settings-light.png')
                    luminance=float(cmd('convert',str(output/'gruvbox-settings-light.png'),'-colorspace','gray','-format','%[fx:mean]','info:'))
                    assert luminance>.62,'Actual light palette not observed'
                    cmd('xdotool','key','Escape');time.sleep(.6)
                    # The same chat must remain behind the closed settings window.
                    seen('welcome');cmd('xdotool','windowsize',wid,'1600','900');time.sleep(.8)
                    capture(output/'gruvbox-wide-light.png')
                    cmd('xdotool','windowsize',wid,'760','520');time.sleep(.8)
                    capture(output/'gruvbox-compact-light.png')
                    print('NATIVE_GRUVBOX_PASS: true dark/light workbench at 1600 and 760 logical pixels, after real invitation and message delivery')
                stop(gui);gui=None
        finally:
            stop(gui);stop(server_process)


if __name__=='__main__':main()
