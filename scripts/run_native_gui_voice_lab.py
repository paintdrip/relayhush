#!/usr/bin/env python3
"""Two actual native voice clients (ordinary GPUI or explicit legacy), private fixture only."""
from __future__ import annotations

import argparse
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

import gui_lab_footprint as footprint
import gui_sfu_pair_gate as pair_gate
import run_sfu_loopback_lab as sfu
import run_two_peer_media_lab as lab
from run_sfu_loopback_lab import LabError


def loss_window_stats(pcm):
    # After an abrupt *transport* loss, unlike pressing Mute, the receiving
    # device may already hold decoded samples. Accept no unexplained tail:
    # take one contiguous six second window per client, never retry until quiet.
    if (set(pcm) != {'a','b'} or
            any(len(data) != 6 * 2 * lab.SAMPLE_RATE for data in pcm.values())):
        raise LabError('FAIL_GUI_LOSS_WINDOW_LENGTH')
    return {role:lab.audio_cell_metrics(pcm[role], *freqs)
            for role,freqs in {'a':(700,400),'b':(400,700)}.items()}


def loss_window_is_quiet(stats):
    # At most the first two full seconds may contain drained samples.
    # BOTH roles must be quiet for every last cell; a recurrence fails.
    return (set(stats)=={'a','b'} and all(len(cells)==6 and
            all(lab.silent_cell(cell) for cell in cells[2:]) for cells in stats.values()))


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


def api(method, path, body=None, token=None, expected=200, *, allow_missing_route=False):
    if allow_missing_route and not (method=='GET' and token and re.fullmatch(r'/api/spaces/[1-9][0-9]*/call/route',path)):
        raise LabError('FAIL_GUI_OPTIONAL_STATUS_OUTSIDE_OWN_ROUTE')
    con = http.client.HTTPConnection('127.0.0.1', 8080, timeout=3.0)
    headers = {'Content-Type': 'application/json'}
    if token is not None:
        headers['Authorization'] = 'Bearer ' + token
    try:
        con.request(method, path, json.dumps(body) if body is not None else None, headers)
        res = con.getresponse()
        if allow_missing_route and res.status==403:
            return None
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
    # Deliberately do not create any call lease or token here. GUI must do that.
    return {'a': a, 'b': b}, f"/api/spaces/{voice['id']}/call"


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


def settings_voice_choice(points,width,height):
    # The real native dialog is a centered split view, not a row of tabs.
    # Require the unique ordered Account / Voice / Screen rail, never another
    # participant or "Voice" label in the underlying chat or content panel.
    if not (760<=width<=1600 and 520<=height<=1000):return None
    left=(width-min(width-48,920))/2
    top=(height-min(height-44,680))/2
    def in_rail(label):
        return list(dict.fromkeys((x,y) for x,y in points.get(label,[])
                             if left-8<=x<left+192 and top+32<y<top+210))
    candidates=set()
    for ax,ay in in_rail('Account'):
        for vx,vy in in_rail('Voice'):
            for sx,sy in in_rail('Screen'):
                if (26<=vy-ay<=52 and 26<=sy-vy<=52
                    and max(ax,vx,sx)-min(ax,vx,sx)<=64):
                    candidates.add((vx,vy))
    return next(iter(candidates)) if len(candidates)==1 else None


def private_field_point(captions,placeholders):
    # 1180x760 owned sign-in window, login tab already selected. Never type
    # based on a guessed coordinate, a footer privacy note or a server field.
    if len(captions)!=1 or len(placeholders)!=1:return None
    cx,cy=captions[0]; px,py=placeholders[0]
    return (px,py) if (375<=cx<=665 and 337<=cy<=412 and 386<=px<694
                        and 12<=py-cy<=44 and -20<=px-cx<=170) else None


def private_submit_point(field,buttons):
    if field is None or len(buttons)!=1:return None
    _,fy=field; x,y=buttons[0]
    return (x,y) if 389<=x<=792 and 23<=y-fy<=92 else None


