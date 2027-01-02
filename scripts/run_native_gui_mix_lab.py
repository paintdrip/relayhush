#!/usr/bin/env python3
"""Two real native GUI receiver clients plus one independent synthetic publisher/receiver, private X11/Pulse/TEST-NET only."""
from __future__ import annotations

import argparse
import array
import math
import csv
import hashlib
import http.client
import io
import json
import os
import re
import secrets
import signal
import subprocess
import tempfile
import threading
import time
import traceback
from pathlib import Path

from run_native_gui_voice_lab import choose_owned_fixture_defaults
import gui_lab_footprint as footprint
import run_sfu_loopback_lab as sfu
import run_two_peer_media_lab as lab
from run_sfu_loopback_lab import LabError
from gui_owned_window import configure_owned_window


def exact_binary(path, name):
    matches = set()
    for line in path.read_text().splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        target = row.get('target', {})
        package = row.get('package_id', '')
        if (row.get('reason') == 'compiler-artifact' and target.get('name') == name
                and 'bin' in target.get('kind', []) and not row.get('profile', {}).get('test')
                and (name + '@' in package or '/crates/' + name.split('-')[-1] + '#' in package)
                and row.get('executable')):
            matches.add(Path(row['executable']).resolve())
    if len(matches) != 1:
        raise LabError('FAIL_GUI_EXACT_BINARY')
    result = matches.pop()
    if not result.is_file() or not os.access(result, os.X_OK):
        raise LabError('FAIL_GUI_EXACT_BINARY')
    return result


def api(method, path, body=None, token=None, expected=200):
    con = http.client.HTTPConnection('127.0.0.1', 8080, timeout=3.0)
    headers = {'Content-Type': 'application/json'}
    if token is not None:
        headers['Authorization'] = 'Bearer ' + token
    try:
        con.request(method, path, json.dumps(body) if body is not None else None, headers)
        res = con.getresponse()
        if res.status != expected:
            raise LabError('FAIL_GUI_CONTROL_HTTP_' + str(res.status) + '_EXPECTED_' + str(expected))
        data = res.read(65537)
        if len(data) > 65536:
            raise LabError('FAIL_GUI_CONTROL_RESPONSE_LIMIT')
        return json.loads(data)
    except (OSError, ValueError, http.client.HTTPException):
        raise LabError('FAIL_GUI_CONTROL_TRANSPORT') from None
    finally:
        con.close()


def setup_members():
    a = api('POST', '/api/register', {'name': 'Morgan'})
    b = api('POST', '/api/register', {'name': 'Jules'})
    if a['user_id'] == b['user_id'] or a['token'] == b['token']:
        raise LabError('FAIL_GUI_DISTINCT_FIXTURES')
    group = api('POST', '/api/spaces', {'name': 'NightCrew'}, a['token'])['id']
    base = f'/api/spaces/{group}'
    code = api('POST', base + '/invite', {}, a['token'])['code']
    if api('POST', '/api/join', {'code': code}, b['token'])['id'] != group:
        raise LabError('FAIL_GUI_FIXTURE_INVITE')
    voice = api('POST', base + '/channels', {'name': 'Lobby', 'kind': 'voice'}, a['token'])
    if voice['kind'] != 'voice':
        raise LabError('FAIL_GUI_FIXTURE_VOICE_CHANNEL')
    c=api('POST','/api/register',{'name':'Casey'})
    code=api('POST',base+'/invite',{},a['token'])['code']
    if api('POST','/api/join',{'code':code},c['token'])['id']!=group:
        raise LabError('FAIL_GUI_SOURCE_MEMBER')
    for member in (a,b):
        api('POST','/api/friends/request',{'user_id':c['user_id']},member['token'])
        api('POST','/api/friends/respond',{'user_id':member['user_id'],'accept':True},c['token'])
    # Deliberately no call lease/token before actual GUI members join.
    return {'a':a,'b':b},f"/api/spaces/{voice['id']}/call",c


def norm(value):
    return re.sub(r'[^a-z0-9]', '', value.casefold())


def label_boxes(rows, target, min_y=0, max_y=10000):
    """Match only exact normalized words/phrases in the same OCR line."""
    target = norm(target)
    result = []
    lines = {}
    for row in rows:
        try:
            if not isinstance(row.get('text'),str):
                continue  # tesseract TSV may end with a coordinate-only row
            word = norm(row['text'])
            if not word:
                continue
            key = tuple(row[k] for k in ('block_num', 'par_num', 'line_num'))
            box = tuple(int(row[k]) for k in ('left','top','width','height'))
            lines.setdefault(key, []).append((word, box))
        except (KeyError, ValueError, TypeError):
            continue
    for line in lines.values():
        line.sort(key=lambda word: word[1][0])
        for start in range(len(line)):
            assembled = ''
            boxes = []
            for word, box in line[start:]:
                assembled += word
                boxes.append(box)
                if assembled == target:
                    x = (boxes[0][0] + boxes[-1][0] + boxes[-1][2]) // 4
                    top = min(b[1] for b in boxes)
                    bottom = max(b[1]+b[3] for b in boxes)
                    y = (top+bottom)//4
                    if min_y <= y <= max_y:
                        result.append((x,y))
                    break
                if not target.startswith(assembled):
                    break
    # Sparse OCR may place neighboring words of one button in separate blocks.
    # Join only horizontally close, vertically aligned words and require an
    # exact complete normalized phrase. Never use substring or guessed input.
    words = [entry for line in lines.values() for entry in line]
    words.sort(key=lambda word: word[1][0])
    for start, (word, first) in enumerate(words):
        if not target.startswith(word):
            continue
        def walk(assembled, boxes, last_index):
            if assembled == target:
                top = min(b[1] for b in boxes)
                bottom = max(b[1]+b[3] for b in boxes)
                x = (boxes[0][0]+boxes[-1][0]+boxes[-1][2])//4
                y = (top+bottom)//4
                if min_y <= y <= max_y and not any(abs(x-u)<=3 and abs(y-v)<=3 for u,v in result):
                    result.append((x,y))
                return
            last = boxes[-1]
            for i in range(last_index+1,len(words)):
                next_word,b = words[i]
                gap=b[0]-last[0]-last[2]
                if gap>90:
                    break
                if gap < -3:
                    continue
                if abs((b[1]+b[3]/2)-(first[1]+first[3]/2))>max(first[3],b[3])*0.55:
                    continue
                if target.startswith(assembled+next_word):
                    walk(assembled+next_word,boxes+[b],i)
        walk(word,[first],start)
    return list(dict.fromkeys(result))


def verify_gui_endpoint_names(env):
    # start_pulse already proves that the only devices are our private fixtures.
    for plural,name,want in [('sources','mic','Juniper'),('sinks','out','Cobalt')]:
        reply=subprocess.run(['/usr/bin/pactl','-f','json','list',plural],env=env,
                             check=True,capture_output=True,timeout=3)
        rows=[r for r in json.loads(reply.stdout) if r.get('name')==name]
        if len(rows)!=1 or rows[0].get('description')!=want:
            raise LabError('FAIL_GUI_PRIVATE_NAMED_ENDPOINT')
    print('GUI_PRIVATE_FIXTURE_DISPLAY_NAMES_CONFIRMED',flush=True)


def startup_category(data):
    lower = bytes(data).lower()
    for hints,label in (
        ((b'libxkbcommon-x11',b'xkbcommon-x11',b'xkbcommon_x11'), 'XKB_X11_RUNTIME'),
        ((b'glx',b'fbconfig'), 'GLX_CONTEXT'),
        ((b'egl',b'egl_bad'), 'EGL_CONTEXT'),
        ((b'no display',b'failed to open display',b'cannot open display',b'failed to connect to x server'), 'X11_DISPLAY'),
        ((b'libgl error',b'loader:',b'swrast',b'mesa'), 'MESA_RUNTIME'),
        ((b'failed to load',b'error while loading shared libraries'), 'SHARED_LIBRARY'),
        ((b'permission denied',b'permissiondenied'), 'PERMISSION'),
        ((b'panicked at',b'thread',b'fatal runtime error'), 'NATIVE_PANIC'),
    ):
        if any(hint in lower for hint in hints):
            return label
    return 'UNCLASSIFIED'


def wait_private_x11(xvfb, env, root, probe=subprocess.run, clock=time.monotonic, sleep=time.sleep):
    """The first Xlib handshake can time out while Mesa initializes the private display."""
    deadline=clock()+30
    while clock()<deadline:
        if xvfb.poll() is not None:
            raise LabError('FAIL_GUI_XVFB_STARTUP')
        try:
            result=probe(['xdpyinfo'],env=env,cwd=root,stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL,timeout=3)
            if result.returncode==0:
                return
        except subprocess.TimeoutExpired:
            pass
        sleep(.25)
    raise LabError('FAIL_GUI_XVFB_READY')