def device_list_rect(headers,width,height):
    # Two independent, visible ordered controls are stronger than a single
    # heading. Both must belong to the same device column and reviewed viewport.
    if len(headers.get('in',[])) != 1 or len(headers.get('out',[])) != 1:
        return None
    (ix,iy), (ox,oy)=headers['in'][0],headers['out'][0]
    if (not 0<=ix<width or not 0<=ox<width or abs(ix-ox)>90 or
            not 50<=iy<oy<height-30 or not 40<=oy-iy<=400):return None
    x=max(0,min(ix,ox)-108);y=max(0,iy-46)
    return (x,y,min(600,width-x),min(560,height-y-30))


def named_device_in_section(points, headers, role, rect):
    """Only a visible row below its own section label may authorize selection."""
    x,y,w,h=rect
    valid=[p for p in headers[role] if x<=p[0]<x+w and y<=p[1]<y+h]
    if len(valid)!=1:return []
    floor=valid[0][1]+5
    ceilings=[p[1] for p in headers['out'] if x<=p[0]<x+w and floor<p[1]<y+h] if role=='in' else []
    ceiling=min(ceilings+[y+h])
    return list(dict.fromkeys(p for p in points if x<=p[0]<x+w and floor<p[1]<ceiling))


def distinct_renewed_leases(before,after):
    if set(before)!=set(after) or not before:return False
    old,new=set(before.values()),set(after.values())
    return bool(all(isinstance(x,str) and x for x in old|new) and
                len(old)==len(before) and len(new)==len(after) and not old.intersection(new))


def expected_virtual_defaults(mode):
    if mode=='named':return ('alt','altfeed')
    if mode=='system-default':return ('mic','out')
    raise LabError('FAIL_GUI_UNKNOWN_DEVICE_POLICY')


def choose_owned_fixture_defaults(env,mode):
    # start_pulse already creates the two private UNIX servers and validates
    # their entire endpoint sets. Configure only that server before either
    # desktop launches, never a global host device, and verify both outcomes.
    if not env.get('PULSE_SERVER','').startswith('unix:/tmp/rhgui-'):
        raise LabError('FAIL_GUI_UNEXPECTED_PULSE_SOCKET')
    source,sink=expected_virtual_defaults(mode)
    for kind,expected in [('source',source),('sink',sink)]:
        if mode=='system-default':
            subprocess.run(['/usr/bin/pactl','set-default-'+kind,expected],env=env,check=True,
                           stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=3)
        reply=subprocess.run(['/usr/bin/pactl','get-default-'+kind],env=env,capture_output=True,check=True,timeout=3)
        if reply.stdout.decode('ascii').strip()!=expected:
            raise LabError('FAIL_GUI_DEFAULT_ROUTE_MISMATCH')
def verify_gui_endpoint_names(env):
    # start_pulse already proves that the only devices are our private fixtures.
    for plural,name,want in [('sources','mic','Juniper'),('sinks','out','Cobalt')]:
        reply=subprocess.run(['/usr/bin/pactl','-f','json','list',plural],env=env,
                             check=True,capture_output=True,timeout=3)
        rows=[r for r in json.loads(reply.stdout) if r.get('name')==name]
        if len(rows)!=1 or rows[0].get('description')!=want:
            raise LabError('FAIL_GUI_PRIVATE_NAMED_ENDPOINT')
    for action, expected in [('get-default-sink','altfeed'),('get-default-source','alt')]:
        result=subprocess.run(['/usr/bin/pactl',action],env=env,check=True,capture_output=True,timeout=3,text=True)
        if result.stdout.strip()!=expected:raise LabError('FAIL_GUI_DECOY_DEFAULT_ENDPOINT')
    print('GUI_PRIVATE_FIXTURE_DISPLAY_NAMES_CONFIRMED_NONDEFAULT_TARGETS',flush=True)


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
        if role not in ('a','b','c'):raise LabError('FAIL_GUI_UNKNOWN_PRIVATE_DISPLAY')
        num = {'a':91,'b':92,'c':93}[role]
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
        # Store a bounded allowlisted source file + line or fixed crash class only.
        # Never retain raw post-login messages, credentials, addresses, or user content.
        self.crash_site='UNCLASSIFIED'
        startup = bytearray()
        retaining = threading.Event()
        retaining.set()
        from headset_receipts import ReceiptReader
        headset_receipts=ReceiptReader()
        def drain():
            # No disk log; store at most 64 KiB before the first window only.
            # Continue draining/discarding after login, so no later data retained.
            try:
                while True:
                    data = os.read(self.proc.stderr.fileno(),4096)
                    if not data:
                        return
                    for flag in headset_receipts.feed(data):
                        print(f'GPUI_NATIVE_HEADSET_{self.role.upper()} flags={flag}',flush=True)
                    if b'Duplicate a11y node id' in data:
                        self.crash_site='DUPLICATE_ACCESSIBILITY_ID'
                        continue
                    for pattern,code in ((rb'(?:gpui_shell/(?:input|mod|surface)|gpui_platform_linux[^: ]*/src/linux/(?:x11/)?(?:client|window)|gpui[^: ]*/src/(?:app|window))/?.*?\.rs:(\d+):\d+', 'OWN_OR_GPUI'),
                                         (rb'(?:fatal runtime error|thread .*?panicked)', 'NATIVE_PANIC')):
                        match=re.search(pattern,data)
                        if match:
                            self.crash_site=code+('_LINE_'+match.group(1).decode('ascii') if match.lastindex else '')
                            break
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
        print('GUI_' + role.upper() + '_OWN_NATIVE_WINDOW_VISIBLE',flush=True)
        self.command('xdotool', 'windowmove', self.window, '0', '0')
        self.command('xdotool', 'windowsize', self.window, '1180', '760')
        self.command('xdotool', 'windowfocus', self.window)
        time.sleep(1)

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
        self.click_label('EN','EXPLICIT_EN_SWITCH_NOT_VISIBLE',topmost=True)
        self.locate('Updates','EN_UPDATES_SYSTEM_LABEL_NOT_VISIBLE')
        print('GUI_'+self.role.upper()+'_EXPLICIT_EN_AND_ENGLISH_UPDATES_VISIBLE',flush=True)
        # Follow the actual visible native controls. Do not send a bearer
        # unless both the login-mode label and masked token field exist inside
        # the owned window. No fixture cookie, data file or direct API login.
        if self.command('xdotool','getwindowpid',self.window) != str(self.proc.pid):
            raise LabError('FAIL_GUI_LOGIN_NOT_OWN_WINDOW')
        if self.dimensions() != (1180,760):
            raise LabError('FAIL_GUI_LOGIN_CALIBRATED_GEOMETRY')
        # Exact initial UI was independently observed at 1180×760 in native
        # run 52291951442. Bounded crops must find the real tab, caption,
        # empty masked-field placeholder and (after typing) submit action.
        def one(rect,label):
            for mode,psm in ((True,11),(False,11),(True,6),(False,6),(False,7)):
                hits=self.crop_read(rect,label,mode,psm)
                if len(hits)==1:return hits
            return []
        tabs=one((500,228,108,52),'Sign in')
        if not tabs:raise LabError('FAIL_GUI_LOGIN_SIGN_IN_TAB_NOT_VISIBLE')
        self.click_xy(*tabs[0])
        captions=one((379,346,258,54),'Session token')
        placeholders=one((388,387,386,45),'Paste your private token')
        field=private_field_point(captions,placeholders)
        if field is None or self.command('xdotool','getwindowpid',self.window)!=str(self.proc.pid):
            raise LabError('FAIL_GUI_LOGIN_PRIVATE_FIELD_NOT_OBSERVED')
        self.click_xy(*field)
        self.command('xdotool','type','--clearmodifiers','--file','-',text_input=account['token'])
        # The blank-token CTA is intentionally disabled. Inspect its actual
        # enabled label now; if it is absent, do not submit or retry elsewhere.
        submit=private_submit_point(field,one((394,426,391,69),'Connect securely'))
        if submit is None:raise LabError('FAIL_GUI_LOGIN_CONNECT_ACTION_NOT_VISIBLE')
        self.click_xy(*submit)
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
        self.join_selected_room(account,call)

    def join_selected_room(self,account,call):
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
        width,height=self.dimensions()
        point=None
        rail=((width-min(width-48,920))//2-8,(height-min(height-44,680))//2+34,209,196)
        for invert,psm in ((False,11),(True,11),(False,6),(True,6)):
            points={key:self.crop_read(rail,key,invert,psm) for key in ('Account','Voice','Screen')}
            point=settings_voice_choice(points,width,height)
            if point is not None:break
        if point is None:
            raise LabError('FAIL_GUI_'+self.role.upper()+'_VOICE_SETTINGS_COLUMN_NOT_UNAMBIGUOUS')
        self.click_xy(*point)
        rect=None
        for invert in (True,False,True,False):
            rows=self.words(invert=invert)
            headings={k:label_boxes(rows,name) for k,name in [('in','Input device'),('out','Output device')]}
            rect=device_list_rect(headings,width,height)
            if rect is not None:break
            time.sleep(.15)
        if rect is None:
            heading=self.locate('Voice & devices','VOICE_SETTINGS_HEADING_AND_SECTIONS_NOT_VISIBLE',topmost=True)
            x=max(0,heading[0]-155);y=max(0,heading[1]-8)
            rect=(x,y,min(600,width-x),min(560,height-y-30))
        x,y=rect[:2]
        for label,stage in [('Juniper','EXPLICIT_VIRTUAL_MIC_NOT_VISIBLE'),
                            ('Cobalt','EXPLICIT_VIRTUAL_OUTPUT_NOT_VISIBLE')]:
            found=None
            for i in range(13):
                rows=self.words(invert=i%2==0)
                headers={k:label_boxes(rows,name) for k,name in [('in','Input device'),('out','Output device')]}
                kind='in' if label=='Juniper' else 'out'
                choices=named_device_in_section(label_boxes(rows,label),headers,kind,rect)
                if i in (0,5,12):
                    # Only allowlisted fixed laboratory labels/coordinates; never log raw OCR.
                    print('GUI_'+self.role.upper()+'_DEVICE_SCOPE '+str({'rect':rect,'headers':headers,
                          'expected_'+kind:label_boxes(rows,label),'accepted':choices}),flush=True)
                # Both the default alias and a monitor can include a device name.
                # A clean standalone button starts along the native device-button column;
                # crop the left side to exclude unrelated outer panes. The remote waveform
                # is independently measured after the click; an OCR hit is not acceptance.
                if len(choices)==1:
                    found=choices[0];break
                section_height=rect[3]
                for mode in (False,True):
                    scoped_headers=dict(headers)
                    for key,name in [('in','Input device'),('out','Output device')]:
                        if not scoped_headers[key]:scoped_headers[key]=self.crop_read(rect,name,mode,11)
                    candidates=named_device_in_section(self.crop_read(rect,label,mode,11),scoped_headers,kind,rect)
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
                raise LabError('FAIL_GUI_'+self.role.upper()+'_'+stage+'_IN_NAMED_SECTION')
            self.click_xy(*found)
        print('GUI_' + self.role.upper() + '_EXPLICIT_MIC_AND_OUT_CLICKED',flush=True)
        # The documented normal keyboard dismissal is stable even when the
        # tiny header button is not legible to OCR. Both exact section tabs
        # were observed above; now require them to disappear and the existing
        # call dock to remain, rather than trusting a blind click.
        self.command('xdotool','windowfocus',self.window)
        self.command('xdotool','key','Escape')
        for _ in range(5):
            rows=self.words()
            rail_hits={name:label_boxes(rows,name) for name in ('Account','Voice','Screen')}
            if settings_voice_choice(rail_hits,width,height) is None and not label_boxes(rows,'Voice & devices'):
                break
            time.sleep(.2)
        else:
            raise LabError('FAIL_GUI_SETTINGS_SURFACE_DID_NOT_CLOSE')
        self.locate('SFU voice','CLOSE_DID_NOT_RETURN_TO_EXISTING_CALL',min_y=self.bottom())
        print('GUI_'+self.role.upper()+'_CLOSED_AUDIO_SETTINGS_RETURNED_TO_ACTIVE_CALL',flush=True)

    def verify_named_capture(self, expected, *, timeout=5):
        deadline=time.monotonic()+timeout
        while time.monotonic()<deadline:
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
    snapshots={}
    for role,account in accounts.items():
        route = api('GET',call+'/route',token=account['token'])
        snapshots[role]=route['lease']
        if route['route'] != 'sfu' or {m['user_id'] for m in route['members']} != want:
            raise LabError('FAIL_GUI_CONTROL_CALL_MEMBERS')
    if not all(isinstance(s,str) and s for s in snapshots.values()) or len(set(snapshots.values()))!=len(accounts):
        raise LabError('FAIL_GUI_DISTINCT_ACTIVE_LEASES')
    print('GUI_CONTROL_REAL_SFU_LEASES_BOTH_PARTICIPANTS',flush=True)
    return snapshots


def wait_revoked(call,accounts):
    deadline=time.monotonic()+15
    while time.monotonic()<deadline:
        if all(api('GET',call+'/route',token=a['token'],allow_missing_route=True) is None for a in accounts.values()):return
        time.sleep(.2)
    raise LabError('FAIL_GUI_CONTROL_LEAVE_NOT_OBSERVED')



def showcase_sensitive(text):
    return bool(re.search(r'(?i)https?://|127\.0\.0\.1|Bearer|eyJ[a-z0-9._-]{12,}|[A-Za-z0-9_-]{32,}',text))


def capture_connected_showcase(gui, dest, desktop_json, other_member):
    """Only real owned native fixture pixels after positive duplex evidence.

    The caller invokes this after the second independent receive check and
    before mute/loss; it never creates consent, logs OCR or exports media.
    """
    from release_archive_guard import check_png
    if (dest != desktop_json.resolve().parent/'gpui-voice-showcase' or dest.exists()
            or gui.role!='a' or gui.proc.poll() is not None
            or gui.command('xdotool','getwindowpid',gui.window)!=str(gui.proc.pid)):
        raise LabError('FAIL_GPUI_SHOWCASE_SCOPE')
    gui.node('Lobby');gui.node('Выключить микрофон');gui.node('Завершить звонок')
    gui.node('На связи с голосовым каналом',role_type='heading')
    gui.press('Участники и громкость')
    gui.node('Настроить громкость: Jules (#'+str(other_member)+')')

    width,height=gui.dimensions()
    if (width,height)!=(1180,760) or width*height>2200000:
        raise LabError('FAIL_GPUI_SHOWCASE_GEOMETRY')
    # Only invented Morgan/Jules and the private Lobby. No clipboard,
    # sign-in or invitation dialog pixels are permitted.
    observed=' '.join(row.get('text','') for row in gui.words())
    if showcase_sensitive(observed):
        raise LabError('FAIL_GPUI_SHOWCASE_POSSIBLE_SECRET')
    gui.node('Выключить микрофон');gui.node('Завершить звонок')
    raw=gui.root/'private-connected-frame.png'
    try:
        # Own window only, no root/desktop screenshot or foreign display.
        gui.command('import','-window',gui.window,str(raw))
        if gui.command('identify','-format','%wx%h',str(raw))!=f'{width}x{height}':
            raise LabError('FAIL_GPUI_SHOWCASE_FRAME_SIZE')
        count=gui.command('identify','-format','%k',str(raw))
        if not count.isdigit() or int(count)<24:
            raise LabError('FAIL_GPUI_SHOWCASE_NOT_PAINTED')
        # Inspect the exact captured pixels again; never log OCR text.
        captured=gui.command('tesseract',str(raw),'stdout','--psm','11')
        if showcase_sensitive(captured) or not re.search(r'(?i)Jules',captured):
            raise LabError('FAIL_GPUI_SHOWCASE_CAPTURE_CONTENT_NOT_CONFIRMED')
        # Strip container metadata only; PNG24 is a lossless RGB raster,
        # no resize/crop, generated visuals, editing or compositing.
        clean=gui.root/'private-connected-raster.png'
        try:
            gui.command('convert',str(raw),'-strip','-define','png:exclude-chunks=all','PNG24:'+str(clean))
            gui.command('compare','-metric','AE',str(raw),str(clean),'null:')
            data=clean.read_bytes();check_png(data,'voice-connected.png')
            if gui.command('identify','-format','%wx%h',str(clean))!=f'{width}x{height}':
                raise LabError('FAIL_GPUI_SHOWCASE_RECODE_SIZE')
            gui.node('Выключить микрофон');gui.node('Завершить звонок')
            dest.mkdir(mode=0o700)
            with (dest/'voice-connected.png').open('xb') as f:f.write(data)
            print('GPUI_VOICE_SHOWCASE_REAL_OWNED_DUPLEX_WINDOW_PASS width=1180 height=760 sha256='+hashlib.sha256(data).hexdigest(),flush=True)
        finally:clean.unlink(missing_ok=True)
    finally:raw.unlink(missing_ok=True)


def run(archive, desktop_json, control_json, host_inode, device_policy='named', renderer='egui', showcase_dir=None):
    expected_virtual_defaults(device_policy)
    if showcase_dir is not None and (renderer!='gpui' or device_policy!='system-default' or
            showcase_dir!=desktop_json.resolve().parent/'gpui-voice-showcase' or showcase_dir.exists()):
        raise LabError('FAIL_GPUI_SHOWCASE_SCOPE')
    sfu.require_isolation(host_inode,'testnet')
    if renderer=='gpui':
        from gpui_fixture_controls import GpuiGui,start_private_accessibility
        start_private_accessibility()
        controls=GpuiGui
    elif renderer=='egui': controls=Gui
    else: raise LabError('FAIL_GUI_UNKNOWN_RENDERER')
    desktop = exact_binary(desktop_json,'relayhush-desktop')
    control = exact_binary(control_json,'relayhush-server')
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
                if check.returncode != 0 or b'native voice compiled: true' not in check.stdout or (renderer=='gpui' and b'GPUI workbench compiled: true' not in check.stdout):
                    raise LabError('FAIL_GUI_VOICE_BUILD')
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
                accounts, call = setup_members()
                print('GUI_PRIVATE_FIXTURES_REGISTERED_NO_CALLS_MINTED',flush=True)
                envs = {role:lab.start_pulse(root,role,processes,gui_names=True) for role in ('a','b')}
                for env in envs.values():
                    verify_gui_endpoint_names(env)
                    choose_owned_fixture_defaults(env,device_policy)
                print('GUI_DEVICE_POLICY_VERIFIED '+device_policy,flush=True)
                print('GUI_PRIVATE_TONE_INPUTS_START',flush=True)
                lab.tone(root,'a',envs['a'],processes,400,seconds=560)
                lab.tone(root,'b',envs['b'],processes,700,seconds=560)
                a = controls('a',desktop,root,envs['a'],processes)
                b = controls('b',desktop,root,envs['b'],processes)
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
                print('GUI_FOOTPRINT_SIGNED_IN_IDLE '+json.dumps(footprint.phase(clients),sort_keys=True),flush=True)
                for role,gui in [('a',a),('b',b)]:
                    gui.join_call(accounts[role],call)
                first_leases=verify_call_members(call,accounts)
                if device_policy=='named':
                    for gui in (a,b):gui.select_input_output()
                a.verify_named_capture(False); b.verify_named_capture(False)
                quiet = lab.capture(root,envs,processes)
                pair_gate.verify('START_MUTED',quiet)
                print('GUI_INITIAL_MUTE_NEGATIVE_CONTROL_VERIFIED',flush=True)
                a.unmute(); b.unmute()
                time.sleep(3)
                pcm = lab.capture(root,envs,processes)
                pair_gate.verify('BOTH_LIVE',pcm)
                print('GUI_REAL_DUPLEX_REMOTE_VIRTUAL_TONES_VERIFIED',flush=True)
                # No OCR/screenshots/clicks during this window. Independently
                # re-check both remote frequencies after it, not just before.
                measured=footprint.phase(clients)
                pcm = lab.capture(root,envs,processes)
                pair_gate.verify('AFTER_IDLE_DUPLEX',pcm)
                print('GUI_FOOTPRINT_DUPLEX_CONFIRMED '+json.dumps(measured,sort_keys=True),flush=True)
                if renderer=='gpui':
                    for gui in (a,b):
                        gui.node('На связи с голосовым каналом',role_type='heading')
                    print('GPUI_VOICE_ROOM_ACTIVE_STATE_VISIBLE_BOTH',flush=True)
                if showcase_dir is not None:
                    try:
                        capture_connected_showcase(a,showcase_dir,desktop_json,accounts['b']['user_id'])
                    except (LabError,ValueError,OSError,subprocess.SubprocessError) as err:
                        # Keep all original voice/rejoin checks running. A separate
                        # artifact step will fail if the requested raster is absent.
                        if showcase_dir.is_dir() and not showcase_dir.is_symlink():
                            (showcase_dir/'voice-connected.png').unlink(missing_ok=True)
                            showcase_dir.rmdir()
                        print('GPUI_VOICE_SHOWCASE_BLOCKED '+type(err).__name__,flush=True)
                    finally:
                        # Return to the exact original room if the capture opened
                        # the participants pane; never click an ambiguous view.
                        try:
                            a.node('Назад',timeout=1)
                        except LabError:
                            pass
                        else:
                            a.press('Назад')
                        a.node('На связи с голосовым каналом',role_type='heading')
                a.mute()
                time.sleep(3)
                pcm = lab.capture(root,envs,processes)
                pair_gate.verify('A_MIC_OFF',pcm)
                print('GUI_REAL_MUTE_REMOTE_AUDIO_STOP_VERIFIED',flush=True)
                # Real transport loss with the original authenticated GUI PIDs alive:
                # kill only the specific isolated vendor child we created, never an
                # arbitrary PID/service/host listener. Control plane remains running.
                loss_started=time.monotonic()
                sfu.terminate_group(server_proc)
                processes.remove(server_proc)  # never target an exited/reused process group again
                if server_proc.poll() is None or ctrl.poll() is not None:
                    raise LabError('FAIL_GUI_OWN_SFU_STOP_OR_CONTROL_LOSS')
                deadline=loss_started+35
                for gui in (a,b):gui.verify_named_capture(False,timeout=max(0,deadline-time.monotonic()))
                closed_at=time.monotonic()
                if closed_at>deadline:
                    raise LabError('FAIL_GUI_LOSS_CAPTURE_CLOSE_DEADLINE')
                window=lab.capture(root,envs,processes,seconds=6)
                sampled=time.monotonic()
                stats=loss_window_stats(window)
                print('GUI_LOSS_OBSERVATION '+json.dumps({'named_mics_closed_s':round(closed_at-loss_started,3),
                      'monitor_elapsed_s':round(sampled-closed_at,3),'one_second_cells':{
                      role:[{k:round(v,1) for k,v in cell.items()} for cell in cells]
                      for role,cells in stats.items()}},sort_keys=True),flush=True)
                if sampled-closed_at>8 or not loss_window_is_quiet(stats):
                    raise LabError('FAIL_GUI_REAL_TRANSPORT_LOSS_SILENCE_DEADLINE')
                # If consent/lease still exists user deliberately leaves the failed
                # call. Do not promise transparent reconnection or resurrect it.
                for role,gui in [('a',a),('b',b)]:
                    if api('GET',call+'/route',token=accounts[role]['token'],allow_missing_route=True) is not None:
                        gui.leave()
                wait_revoked(call,accounts)
                print('GUI_REAL_TRANSPORT_LOSS_BOTH_SILENT_AUTHENTICATED_CLIENTS_ALIVE',flush=True)
                server_proc=lab.spawn(processes,sfu.server_command(server,config,keys,ports,'testnet'),
                                      sfu.build_env(root),root)
                sfu.wait_ready(server_proc,ports.signal)
                for role,gui in [('a',a),('b',b)]:
                    gui.join_selected_room(accounts[role],call)
                later=verify_call_members(call,accounts)
                if not distinct_renewed_leases(first_leases,later):
                    raise LabError('FAIL_GUI_STALE_OR_REUSED_REJOIN_LEASE')
                # No capture is reopened or remembered automatically. Device
                # selection in the fresh native session may reset, so choose the
                # two same known non-default devices with explicit user actions.
                for gui in (a,b):
                    gui.verify_named_capture(False)
                    if device_policy=='named':gui.select_input_output()
                    gui.verify_named_capture(False)
                quiet=lab.capture(root,envs,processes)
                pair_gate.verify('REJOIN_MUTED',quiet)
                a.unmute();b.unmute()
                time.sleep(2)
                pcm=lab.capture(root,envs,processes)
                pair_gate.verify('REJOIN_DUPLEX',pcm)
                print('GUI_REAL_REJOIN_NEW_LEASES_NEW_CONSENT_RECIPROCAL_AUDIO_SAME_CLIENTS',flush=True)
                a.leave();b.leave()
                wait_revoked(call,accounts)
                print('GUI_REAL_LEAVE_LEASES_REVOKED',flush=True)
            finally:
                for sig in previous:
                    signal.signal(sig,signal.SIG_IGN)
                for process in reversed(processes):
                    sfu.terminate_group(process)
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
    parser.add_argument('--host-netns-inode',type=int,required=True)
    parser.add_argument('--device-policy',choices=('named','system-default'),required=True)
    parser.add_argument('--renderer',choices=('egui','gpui'),default='egui')
    parser.add_argument('--showcase-dir',type=Path)
    args=parser.parse_args()
    try:
        run(args.archive,args.desktop_json,args.control_json,args.host_netns_inode,args.device_policy,args.renderer,args.showcase_dir)
    except LabError as err:
        print(str(err),flush=True)
        return 1
    except (OSError,ValueError,TypeError,KeyError,subprocess.SubprocessError) as err:
        # Never print the exception text/arguments, private filesystem paths, OCR,
        # tokens or environment. Fixed source labels and integer lines locate failures.
        allow={'run_native_gui_voice_lab.py','run_two_peer_media_lab.py','run_sfu_loopback_lab.py'}
        where=[Path(t.filename).stem+':'+str(t.lineno) for t in traceback.extract_tb(err.__traceback__) if Path(t.filename).name in allow]
        kind=type(err).__name__ if type(err) in (OSError,ValueError,TypeError,KeyError,FileNotFoundError,PermissionError,subprocess.CalledProcessError,subprocess.TimeoutExpired) else 'Other'
        print('FAIL_GUI_PRIVATE_RUNTIME '+kind+' '+','.join(where[-4:]),flush=True)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