class Gui:
    def __init__(self, role, desktop, root, env, processes):
        self.role = role
        self.root = root / role
        self.env = env.copy()
        self.processes = processes
        self.window = None
        self.dock_y = None
        self.proc = None
        num = 91 if role == 'a' else 92
        display = f':{num}'
        if Path(f'/tmp/.X11-unix/X{num}').exists() or Path(f'/tmp/.X{num}-lock').exists():
            raise LabError('FAIL_GUI_X_DISPLAY_NOT_PRIVATE')
        # Separate authenticated X servers, TCP disabled, no host GUI access.
        authority = self.root / 'Xauthority'
        authority.touch(mode=0o600)
        print('GUI_'+role.upper()+'_PRIVATE_X_AUTH_START',flush=True)
        subprocess.run(['xauth', '-f', str(authority), 'add', display, '.', secrets.token_hex(16)],
                       env=self.env, cwd=self.root, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL, check=True, timeout=5)
        self.env.update(DISPLAY=display, XAUTHORITY=str(authority),
                        XDG_DATA_HOME=str(self.root/'data'), XDG_CONFIG_HOME=str(self.root/'config'),
                        WINIT_X11_SCALE_FACTOR='1', LIBGL_ALWAYS_SOFTWARE='1')
        self.xvfb = lab.spawn(processes, ['Xvfb', display, '-screen', '0', '1600x1000x24',
                                         '-dpi','96','-nolisten','tcp','+extension','GLX','+render','-auth',str(authority),'-noreset'],
                              self.env, self.root)
        wait_private_x11(self.xvfb,self.env,self.root)
        glx = subprocess.run(['glxinfo','-B'],env=self.env,cwd=self.root,
                             stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=10)
        glx_text = glx.stdout.lower()
        if glx.returncode != 0:
            print('GUI_' + role.upper() + '_GLX_PROBE_FAILED_' +
                  startup_category(glx.stderr) + '_EXIT_' + str(glx.returncode),flush=True)
            raise LabError('FAIL_GUI_PRIVATE_GLX')
        if not any(marker in glx_text for marker in (b'llvmpipe',b'softpipe',b'swrast',b'accelerated: no')):
            raise LabError('FAIL_GUI_GLX_SOFTWARE_RENDERER_NOT_CONFIRMED')
        print('GUI_' + role.upper() + '_PRIVATE_SOFTWARE_GLX_READY',flush=True)
        self.proc = lab.spawn(processes,[str(desktop)],self.env,self.root,stderr=subprocess.PIPE)
        startup = bytearray()
        retaining = threading.Event()
        retaining.set()
        def drain():
            # No disk log; store at most 64 KiB before the first window only.
            # Continue draining/discarding after login, so no later data retained.
            try:
                while True:
                    data = os.read(self.proc.stderr.fileno(),4096)
                    if not data:
                        return
                    if retaining.is_set() and len(startup)<65536:
                        startup.extend(data[:65536-len(startup)])
            except OSError:
                return
        drainer = threading.Thread(target=drain,daemon=True)
        drainer.start()
        for _ in range(60):
            found = self.command('xdotool', 'search', '--onlyvisible', '--name', '^Relayhush$',
                                 allow_empty=True).splitlines()
            if len(found) == 1:
                self.window = found[0]
                break
            if len(found) > 1:
                raise LabError('FAIL_GUI_AMBIGUOUS_WINDOW')
            if self.proc.poll() is not None:
                drainer.join(timeout=1)
                print('GUI_' + role.upper() + '_PRELOGIN_STARTUP_' + startup_category(startup)
                      + '_EXIT_' + str(self.proc.returncode),flush=True)
                retaining.clear()
                startup.clear()
                raise LabError('FAIL_GUI_NATIVE_EXIT_BEFORE_WINDOW_' + role.upper())
            time.sleep(.25)
        else:
            raise LabError('FAIL_GUI_WINDOW_TIMEOUT_' + role.upper())
        retaining.clear()
        startup.clear()
        configure_owned_window(self.command,self.window,self.proc.pid,LabError)
        print('GUI_' + role.upper() + '_OWN_NATIVE_WINDOW_VISIBLE',flush=True)

    def command(self, *args, allow_empty=False, text_input=None):
        proc = subprocess.run(args, input=text_input, cwd=self.root, env=self.env,
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                              text=True, timeout=15)
        if proc.returncode != 0:
            if allow_empty:
                return ''
            raise LabError('FAIL_GUI_AUTOMATION_COMMAND_' + self.role.upper())
        return proc.stdout.strip()

    def click_xy(self, x, y):
        if self.proc.poll() is not None:
            raise LabError('FAIL_GUI_NATIVE_EXIT_' + self.role.upper())
        self.command('xdotool','mousemove','--window',self.window,str(x),str(y),'click','1')
        time.sleep(.65)

    def words(self, invert=True):
        if self.proc.poll() is not None:
            raise LabError('FAIL_GUI_NATIVE_EXIT_' + self.role.upper())
        scratch = self.root / 'private-ocr.png'
        enlarged = self.root / 'private-ocr-large.png'
        try:
            self.command('import','-window',self.window,str(scratch))
            raw=self.command('identify','-format','%wx%h',str(scratch))
            args=['convert',str(scratch),'-resize','200%','-colorspace','gray']
            if invert:
                args.append('-negate')
            self.command(*args,str(enlarged))
            scaled=self.command('identify','-format','%wx%h',str(enlarged))
            width,height=map(int,raw.split('x'))
            if scaled != f'{width*2}x{height*2}':
                raise LabError('FAIL_GUI_OCR_SCALE_GEOMETRY')
            self.ocr_size=(width,height)
            result = self.command('tesseract',str(enlarged),'stdout','--psm','11','tsv')
            return list(csv.DictReader(io.StringIO(result),delimiter='\t'))
        finally:
            scratch.unlink(missing_ok=True)
            enlarged.unlink(missing_ok=True)

    def dimensions(self):
        output=self.command('xdotool','getwindowgeometry','--shell',self.window)
        size={k:int(v) for k,v in (line.split('=',1) for line in output.splitlines() if '=' in line) if k in ('WIDTH','HEIGHT')}
        if not (760 <= size.get('WIDTH',0) <= 1600 and 520 <= size.get('HEIGHT',0) <= 1000):
            raise LabError('FAIL_GUI_WINDOW_GEOMETRY')
        return size['WIDTH'],size['HEIGHT']

    def bottom(self):
        if self.dock_y is not None:
            return max(0,self.dock_y-100)
        return max(0,self.dimensions()[1]-260)

    def crop_read(self, rect, text, mode=False, psm=6):
        scratch=self.root/'private-ui-region.png'
        enlarged=self.root/'private-ui-region-large.png'
        try:
            self.command('import','-window',self.window,str(scratch))
            width,height=map(int,self.command('identify','-format','%wx%h',str(scratch)).split('x'))
            x,y,w,h=rect
            x=max(0,min(x,width-1));y=max(0,min(y,height-1))
            w=max(1,min(w,width-x));h=max(1,min(h,height-y))
            self.command('convert',str(scratch),'-crop',f'{w}x{h}+{x}+{y}','+repage','-resize','400%',
                         '-colorspace','gray',*(['-negate'] if mode else []),str(enlarged))
            result=self.command('tesseract',str(enlarged),'stdout','--psm',str(psm),'tsv')
            rows=list(csv.DictReader(io.StringIO(result),delimiter='\t'))
            # Existing matcher consumes 2x whole-window coordinates.
            for row in rows:
                try:
                    row['left']=str(int(row['left'])//2+2*x)
                    row['top']=str(int(row['top'])//2+2*y)
                    row['width']=str(int(row['width'])//2)
                    row['height']=str(int(row['height'])//2)
                except (KeyError,ValueError,TypeError):
                    pass
            return label_boxes(rows,text)
        finally:
            scratch.unlink(missing_ok=True)
            enlarged.unlink(missing_ok=True)

    def locate(self, text, stage, min_y=0, max_y=10000, retries=8, topmost=False):
        last=[]
        for i in range(retries):
            last=self.words(invert=i%2==0)
            boxes = label_boxes(last,text,min_y,max_y)
            if len(boxes) == 1:
                return boxes[0]
            if topmost and boxes:
                return min(boxes,key=lambda box: box[1])
            time.sleep(.25)
        # Focused private crop of the actual call bar for small native labels.
        if text in ('SFU voice','Unmute','Mute','Leave call'):
            width,height=self.dimensions()
            for i in range(6):
                boxes=self.crop_read((0,height-260,width,260),text,i%2==1,6 if i<2 else 11)
                if len(boxes)==1:
                    print('GUI_'+self.role.upper()+'_DOCK_EXACT_LABEL_CROP_'+norm(text).upper(),flush=True)
                    return boxes[0]
                time.sleep(.25)
        # Exact stage plus fixed known-label presence only, never raw OCR.
        width,height=self.dimensions()
        labels={'join_group_call':'Join group call','join':'Join','group':'group','call':'call',
                'voice_room':'Voice room','lobby':'Lobby','private_call':'Private call',
                'sfu_voice':'SFU voice','unmute':'Unmute','devices':'Voice & devices',
                'mic':'Juniper','output':'Cobalt','input_section':'Input device','output_section':'Output device','settings':'Settings'}
        known=','.join(key for key,label in labels.items() if label_boxes(last,label)) or 'none'
        bottom=','.join(key for key,label in labels.items() if label_boxes(last,label,height-140)) or 'none'
        coords=';'.join(key+':'+str(label_boxes(last,word)) for key,word in labels.items() if label_boxes(last,word))
        print(f'GUI_{self.role.upper()}_OCR_SAFE_DIAG stage={stage} width={width} height={height} image={self.ocr_size} known={known} bottom={bottom} coords={coords}',flush=True)
        raise LabError('FAIL_GUI_' + self.role.upper() + '_' + stage)

    def click_label(self, text, stage, **kwargs):
        self.click_xy(*self.locate(text,stage,**kwargs))

    def login(self, account):
        # Fresh alpha.3 profiles default to RU; fixture account/channel names
        # are not language evidence. Use the actual top language control.
        if self.command('xdotool','getwindowpid',self.window)!=str(self.proc.pid) or self.dimensions()!=(1180,760):
            raise LabError('FAIL_GUI_LOGIN_NOT_OWN_CALIBRATED_WINDOW')
        self.click_xy(1137,27)
        self.locate('Updates','EN_UPDATES_SYSTEM_LABEL_NOT_VISIBLE')
        print('GUI_'+self.role.upper()+'_EXPLICIT_EN_AND_ENGLISH_UPDATES_VISIBLE',flush=True)
        # Follow the actual visible native controls. Do not send a bearer
        # unless both the login-mode label and masked token field exist inside
        # the owned window. No fixture cookie, data file or direct API login.
        if self.command('xdotool','getwindowpid',self.window) != str(self.proc.pid):
            raise LabError('FAIL_GUI_LOGIN_NOT_OWN_WINDOW')
        if self.dimensions() != (1180,760):
            raise LabError('FAIL_GUI_LOGIN_CALIBRATED_GEOMETRY')
        # Exact owned sign-in tab in current individually verified desktop
        # UX run 52275069962, including alternate locale subtitle wrapping.
        self.click_xy(548,267)
        form_token = None
        cta = None
        for invert, psm in [(True,11),(False,11),(True,6),(False,6),(False,7)]:
            if form_token is None:
                for word in ('Session token','Session','Token'):
                    hits=self.crop_read((376,345,422,100),word,invert,psm)
                    if len(hits)==1:
                        form_token=hits[0];break
            if cta is None:
                for word in ('Connect securely','Connect','securely'):
                    hits=self.crop_read((385,430,409,78),word,invert,psm)
                    if len(hits)==1:
                        cta=hits[0];break
            if form_token is not None or cta is not None:break
        if form_token is None and cta is None:
            raise LabError('FAIL_GUI_LOGIN_NO_PRIVATE_MODE_EVIDENCE')
        # The calibrated field center is independently verified in the other
        # normal GUI lab. It is not in the server or display-name field; a
        # password-specific caption or "Connect" CTA must have been observed.
        self.click_xy(500,415)
        self.command('xdotool','type','--clearmodifiers','--file','-',text_input=account['token'])
        self.command('xdotool','key','Return')
        time.sleep(.8)
        if not label_boxes(self.words(),account['name']):
            # Never click after a confirmed login; the fallback is allowed only
            # while the user-facing connect button is still on this exact form.
            for word in ('Connect securely','Connect','securely'):
                hits=self.crop_read((385,430,409,78),word,False,11)
                if len(hits)==1:
                    self.click_xy(*hits[0]);break
        self.locate(account['name'],'LOGIN_IDENTITY_NOT_VISIBLE',retries=12)
        self.locate('Settings','EN_SETTINGS_SYSTEM_LABEL_NOT_VISIBLE',max_y=80)
        print('GUI_' + self.role.upper() + '_AUTHENTICATED_ACCOUNT_VISIBLE',flush=True)
        self.command('xdotool','windowsize',self.window,'1400','900')
        time.sleep(.6)
        width,height=self.dimensions()
        print(f'GUI_{self.role.upper()}_OWN_WINDOW_GEOMETRY width={width} height={height}',flush=True)

    def confirm_channel_header(self):
        # The sidebar's exact visible room text was just clicked. An icon can
        # join the *selected sidebar word* in OCR; do not require a second
        # reading of that same sidebar after selection. Prove central content.
        width,_=self.dimensions()
        rect=(280,48,width-280,172)
        for i in range(3):
            lobby=label_boxes(self.words(invert=i%2==0),'Lobby')
            if any(x>=280 and y<=200 for x,y in lobby):
                print('GUI_'+self.role.upper()+'_EXACT_SELECTED_LOBBY_CENTRAL_HEADER',flush=True)
                return
            if len(self.crop_read(rect,'Lobby',mode=i%2==0,psm=6 if i==0 else 11))==1:
                print('GUI_'+self.role.upper()+'_EXACT_SELECTED_LOBBY_CENTRAL_HEADER_CROP',flush=True)
                return
        # On this fixture exactly one voice channel exists. If its title was
        # unreadable, use the exact central user-facing call action as a second
        # independent visual way to prove a voice view. Its label/position are
        # strictly verified, followed by 403 -> real signed lease on *that* ID.
        self.central_join_point=self.locate_join_group()
        print('GUI_'+self.role.upper()+'_OWN_VOICE_ROOM_CENTRAL_NAMED_ACTION_CONFIRMED',flush=True)

    def central_primary_boxes(self,rect):
        scratch=self.root/'private-central-geometry.png'
        try:
            self.command('import','-window',self.window,str(scratch))
            x0,y0,width,height=rect
            raw=subprocess.run(['convert',str(scratch),'-crop',f'{width}x{height}+{x0}+{y0}',
                                '+repage','-depth','8','rgb:-'],cwd=self.root,env=self.env,
                               stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=10,check=True).stdout
            if len(raw)!=width*height*3:
                raise LabError('FAIL_GUI_CENTRAL_RGB_GEOMETRY')
            colors=((215,153,33),)  # same Gruvbox primary_fill in both themes
            points=set()
            for i in range(width*height):
                r,g,b=raw[3*i:3*i+3]
                if any(abs(r-u)<=8 and abs(g-v)<=8 and abs(b-w)<=8 for u,v,w in colors):
                    points.add(i)
            boxes=[]
            while points:
                start=points.pop(); todo=[start]; count=0
                x1=x2=start%width; y1=y2=start//width
                while todo:
                    p=todo.pop(); x=p%width; y=p//width
                    count+=1
                    x1=min(x1,x);x2=max(x2,x);y1=min(y1,y);y2=max(y2,y)
                    for q in (([p-1] if x>0 else [])+([p+1] if x+1<width else [])+
                              ([p-width] if y>0 else [])+([p+width] if y+1<height else [])):
                        if q in points:
                            points.remove(q);todo.append(q)
                w=x2-x1+1;h=y2-y1+1
                if 50<=w<=350 and 12<=h<=70 and count>=w*h*.28:
                    boxes.append((x1+x0,y1+y0,w,h))
            print(f'GUI_{self.role.upper()}_CENTRAL_PRIMARY_COLOR_GEOMETRY boxes={boxes}',flush=True)
            return boxes
        finally:
            scratch.unlink(missing_ok=True)

    def locate_join_group(self):
        width,height=self.dimensions()
        # The exact button is in the main voice-channel card, not sidebar
        # and not the bottom call dock. Capture only that own visible region.
        rect=(280,88,width-280,min(height-270,600))
        for i in range(4):
            rows=self.words(invert=i%2==0)
            full=[p for p in label_boxes(rows,'Join group call')
                  if p[0]>=rect[0] and rect[1]<=p[1]<=rect[1]+rect[3]]
            if len(full)==1:
                print('GUI_'+self.role.upper()+'_CENTRAL_EXACT_JOIN_GROUP_CALL_VISIBLE',flush=True)
                return full[0]
            crop=self.crop_read(rect,'Join group call',i%2==1,6 if i<2 else 11)
            if len(crop)==1:
                print('GUI_'+self.role.upper()+'_CENTRAL_EXACT_JOIN_GROUP_CALL_PRIVATE_CROP',flush=True)
                return crop[0]
            time.sleep(.25)
        for x,y,w,h in self.central_primary_boxes(rect):
            # Color cannot authorize a click. Read the actual exact button
            # text inside that candidate bounding box, then and only then click.
            for mode in (False,True):
                boxes=self.crop_read((x,y,w,h),'Join group call',mode,7)
                if len(boxes)==1:
                    print('GUI_'+self.role.upper()+'_CENTRAL_EXACT_JOIN_GROUP_CALL_PRIMARY_CROP',flush=True)
                    return boxes[0]
        print(f'GUI_{self.role.upper()}_CENTRAL_CTA_NOT_LOCATED viewport={width}x{height}',flush=True)
        raise LabError('FAIL_GUI_'+self.role.upper()+'_CENTRAL_JOIN_GROUP_CALL_NOT_VISIBLE')

    def join_call(self,account,call):
        self.click_label('NightCrew','GROUP_NOT_VISIBLE')
        lobby=self.locate('Lobby','VOICE_CHANNEL_NOT_VISIBLE')
        if not (0 < lobby[0] < 280):raise LabError('FAIL_GUI_'+self.role.upper()+'_LOBBY_NOT_IN_NAVIGATION')
        self.click_xy(*lobby)
        self.command('xdotool','mousemove','--window',self.window,'600','80')
        self.central_join_point=None
        self.confirm_channel_header()
        print('GUI_' + self.role.upper() + '_VOICE_CHANNEL_SELECTED',flush=True)
        # No harness call/join writes. Read real route after the actual click.
        api('GET',call+'/route',token=account['token'],expected=403)
        self.click_xy(*(self.central_join_point or self.locate_join_group()))
        deadline=time.monotonic()+15
        while time.monotonic()<deadline:
            try:
                route=api('GET',call+'/route',token=account['token'])
                if route['route']=='sfu' and any(m['user_id']==account['user_id'] for m in route['members']):
                    break
            except LabError:
                pass
            time.sleep(.2)
        else:
            raise LabError('FAIL_GUI_'+self.role.upper()+'_REAL_SFU_LEASE_NOT_OBSERVED_AFTER_CLICK')
        print('GUI_'+self.role.upper()+'_REAL_SFU_LEASE_FROM_GUI_CLICK',flush=True)
        self.locate('SFU voice','SFU_CONNECTED_LABEL_NOT_VISIBLE',min_y=self.bottom(),retries=16)
        self.locate('Unmute','INITIAL_MUTED_CONTROL_NOT_VISIBLE',min_y=self.bottom())
        print('GUI_' + self.role.upper() + '_SFU_JOINED_INITIALLY_MUTED',flush=True)

    def select_input_output(self):
        self.click_label('Settings','SETTINGS_CONTROL_NOT_VISIBLE',max_y=80)
        anchor=self.locate('Account & appearance','VOICE_SETTINGS_TAB_ROW_NOT_VISIBLE')
        choices=[pos for pos in label_boxes(self.words(),'Voice')
                 if abs(pos[1]-anchor[1])<=18 and pos[0]>anchor[0]]
        if len(choices)!=1:
            raise LabError('FAIL_GUI_' + self.role.upper() + '_VOICE_SETTINGS_TAB_NOT_UNAMBIGUOUS')
        self.click_xy(*choices[0])
        self.locate('Voice & devices','VOICE_SETTINGS_HEADING_NOT_VISIBLE',topmost=True)
        heading=self.locate('Voice & devices','VOICE_SETTINGS_HEADING_NOT_VISIBLE',topmost=True)
        for label,stage in [('Juniper','EXPLICIT_VIRTUAL_MIC_NOT_VISIBLE'),
                            ('Cobalt','EXPLICIT_VIRTUAL_OUTPUT_NOT_VISIBLE')]:
            found=None
            width,height=self.dimensions()
            x=max(0,heading[0]-155);y=max(0,heading[1]-8)
            rect=(x,y,min(600,width-x),min(560,height-y-30))
            for i in range(13):
                rows=self.words(invert=i%2==0)
                choices=[pt for pt in label_boxes(rows,label) if x<=pt[0]<x+rect[2] and y<=pt[1]<y+rect[3]]
                # Both the default alias and a monitor can include a device name.
                # A clean standalone button starts along the native device-button column;
                # crop the left side to exclude unrelated outer panes. The remote waveform
                # is independently measured after the click; an OCR hit is not acceptance.
                if len(choices)==1:
                    found=choices[0];break
                section_height=rect[3]
                for mode in (False,True):
                    candidates=self.crop_read(rect,label,mode,11)
                    if len(candidates)==1:
                        found=candidates[0];break
                if found is not None:break
                print('GUI_'+self.role.upper()+'_FIND_DEVICE_'+label.upper()+
                      '_SCROLL_'+str(i)+'_EXACT_MATCHES_'+str(len(choices))+
                      '_IN_HEADER_'+str(bool(label_boxes(rows,'Input device')))+
                      '_OUT_HEADER_'+str(bool(label_boxes(rows,'Output device'))),flush=True)
                # Own verified settings surface only; never click another window or
                # select a different/dummy device merely to make the test pass.
                self.command('xdotool','mousemove','--window',self.window,
                             str(min(width-10,x+210)),str(min(height-30,y+section_height//2)),'click','5')
                time.sleep(.25)
            if found is None:
                found=self.locate(label,stage,retries=2)
            self.click_xy(*found)
        print('GUI_' + self.role.upper() + '_EXPLICIT_MIC_AND_OUT_CLICKED',flush=True)
        # Exit the actual settings overlay through its labelled, focusable action.
        # It must not intercept taps intended for the call dock.
        self.click_label('Close settings','EXPLICIT_CLOSE_SETTINGS_NOT_VISIBLE',topmost=True)
        for _ in range(5):
            if not label_boxes(self.words(),'Close settings'): break
            time.sleep(.2)
        else: raise LabError('FAIL_GUI_SETTINGS_SURFACE_DID_NOT_CLOSE')
        print('GUI_'+self.role.upper()+'_CLOSED_AUDIO_SETTINGS_RETURNED_TO_ACTIVE_CALL',flush=True)

    def verify_named_capture(self, expected):
        for _ in range(30):
            def pa(what):
                report=subprocess.run(['/usr/bin/pactl','-f','json','list',what],env=self.env,
                                      check=True,capture_output=True,timeout=3)
                return json.loads(report.stdout)
            names={e['index']:e['name'] for e in pa('sources')}
            opened=any(names.get(row.get('source'))=='mic' for row in pa('source-outputs'))
            if opened==expected:
                print('GUI_'+self.role.upper()+'_NAMED_MIC_CAPTURE_'+('OPEN' if opened else 'CLOSED'),flush=True)
                return
            time.sleep(.15)
        raise LabError('FAIL_GUI_'+self.role.upper()+'_NAMED_MIC_CAPTURE_POSTCONDITION')

    def mic_face(self, known):
        # Pixel signature of only the already identified button face, pointed
        # outside the button so hover cannot be the changed-state signal.
        self.command('xdotool','mousemove','--window',self.window,'12','12')
        time.sleep(.25)
        x,y=known
        shot=self.root/'private-mic-face.png'
        try:
            self.command('import','-window',self.window,'-crop',f'64x24+{max(0,x-43)}+{max(0,y-12)}',str(shot))
            value=self.command('identify','-format','%#',str(shot)).strip()
            if not re.fullmatch('[a-fA-F0-9]{64}',value): raise LabError('FAIL_GUI_MIC_FACE_DIGEST')
            return value
        finally: shot.unlink(missing_ok=True)

    def unmute(self):
        old=self.locate('Unmute','UNMUTE_CONTROL_NOT_VISIBLE',min_y=self.bottom())
        self.mic_control_point=old; self.mic_control_geometry=self.dimensions()
        self.muted_face=self.mic_face(old)
        self.click_xy(*old)
        self.verify_named_capture(True)
        self.open_face=self.mic_face(old)
        if self.open_face==self.muted_face: raise LabError('FAIL_GUI_MIC_UNMUTE_FACE_UNCHANGED')
        print('GUI_'+self.role.upper()+'_EXPLICIT_UNMUTE_CHANGED_CONTROL_AND_OPENED_SELECTED_MIC',flush=True)

    def mute(self):
        # Same actual toggle previously found by its exact label, inside the
        # unchanged owned window, same measured face, with active capture.
        # A rename/relayout/other button cannot silently pass: require its
        # source to close and this peer's remote tone to stop independently.
        if self.dimensions()!=self.mic_control_geometry or self.mic_face(self.mic_control_point)!=self.open_face:
            raise LabError('FAIL_GUI_KNOWN_MIC_TOGGLE_MOVED_OR_CHANGED')
        self.verify_named_capture(True)
        self.click_xy(*self.mic_control_point)
        self.verify_named_capture(False)
        if self.mic_face(self.mic_control_point)==self.open_face: raise LabError('FAIL_GUI_MIC_MUTE_FACE_UNCHANGED')
        print('GUI_'+self.role.upper()+'_EXPLICIT_MUTE_CHANGED_CONTROL_AND_CLOSED_SELECTED_MIC',flush=True)

    def leave(self):
        self.click_label('Leave call','LEAVE_CALL_CONTROL_NOT_VISIBLE',min_y=self.bottom())


def verify_call_members(call, accounts):
    want = {account['user_id'] for account in accounts.values()}
    for account in accounts.values():
        route = api('GET',call+'/route',token=account['token'])
        if route['route'] != 'sfu' or {m['user_id'] for m in route['members']} != want:
            raise LabError('FAIL_GUI_CONTROL_CALL_MEMBERS')
    print('GUI_CONTROL_REAL_SFU_LEASES_BOTH_PARTICIPANTS',flush=True)


def source_binary(path, *, receiver_witness=False):
    matches=set()
    for line in path.read_text().splitlines():
        try:row=json.loads(line)
        except ValueError:continue
        target=row.get('target',{})
        name,kind=('relayhush_media','lib') if receiver_witness else ('participant_mix_gui_source','test')
        pkg=row.get('package_id','')
        if (row.get('reason')=='compiler-artifact' and target.get('name')==name and target.get('kind')==[kind]
                and row.get('profile',{}).get('test') is True and ('relayhush-media@' in pkg or '/crates/media#' in pkg)
                and row.get('executable')):
            matches.add(Path(row['executable']).resolve())
    if len(matches)!=1:raise LabError('FAIL_GUI_EXACT_STREAM_SOURCE_BINARY')
    result=matches.pop()
    if not result.is_file() or not os.access(result,os.X_OK):raise LabError('FAIL_GUI_EXACT_STREAM_SOURCE_BINARY')
    return result


def open_mixer(gui,name):
    if getattr(gui,'gpui_mix',False):return gui.open_mix(name)
    x,y=gui.locate(name,'MIX_PARTICIPANT_NOT_VISIBLE',min_y=gui.bottom(),retries=12)
    for i in range(10):
        choices=[(px,py) for px,py in label_boxes(gui.words(invert=i%2==0),'Sound',y-20,y+20) if px>x]
        if choices:
            gui.click_xy(*min(choices,key=lambda p:p[0]));break
        time.sleep(.25)
    else:raise LabError('FAIL_GUI_MIX_SOUND_BUTTON_NOT_VISIBLE')
    gui.locate('Participant volume','MIX_POPUP_PARTICIPANT_LABEL_NOT_VISIBLE')


def lane_rects(rows, size):
    """Lane captions and their different mute controls anchor one exact popup."""
    width,height=size
    names=('Only on your computer','Participant volume','Mute participant','Stream volume','Mute stream')
    matched=[label_boxes(rows,name) for name in names]
    if any(len(boxes)!=1 for boxes in matched):
        raise LabError('FAIL_GUI_MIX_LANE_ANCHORS_NOT_UNIQUE')
    (own_x,own_y),voice,voice_mute,stream,stream_mute=[boxes[0] for boxes in matched]
    if not (own_y < voice[1] < voice_mute[1] < stream[1] < stream_mute[1] < height):
        raise LabError('FAIL_GUI_MIX_LANE_ANCHOR_ORDER')
    if max(x for x,_ in (voice,voice_mute,stream,stream_mute))-min(x for x,_ in (voice,voice_mute,stream,stream_mute)) > 75:
        raise LabError('FAIL_GUI_MIX_LANE_ANCHOR_ALIGNMENT')
    if abs(own_x-voice[0])>110:
        raise LabError('FAIL_GUI_MIX_LANE_SCOPE')
    def rect(caption,mute):
        # The real numeric edit sits immediately to the right of the 130pt
        # slider on the row BETWEEN its caption and distinct mute checkbox.
        # The crop is deliberately narrow; no other popup, lane or chat number
        # is a candidate. Coordinates are relative to the owned app window.
        left=max(caption[0],mute[0])+35
        right=min(width,caption[0]+230)
        top=caption[1]+6
        bottom=min(height,mute[1]-6)
        if right-left<65 or not 16<=bottom-top<=85:
            raise LabError('FAIL_GUI_MIX_LANE_RECT')
        return (left,top,right-left,bottom-top)
    return rect(voice,voice_mute),rect(stream,stream_mute)


def percent_point(boxes, rect):
    """No ambiguous number, guessed coordinate or candidate outside this lane."""
    x,y,w,h=rect
    valid=[(px,py) for px,py in boxes if x <= px < x+w and y <= py < y+h]
    return valid[0] if len(valid)==1 and len(boxes)==1 else None


def mixer_rects(gui):
    if gui.command('xdotool','getwindowpid',gui.window)!=str(gui.proc.pid):
        raise LabError('FAIL_GUI_MIX_WINDOW_OWNER')
    rows=[]
    for i in range(10):
        try:
            rows=gui.words(invert=i%2==0)
            return lane_rects(rows,gui.dimensions())
        except LabError:
            time.sleep(.2)
    known={name:label_boxes(rows,name) for name in ('Only on your computer','Participant volume','Mute participant','Stream volume','Mute stream')}
    print(f'GUI_{gui.role.upper()}_MIX_LANE_ANCHOR_DIAG {known}',flush=True)
    raise LabError('FAIL_GUI_MIX_EXACT_LANE_GEOMETRY')


def read_level(gui, label, expected):
    if getattr(gui,'gpui_mix',False):return gui.level(label,expected)
    if not 0<=expected<=100 or label not in ('Participant volume','Stream volume'):
        raise LabError('FAIL_GUI_MIX_PERCENT_REQUEST')
    index=0 if label=='Participant volume' else 1
    rect=mixer_rects(gui)[index]
    # Field is normally a small integer and adjacent percent sign. Crop and
    # magnify only this lane. No fallback to a whole-window number.
    for i,(polarity,psm) in enumerate([(True,7),(False,7),(True,11),(False,11),(True,6),(False,6)]*2):
        boxes=gui.crop_read(rect,str(expected),polarity,psm)
        if (point:=percent_point(boxes,rect)) is not None:
            print(f'GUI_{gui.role.upper()}_VISIBLE_{["VOICE","STREAM"][index]}_PERCENT_{expected}',flush=True)
            return point
        if i==5:
            rect=mixer_rects(gui)[index]
        time.sleep(.15)
    print(f'GUI_{gui.role.upper()}_NUMERIC_FIELD_NOT_READ lane={index} expected={expected} crop={rect}',flush=True)
    capture_region(gui,getattr(gui,'mixer_capture_dir',None),'mixer-numeric-failure-fixture.png',rect)
    raise LabError('FAIL_GUI_MIX_CONFIRMED_NUMERIC_FIELD_NOT_VISIBLE')


def verify_levels(gui,voice,stream):
    read_level(gui,'Participant volume',voice)
    read_level(gui,'Stream volume',stream)


def capture_region(gui, directory, name, rect):
    if directory is None:
        return
    if gui.command('xdotool','getwindowpid',gui.window)!=str(gui.proc.pid):
        raise LabError('FAIL_GUI_MIX_CAPTURE_OWNER')
    x,y,w,h=rect
    width,height=gui.dimensions()
    if not (0<=x<x+w<=width and 0<=y<y+h<=height):
        raise LabError('FAIL_GUI_MIX_CAPTURE_BOUNDS')
    scratch=gui.root/'private-mixer-capture.png'
    try:
        gui.command('import','-window',gui.window,str(scratch))
        gui.command('convert',str(scratch),'-crop',f'{w}x{h}+{x}+{y}','+repage',str(directory/name))
    finally:
        scratch.unlink(missing_ok=True)


def capture_mixer(gui,directory,name):
    if getattr(gui,'gpui_mix',False):
        if directory is not None:raise LabError('FAIL_GPUI_MIX_FORBIDS_UNVERIFIED_SCREENSHOT_PATH')
        return
    if directory is None:
        return
    voice,stream=mixer_rects(gui)
    width,height=gui.dimensions()
    x=max(0,min(voice[0],stream[0])-140)
    y=max(0,voice[1]-90)
    right=min(width,max(voice[0]+voice[2],stream[0]+stream[2])+15)
    bottom=min(height,stream[1]+stream[3]+62)
    capture_region(gui,directory,name,(x,y,right-x,bottom-y))


def set_level(gui,label,before,after):
    if getattr(gui,'gpui_mix',False):return gui.set_level(label,before,after)
    x,y=read_level(gui,label,before)
    gui.click_xy(x,y)
    gui.command('xdotool','key','ctrl+a')
    gui.command('xdotool','type','--clearmodifiers',str(after))
    gui.command('xdotool','key','Return')
    time.sleep(.7)
    read_level(gui,label,after)


def close_mixer(gui):
    if getattr(gui,'gpui_mix',False):return gui.close_mix()
    gui.command('xdotool','key','Escape');time.sleep(.4)


def listen_source(gui,_identity):
    open_mixer(gui,'Casey')
    gui.click_label('Listen to stream sound','MIX_EXPLICIT_STREAM_CONSENT_NOT_VISIBLE',retries=16)
    gui.locate('Stop listening to stream sound','MIX_STREAM_CONSENT_NOT_CONFIRMED',retries=16)
    close_mixer(gui)


def bounded_gui_tone(root,role,env,processes,freq):
    # The extended GUI scenario can outlast the unchanged 230-second
    # two-peer fixture. A finite file under the private fixture directory
    # supplies local invented tones, never microphone/user recordings.
    parent=root/role
    path=parent/'tone.raw'
    cell=array.array('h',(int(8000*(.75+.25*math.sin(2*math.pi*5*i/48000))
                              *math.sin(2*math.pi*freq*i/48000)) for i in range(48000)))
    with path.open('wb') as out:
        for _ in range(600):
            out.write(cell.tobytes())
    with path.open('rb') as inp:
        return lab.spawn(processes,['pacat','--playback','--raw','--rate=48000','--channels=1',
            '--format=s16le','--device=micfeed','--latency-msec=100'],env,parent,stdin=inp)


def measure_mix(root,envs,processes,observer=None):
    from contextlib import nullcontext
    from gui_mix_signal import trace
    from gui_capture_clock import DeliveryClock
    clock=DeliveryClock(time.monotonic(),on_delivery=observer.primary_delivery if observer.overlap else None) if observer else None
    with observer.capture() if observer is not None else nullcontext():
        pcm=lab.capture(root,envs,processes,include_fixture_inputs=True,delivery_clock=clock)
    try:return {role:{freq:trace(data,freq) for freq in (400,700,900,1300)} for role,data in pcm.items()}, pcm, clock
    except ValueError as exc:raise LabError('FAIL_GUI_MIX_SHORT_OR_INVALID_PCM') from exc

def assert_ratio(current,baseline,role,freq,lo,hi):
    from gui_mix_signal import check,ratios
    from statistics import median
    a,b=current[role][freq],baseline[role][freq]
    if not check(a,b,lo,hi):
        r=ratios(a,b)
        levels=(f'min={min(r):.2f} median={median(r):.2f} max={max(r):.2f}' if r else 'invalid-baseline')
        raise LabError(f'FAIL_GUI_MIX_SPECTRAL_{role.upper()}_{freq} {levels}')

def report_capture_after_failure(gui,root):
    from gui_mix_signal import capture_summary
    from gui_mix_witness import private_source_levels
    if gui.env.get('PULSE_SERVER')!='unix:'+str(root/gui.role/'pulse.sock'):
        raise LabError('FAIL_GUI_DIAGNOSTIC_PRIVATE_SOCKET')
    def lists(what):
        proc=subprocess.run(['/usr/bin/pactl','-f','json','list',what],env=gui.env,check=True,capture_output=True,timeout=3)
        return json.loads(proc.stdout)
    sources,outputs=lists('sources'),lists('source-outputs')
    count,muted,corked=capture_summary(sources,outputs,gui.proc.pid)
    source_mute,device_percent,stream_percent=private_source_levels(sources,outputs,gui.proc.pid)
    print(f'GUI_MIX_PULSE_GAIN_{gui.role.upper()} source_muted={source_mute} source_pct={device_percent} capture_stream_pct={stream_percent}',flush=True)
    print(f'GUI_MIX_AFTER_FAILURE_{gui.role.upper()} exact_pid_named_mic={count} muted={muted} corked={corked}',flush=True)

def verify_participant_mixer(a,b,source,account,call,root,envs,processes,capture_dir,witness,*,overlap=False,senders=None,focused=False):
    from statistics import median
    # Third peer is a deliberately synthetic publisher. Both actual GUI clients
    # independently receive its distinct authorized microphone and stream tracks.
    cenv=lab.start_pulse(root,'c',processes)
    bounded_gui_tone(root,'c',cenv,processes,900)
    lease=api('POST',call+'/join',{},account['token'])['lease']
    grant=api('POST',call+'/token',{'lease':lease,'mode':'sfu'},account['token'])
    marker=root/'c'
    if overlap:
        if not getattr(a,'gpui_mix',False):raise LabError('FAIL_OVERLAP_PRIVATE_GPUI_ONLY')
        (marker/'enable-private-decoder-overlap').write_bytes(b'1')
        print('GPUI_ADDITIONAL_ORIGINAL_INTERVAL_ROOM not_a_retry_or_replacement_gate',flush=True)
    source_env=cenv|{'RH_GUI_SOURCE_URL':grant['url'],'RH_GUI_SOURCE_TOKEN':grant['token'],'RH_GUI_SOURCE_DIR':str(marker)}
    test_name='synthetic_gui_stream_source'
    if getattr(a,'gpui_mix',False):
        test_name='sfu::gui_fixture_witness::synthetic_gui_stream_source'
        source_env.update(RH_GUI_FIXTURE_VIDEO='1',RH_GUI_FIXTURE_A=witness.known['a'].removeprefix('user-'),
                          RH_GUI_FIXTURE_B=witness.known['b'].removeprefix('user-'))
    publisher=lab.spawn(processes,[str(source),test_name,'--ignored','--exact'],source_env,marker)
    deadline=time.monotonic()+25
    while not (marker/'stream-ready').is_file():
        if publisher.poll() is not None or time.monotonic()>deadline:raise LabError('FAIL_GUI_SYNTHETIC_SOURCE_PUBLICATION')
        time.sleep(.2)
    identity='user-'+str(account['user_id'])
    stop_heartbeat=threading.Event()
    heartbeat_failed=threading.Event()
    def keep_fixture_lease():
        while not stop_heartbeat.wait(10):
            try:
                api('POST',call+'/heartbeat',{'lease':lease},account['token'])
            except LabError:
                heartbeat_failed.set()
                return
    heart=threading.Thread(target=keep_fixture_lease,daemon=True)
    heart.start()
    try:
        if getattr(a,'gpui_mix',False):
            a.verify_remote_picture();b.verify_remote_picture()
            (marker/'stop-fixture-video').touch()
            until=time.monotonic()+6
            while not (marker/'fixture-video-stopped').is_file():
                if publisher.poll() is not None or time.monotonic()>until:raise LabError('FAIL_GPUI_SOURCE_VIDEO_STOP')
                time.sleep(.1)
        for gui in (a,b):
            gui.mixer_capture_dir=capture_dir
            listen_source(gui,identity)
        time.sleep(2)
        # C's already selected, private speaker independently hears A and B. No
        # operation below changes subscriptions/levels or uses any real input.
        witness_envs={**envs,'c':cenv}
        if focused:
            from gui_mix_bracket import CaptureBrackets
            from gui_sender_focused import run as compare
            if senders is None or not overlap:raise LabError('FAIL_FOCUSED_SCOPE')
            ids={r:int(witness.known[r].removeprefix('user-')) for r in ('a','b')}
            ids['c']=account['user_id']
            compare(lab,root,witness_envs,processes,CaptureBrackets(marker,senders=senders,focused=True),
                    a,b,lambda:witness.focused_snapshot(ids))
            (marker/'finish-stream').write_text('ok')
            if publisher.wait(timeout=15)!=0:raise LabError('FAIL_FOCUSED_CLEANUP')
            stop_heartbeat.set();heart.join(timeout=5)
            api('POST',call+'/leave',{'lease':lease},account['token'])
            return
        def room_report(when):
            for role,(active,count,muted,changed) in witness.snapshot().items():
                print(f'GUI_MIX_SFU_{when}_{role.upper()} active={active} mic_tracks={count} muted={muted} changed_since_first={changed}',flush=True)
        def failure_tail():
            # Never turn the original failing interval green. No GUI/media action,
            # subscription change, retries, or sample/credential persistence.
            if getattr(a,'gpui_mix',False):(marker/'observe-remote-counters').touch()
            room_report('FIRST_FAILURE')
            for g in (a,b):report_capture_after_failure(g,root)
            follow_batches=[]
            for i in range(2):
                snapshots=lab.capture(root,witness_envs,processes,include_fixture_inputs=True,witness_named_mics=True)
                if getattr(a,'gpui_mix',False):follow_batches.append(snapshots)
                from gui_mix_signal import trace
                fields=[]
                for role,hz in [('a_input',400),('a_remap',400),('b',400),('c',400),('b_input',700),('b_remap',700),('a',700),('c',700)]:
                    scale=median(baseline[role.replace('_remap','_input')][hz])
                    value=median(trace(snapshots[role],hz))
                    fields.append(f'{role}{hz}={value:.0f}/ref{scale:.0f}')
                print(f'GUI_MIX_UNTOUCHED_FOLLOWUP_{i+1} '+' '.join(fields),flush=True)
            room_report('STILL_UNTOUCHED')
            if getattr(a,'gpui_mix',False):
                from gui_mix_witness import validated_receiver_stats
                f=marker/'remote-counter-summary'
                if not f.is_file() or f.stat().st_size>2048:raise LabError('FAIL_MIX_COUNTER_WITNESS_MISSING')
                for role,row in validated_receiver_stats(json.loads(f.read_text())).items():
                    print(f'GUI_MIX_RTC_COUNTERS_C_FROM_{role.upper()} '+' '.join(f'{k}={row[k]}' for k in sorted(row)),flush=True)
                try:
                    from gui_mix_witness import validated_decoder_bands
                    bf=marker/'active-decoder-bands'
                    if not bf.is_file() or bf.stat().st_size>512:raise ValueError('unknown')
                    for who,row in validated_decoder_bands(json.loads(bf.read_text())).items():
                        label='GUI_MIX_C_AUTHORIZED_SINGLE_DECODED_MIC_'+who.upper()
                        if row is None: print(label+' UNKNOWN',flush=True)
                        else: print(label+' '+' '.join(f'{k}={v}' for k,v in zip(('all_rms','hz400','hz700','hz900','hz1300','other_rms','other_peak_hz'),row)),flush=True)
                except (LabError,ValueError,OSError):
                    print('GUI_MIX_C_SINGLE_DECODED_MIC_WITNESS_UNKNOWN',flush=True)
                # Process only after original/follow-up captures and receiver stats. This
                # computation cannot create a gap inside the windows it reports.
                from gui_mix_spectrum import report
                for index,batch in enumerate(follow_batches,1):report(f'FOLLOWUP_{index}',batch,reference_spectrum)
        def report_original_own_speakers(label,levels):
            if not getattr(a,'gpui_mix',False):return
            from gui_mix_signal import own_speaker_band
            for role in ('a','b'):
                row=own_speaker_band(levels,role)
                print(f'GPUI_OWN_SPEAKER_BAND {label} {role.upper()} '+
                      ('UNKNOWN' if row is None else 'source_median=%d own_median=%d own_peak=%d displayed_median_ppm=%d'%row),flush=True)
        def original_frequency_witness(when,raw):
            if getattr(a,'gpui_mix',False):
                try:
                    from gui_mix_spectrum import report
                    report(when,raw,reference_spectrum)
                except (ValueError,TypeError,KeyError,ArithmeticError):
                    print('GUI_MIX_ORIGINAL_FREQUENCY_WITNESS_UNAVAILABLE_FAILURE_RETAINED',flush=True)
        def report_without_replacing_failure():
            try:failure_tail()
            except (LabError,OSError,ValueError,TypeError,KeyError,subprocess.SubprocessError):
                print('GUI_MIX_ADDITIONAL_WITNESS_UNAVAILABLE_ORIGINAL_FAILURE_RETAINED',flush=True)
        room_report('BASELINE')
        from gui_mix_bracket import CaptureBrackets
        observer=CaptureBrackets(marker,senders=senders) if getattr(a,'gpui_mix',False) else None
        baseline,baseline_raw,baseline_delivery=measure_mix(root,witness_envs,processes,observer)
        baseline_bracket=observer.latest if observer else None
        if getattr(a,'gpui_mix',False):
            from gui_mix_spectrum import bundle
            reference_spectrum=bundle(baseline_raw)
        else:reference_spectrum={}
        required=[('a_input',400),('b_input',700),('a',900),('a',1300),('a',700),('b',900),('b',1300),('b',400),('c',400),('c',700)]
        if any(min(baseline[r][f])<40 for r,f in required):
            print('GUI_MIX_BASELINE_MIN '+' '.join(f'{r}{f}={min(baseline[r][f]):.1f}' for r,f in required),flush=True)
            report_original_own_speakers('BASELINE',baseline)
            if observer:observer.report('BASELINE')
            if baseline_delivery:baseline_delivery.report('BASELINE',baseline_raw,len(baseline_raw['c']))
            report_without_replacing_failure()
            original_frequency_witness('ORIGINAL_BASELINE',baseline_raw)
            raise LabError('FAIL_GUI_MIX_BASELINE_BOTH_TRACKS')
        del baseline_raw
        print('GUI_MIX_BOTH_DISTINCT_REMOTE_TRACKS_AND_INDEPENDENT_RECEIVER_BASELINE',flush=True)

        def phase(name, voice, stream, deaf=False, mic_muted=False, republished=False, b_deaf=False, b_mic_off=False):
            if heartbeat_failed.is_set() or publisher.poll() is not None:
                raise LabError('FAIL_GUI_MIX_FIXTURE_LIFETIME')
            time.sleep(.8)
            pcm,raw_measurement,delivery=measure_mix(root,witness_envs,processes,observer)
            def limits(value):
                return (0,.12) if value==0 else (.65,1.35) if value==100 else (.5*value/100,1.65*value/100)
            for sender,freq in [('a_input',400),('b_input',700)]:
                assert_ratio(pcm,baseline,sender,freq,*limits(100))
            # Diagnostic stage name and bounded ratios only. No raw PCM is retained.
            print(f'GUI_MIX_GENERATED_INPUTS_PRESENT {name}',flush=True)
            try:
                from gui_mix_signal import expected_tracks
                for (role,hz),value in expected_tracks(voice,stream,a_deaf=deaf,a_mic_off=mic_muted,
                        b_stream_withdrawn=republished,b_deaf=b_deaf,b_mic_off=b_mic_off).items():
                    assert_ratio(pcm,baseline,role,hz,*limits(value))
            except LabError:
                # The original mandatory gate has already failed. Reuse its ten scalar bands
                # at each sender's own output, never start another capture or touch a track.
                report_original_own_speakers('BASELINE',baseline)
                report_original_own_speakers(name,pcm)
                if observer:
                    if baseline_bracket is not None:observer.report('BASELINE',sample=baseline_bracket)
                    observer.report(name)
                if delivery and baseline_delivery:
                    baseline_delivery.report('BASELINE',raw_measurement,len(raw_measurement['c']))
                    delivery.report(name,raw_measurement,len(raw_measurement['c']))
                from gui_mix_signal import ratios as intervals
                for role,freq in [('a_input',400),('b',400),('c',400),('b_input',700),('a',700),('c',700)]:
                    levels=intervals(pcm[role][freq],baseline[role][freq])
                    if levels:print(f'GUI_MIX_TWO_RECEIVERS {name} {role}{freq} min={min(levels):.2f} median={median(levels):.2f} max={max(levels):.2f}',flush=True)
                report_without_replacing_failure()
                original_frequency_witness('ORIGINAL_'+name,raw_measurement)
                if getattr(a,'gpui_mix',False) and not any((deaf,mic_muted,b_deaf,b_mic_off)):
                    from gui_speech_witness import while_both_open
                    while_both_open(root,witness_envs,processes,(a,b),supplemental=True)
                raise
            ratios=' '.join(f'{r}{f}={median(pcm[r][f])/max(1.0,median(baseline[r][f])):.2f}'
                            for r,f in [('a',900),('a',1300),('a',700),('b',900),('b',1300),('b',400)])
            print(f'GUI_MIX_PHASE_VERIFIED {name} {ratios}',flush=True)

        phase('STEADY_NO_MIXER_INTERACTION',100,100)
        open_mixer(a,'Casey')
        verify_levels(a,100,100)
        set_level(a,'Participant volume',100,40)
        phase('VOICE_40_STREAM_100',40,100)
        set_level(a,'Stream volume',100,35)
        verify_levels(a,40,35)
        phase('VOICE_40_STREAM_35',40,35)
        print('GUI_MIX_REAL_INDEPENDENT_VOICE_40_AND_STREAM_35_LOCAL_RECEIVER',flush=True)

        # Both percentages are readable in the actual separate client window;
        # reopening also proves a committed value rather than an in-flight edit.
        close_mixer(a)
        open_mixer(a,'Casey')
        verify_levels(a,40,35)
        capture_mixer(a,capture_dir,'mixer-adjusted-fixture.png')
        open_mixer(b,'Casey')
        verify_levels(b,100,100)
        capture_mixer(b,capture_dir,'mixer-independent-fixture.png')
        close_mixer(b)

        set_level(a,'Participant volume',40,0)
        phase('VOICE_ZERO_STREAM_35',0,35)
        set_level(a,'Participant volume',0,40)
        phase('VOICE_RESTORE_40',40,35)
        set_level(a,'Stream volume',35,0)
        phase('STREAM_ZERO_VOICE_40',40,0)
        set_level(a,'Stream volume',0,35)
        phase('STREAM_RESTORE_35',40,35)

        a.click_label('Mute participant','MIX_MUTE_VOICE_CONTROL_NOT_VISIBLE')
        verify_levels(a,40,35)
        phase('VOICE_MUTE_PRESERVES_40',0,35)
        a.click_label('Mute participant','MIX_RESTORE_VOICE_CONTROL_NOT_VISIBLE')
        phase('VOICE_UNMUTE_RESTORES_40',40,35)
        a.click_label('Mute stream','MIX_MUTE_STREAM_CONTROL_NOT_VISIBLE')
        verify_levels(a,40,35)
        phase('STREAM_MUTE_PRESERVES_35',40,0)
        print('GUI_MIX_REAL_INDEPENDENT_VOICE_AND_STREAM_ZERO_MUTE_RESTORE',flush=True)

        close_mixer(a)
        a.click_label('Deafen','MIX_GLOBAL_DEAFEN_NOT_VISIBLE',min_y=a.bottom())
        phase('GLOBAL_DEAFEN',0,0,deaf=True,mic_muted=True)
        a.click_label('Listen','MIX_GLOBAL_LISTEN_NOT_VISIBLE',min_y=a.bottom())
        phase('GLOBAL_LISTEN_LOCAL_SELECTIONS',40,0,mic_muted=True)
        print('GUI_MIX_GLOBAL_DEAFEN_RESTORES_INDEPENDENT_LOCAL_SELECTIONS',flush=True)
        # Deafen intentionally keeps the mic muted even after listening resumes.
        a.unmute()
        phase('EXPLICIT_MIC_RESUME_BEFORE_ANY_MIXER_ACTION',40,0)
        open_mixer(a,'Casey')
        a.click_label('Mute stream','MIX_RESTORE_STREAM_NOT_VISIBLE')
        verify_levels(a,40,35)
        phase('STREAM_UNMUTE_RESTORES_35',40,35)

        # Explicit receiver-only stop; other receiver continues unaffected.
        a.click_label('Stop listening to stream sound','MIX_STOP_STREAM_CONTROL_NOT_VISIBLE')
        a.locate('Listen to stream sound','MIX_STOP_STREAM_NOT_CONFIRMED',retries=16)
        phase('RECEIVER_ONLY_STOP',40,0)
        a.click_label('Listen to stream sound','MIX_RESELECT_STREAM_CONTROL_NOT_VISIBLE')
        a.locate('Stop listening to stream sound','MIX_RESELECT_STREAM_NOT_CONFIRMED',retries=16)
        phase('RECEIVER_ONLY_EXPLICIT_RESELECT',40,35)
        close_mixer(a)

        def publisher_marker(name):
            deadline=time.monotonic()+15
            while not (marker/name).is_file():
                if publisher.poll() is not None or heartbeat_failed.is_set() or time.monotonic()>deadline:
                    raise LabError('FAIL_GUI_MIX_FIXTURE_MARKER_'+name.upper())
                time.sleep(.2)

        # Publisher explicitly withdraws and republishes a NEW separately
        # authorized fixture track. The GUI must not inherit listening consent.
        (marker/'stop-stream').write_text('ok')
        publisher_marker('stream-stopped')
        phase('PUBLISHER_STOP_BOTH_RECEIVERS',40,0,republished=True)
        (marker/'republish-stream').write_text('ok')
        publisher_marker('stream-republished')
        open_mixer(a,'Casey')
        a.locate('Listen to stream sound','MIX_NEW_TRACK_NOT_REQUIRING_CONSENT',retries=16)
        verify_levels(a,40,35)
        phase('NEW_TRACK_NO_AUTO_LISTEN',40,0,republished=True)
        a.click_label('Listen to stream sound','MIX_NEW_TRACK_EXPLICIT_LISTEN')
        a.locate('Stop listening to stream sound','MIX_NEW_TRACK_LISTEN_NOT_CONFIRMED',retries=16)
        phase('NEW_TRACK_EXPLICIT_A_RESELECT',40,35,republished=True)
        close_mixer(a)
        listen_source(b,identity)
        phase('NEW_TRACK_EXPLICIT_B_RESELECT',40,35)
        print('GUI_MIX_NEW_TRACK_REQUIRES_INDEPENDENT_EXPLICIT_CONSENT',flush=True)

        if getattr(a,'gpui_mix',False):
            # Real repeated consent cycles in both roles; never a pass-by-retry.
            # Every prior and new interval remains mandatory, with immediate exit on a failed one.
            for index,(role,client) in enumerate([('A',a),('B',b)]*3,1):
                name=f'REPEAT_{index}_{role}'
                client.click_label('Deafen','MIX_REPEAT_DEAFEN_NOT_VISIBLE',min_y=client.bottom())
                client.verify_named_capture(False)
                phase(name+'_DEAFEN',40,35,deaf=role=='A',b_deaf=role=='B')
                client.click_label('Listen','MIX_REPEAT_LISTEN_NOT_VISIBLE',min_y=client.bottom())
                client.node('Включить микрофон');client.verify_named_capture(False)
                phase(name+'_LISTEN_NO_MIC',40,35,mic_muted=role=='A',b_mic_off=role=='B')
                client.unmute()
                phase(name+'_EXPLICIT_MIC',40,35)
            print('GUI_MIX_SIX_ALTERNATING_CONSENT_CYCLES_VERIFIED_AT_BOTH_RECEIVERS',flush=True)

        # Restore default levels via the same visible fields, not private state.
        open_mixer(a,'Casey')
        set_level(a,'Stream volume',35,100)
        set_level(a,'Participant volume',40,100)
        verify_levels(a,100,100)
        phase('FINAL_RESTORE_DEFAULTS',100,100)
        # A diagnostic without a reproduced failure can still report two
        # previously measured intervals. Never alter the ordinary workload.
        if senders is not None and observer is not None and baseline_bracket is not None:
            observer.report('BASELINE',sample=baseline_bracket)
            observer.report('FINAL_RESTORE_DEFAULTS')
        if getattr(a,'gpui_mix',False):
            from gui_speech_witness import while_both_open
            while_both_open(root,witness_envs,processes,(a,b),supplemental=False)
        close_mixer(a)
        (marker/'finish-stream').write_text('ok')
        if publisher.wait(timeout=15)!=0:raise LabError('FAIL_GUI_SYNTHETIC_SOURCE_CLEANUP')
    finally:
        stop_heartbeat.set()
        heart.join(timeout=5)
    api('POST',call+'/leave',{'lease':lease},account['token'])
    print('NATIVE_GUI_PARTICIPANT_MIX_PASS (real two receivers, real separately authorized synthetic stream source)',flush=True)


def run(archive, desktop_json, control_json, source_json, host_inode, capture_dir, renderer='egui',workload='tones'):
    sfu.require_isolation(host_inode,'testnet')
    if workload not in ('tones','speech','speech-continuous','speech-covered','tones-overlap','tones-control','tones-sender-diagnostic','tones-sender-focused') or workload!='tones' and renderer!='gpui':raise LabError('FAIL_MIX_WORKLOAD')
    if workload=='tones-control':
        if renderer!='gpui' or capture_dir is not None:raise LabError('FAIL_PRIVATE_SYNTHETIC_TONE_SCOPE')
        from gui_tone_transfer_control import run as transfer
        return transfer()
    if renderer=='gpui':
        from gpui_fixture_controls import start_private_accessibility
        from gpui_mix_fixture import NativeMix
        if capture_dir is not None:raise LabError('FAIL_GPUI_MIX_CAPTURE_NOT_ALLOWED')
        start_private_accessibility()
        controls=NativeMix
    elif renderer=='egui':controls=Gui
    else:raise LabError('FAIL_MIX_UNKNOWN_RENDERER')
    desktop = exact_binary(desktop_json,'relayhush-desktop')
    control = exact_binary(control_json,'relayhush-server')
    source=source_binary(source_json,receiver_witness=renderer=='gpui')
    processes = []
    old = os.umask(0o077)
    def interrupted(_signum,_frame):
        raise LabError('FAIL_GUI_INTERRUPTED')
    previous = {sig:signal.signal(sig,interrupted) for sig in (signal.SIGINT,signal.SIGTERM)}
    try:
        with tempfile.TemporaryDirectory(prefix='rhgui-',dir='/tmp') as tmp:
            root = Path(tmp)
            try:
                # The build self-check proves voice compiled; no app session/device.
                check = subprocess.run([str(desktop),'--self-check'],cwd=root,env=sfu.build_env(root),
                                       stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=10)
                if check.returncode != 0 or b'native voice compiled: true' not in check.stdout or (renderer=='gpui' and (b'GPUI workbench compiled: true' not in check.stdout or b'Subscriber-local voice/stream gain compiled: true' not in check.stdout)):
                    raise LabError('FAIL_GUI_VOICE_BUILD')
                sender_stats_compiled=b'GPUI_PRIVATE_SYNTHETIC_SENDER_STATS_COMPILED: true' in check.stdout
                if sender_stats_compiled != (workload in ('tones-sender-diagnostic','tones-sender-focused')):
                    raise LabError('FAIL_PRIVATE_SENDER_DIAGNOSTIC_BUILD_SCOPE')
                ports = sfu.allocate_ports('testnet')
                creds = sfu.mint_credentials()
                server = sfu.extract_verified_server(archive,root/'livekit-server')
                keys,config = root/'keys.json', root/'config.json'
                sfu.write_private_json(keys,{creds.key:creds.secret})
                sfu.write_private_json(config,sfu.build_config(ports,'testnet'))
                server_proc = lab.spawn(processes,sfu.server_command(server,config,keys,ports,'testnet'),
                                        sfu.build_env(root),root)
                sfu.wait_ready(server_proc,ports.signal)
                ctrl_env = sfu.build_env(root) | {'RELAYHUSH_BIND':'127.0.0.1:8080',
                           'RELAYHUSH_DB':str(root/'control.sqlite'),
                           'RELAYHUSH_LIVEKIT_URL':'ws://127.0.0.1:8080',
                           'RELAYHUSH_LIVEKIT_UPSTREAM':f'ws://127.0.0.1:{ports.signal}',
                           'RELAYHUSH_LIVEKIT_KEY':creds.key,'RELAYHUSH_LIVEKIT_SECRET':creds.secret}
                ctrl = lab.spawn(processes,[str(control)],ctrl_env,root)
                for _ in range(60):
                    if ctrl.poll() is not None:
                        raise LabError('FAIL_GUI_CONTROL_STARTUP')
                    try:
                        if api('GET','/health') == {'status':'ok'}:
                            break
                    except LabError:
                        pass
                    time.sleep(.25)
                else:
                    raise LabError('FAIL_GUI_CONTROL_READY')
                accounts, call, publisher_account = setup_members()
                print('GUI_PRIVATE_FIXTURES_REGISTERED_NO_CALLS_MINTED',flush=True)
                envs = {role:lab.start_pulse(root,role,processes,gui_names=True) for role in ('a','b')}
                for env in envs.values():
                    verify_gui_endpoint_names(env)
                    choose_owned_fixture_defaults(env,'system-default')
                if workload in ('speech','speech-continuous','speech-covered'):
                    from gui_speech_call import run as speech_call
                    # A clean namespace and fresh private inputs. None of the four original
                    # continuous tones or the synthetic C publisher are started in this mode.
                    return speech_call(controls,desktop,root,envs,processes,{**accounts,'c':publisher_account},call,continuous=workload=='speech-continuous',covered=workload=='speech-covered')
                senders=None
                if workload in ('tones-sender-diagnostic','tones-sender-focused'):
                    from gui_sender_stats import SenderBrackets
                    senders=SenderBrackets(root,envs,accounts,call,host_inode)
                    print('GPUI_PRIVATE_SENDER_STATS_DIAGNOSTIC_ONLY_ORIGINAL_GATE_SEPARATE',flush=True)
                print('GUI_PRIVATE_TONE_INPUTS_START',flush=True)
                bounded_gui_tone(root,'a',envs['a'],processes,400)
                bounded_gui_tone(root,'b',envs['b'],processes,700)
                a = controls('a',desktop,root,envs['a'],processes)
                b = controls('b',desktop,root,envs['b'],processes)
                if renderer=='gpui':
                    for g in (a,b):g.bind_mixer_member(publisher_account['user_id'])
                if a.proc.pid == b.proc.pid:
                    raise LabError('FAIL_GUI_CLIENT_PROCESS_DISTINCT')
                clients={'a':a.proc,'b':b.proc}
                with desktop.open('rb') as exe:
                    digest=hashlib.file_digest(exe,'sha256').hexdigest()
                print('GUI_FOOTPRINT_EXECUTABLE bytes='+str(desktop.stat().st_size)+' sha256='+digest+
                      ' method=Linux_self_utime_stime_one_core_and_smaps_rollup_Rss,debug_without_symbols,Mesa_software',flush=True)
                for role,gui in [('a',a),('b',b)]:
                    gui.login(accounts[role])
                time.sleep(3)
                # Mixer-specific lab: don't consume virtual-tone lifetime on unrelated GUI footprint measurement.
                for role,gui in [('a',a),('b',b)]:
                    gui.join_call(accounts[role],call)
                verify_call_members(call,accounts)
                # This mixer lab uses the exact private default devices, not the independent
                # GUI device-selection acceptance (which remains elsewhere). Both app
                # capture and external output are independently verified below.
                for gui in (a,b):
                    if gui.command('pactl','get-default-source')!='mic' or gui.command('pactl','get-default-sink')!='out':
                        raise LabError('FAIL_GUI_MIX_PRIVATE_DEFAULT_DEVICES')
                print('GUI_MIX_CONFIRMED_PRIVATE_DEFAULT_MIC_OUT_NO_DEVICE_SELECTOR_CLAIM',flush=True)
                a.verify_named_capture(False); b.verify_named_capture(False)
                quiet = lab.capture(root,envs,processes)
                lab.verify_audio(quiet['a'],700,400,True)
                lab.verify_audio(quiet['b'],400,700,True)
                print('GUI_INITIAL_MUTE_NEGATIVE_CONTROL_VERIFIED',flush=True)
                a.unmute(); b.unmute()
                time.sleep(3)
                pcm = lab.capture(root,envs,processes)
                lab.verify_audio(pcm['a'],700,400)
                lab.verify_audio(pcm['b'],400,700)
                print('GUI_REAL_DUPLEX_REMOTE_VIRTUAL_TONES_VERIFIED',flush=True)
                from gui_mix_witness import ParticipantWitness
                witness=ParticipantWitness(creds,ports.signal,call,accounts)
                verify_participant_mixer(a,b,source,publisher_account,call,root,envs,processes,capture_dir,witness,overlap=workload in ('tones-overlap','tones-sender-diagnostic','tones-sender-focused'),senders=senders,focused=workload=='tones-sender-focused')
                if workload!='tones-sender-focused':
                    a.mute()
                    time.sleep(3)
                    pcm = lab.capture(root,envs,processes)
                    lab.verify_audio(pcm['a'],700,400)
                    lab.verify_audio(pcm['b'],400,700,True)
                    print('GUI_REAL_MUTE_REMOTE_AUDIO_STOP_VERIFIED',flush=True)
                a.leave();b.leave()
                deadline = time.monotonic()+15
                while time.monotonic()<deadline:
                    try:
                        for account in accounts.values():
                            api('GET',call+'/route',token=account['token'],expected=403)
                        break
                    except LabError:
                        time.sleep(.2)
                else:
                    raise LabError('FAIL_GUI_CONTROL_LEAVE_NOT_OBSERVED')
                print('GUI_REAL_LEAVE_LEASES_REVOKED',flush=True)
            finally:
                for sig in previous:
                    signal.signal(sig,signal.SIG_IGN)
                for process in reversed(processes):
                    sfu.terminate_group(process)
        if workload=='tones-sender-focused':
            print('FOCUSED_TEARDOWN_COMPLETE_ORIGINAL_RED_RETAINED',flush=True)
        else:
            print('NATIVE_GUI_VOICE_PASS (two native apps, actual GUI actions, private virtual audio, isolated namespace, teardown complete)',flush=True)
    finally:
        for sig,handler in previous.items():
            signal.signal(sig,handler)
        os.umask(old)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archive',type=Path,required=True)
    parser.add_argument('--desktop-json',type=Path,required=True)
    parser.add_argument('--control-json',type=Path,required=True)
    parser.add_argument('--source-json',type=Path,required=True)
    parser.add_argument('--host-netns-inode',type=int,required=True)
    parser.add_argument('--capture-dir',type=Path)
    parser.add_argument('--renderer',choices=('egui','gpui'),default='egui')
    parser.add_argument('--workload',choices=('tones','speech','speech-continuous','speech-covered','tones-overlap','tones-control','tones-sender-diagnostic','tones-sender-focused'),default='tones')
    args=parser.parse_args()
    try:
        run(args.archive,args.desktop_json,args.control_json,args.source_json,args.host_netns_inode,args.capture_dir,args.renderer,args.workload)
    except LabError as err:
        print(str(err),flush=True)
        return 1
    except (OSError,ValueError,TypeError,KeyError,subprocess.SubprocessError) as err:
        # Never print the exception text/arguments, private filesystem paths, OCR,
        # tokens or environment. Fixed source labels and integer lines locate failures.
        allow={'run_native_gui_mix_lab.py','run_native_gui_voice_lab.py','run_two_peer_media_lab.py','run_sfu_loopback_lab.py','gui_tone_transfer_control.py'}
        where=[Path(t.filename).stem+':'+str(t.lineno) for t in traceback.extract_tb(err.__traceback__) if Path(t.filename).name in allow]
        kind=type(err).__name__ if type(err) in (OSError,ValueError,TypeError,KeyError,FileNotFoundError,PermissionError,BrokenPipeError,subprocess.CalledProcessError,subprocess.TimeoutExpired) else 'Other'
        print('FAIL_GUI_PRIVATE_RUNTIME '+kind+' '+','.join(where[-4:]),flush=True)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
