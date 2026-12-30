#!/usr/bin/env python3
"""Capture the real text desktop, synthetic identities only, in a disposable X11 session."""
from pathlib import Path
import argparse
import csv
import io
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import threading
import json
import os
import subprocess
import tempfile
import time
from urllib.request import build_opener, ProxyHandler, Request
from urllib.error import URLError


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--desktop', required=True, type=Path)
    p.add_argument('--server', required=True, type=Path)
    p.add_argument('--output', required=True, type=Path)
    args = p.parse_args()
    desktop, server, output = (x.resolve() for x in (args.desktop, args.server, args.output))
    output.mkdir(parents=True, exist_ok=True)
    assert 'native voice compiled: false' in subprocess.check_output([desktop, '--self-check'], text=True)
    opener = build_opener(ProxyHandler({}))

    def api(path, body=None, token=None):
        data = None if body is None else json.dumps(body).encode()
        headers = {'Content-Type': 'application/json'}
        if token:
            headers['Authorization'] = f'Bearer {token}'
        with opener.open(Request('http://127.0.0.1:8080' + path, data=data, headers=headers), timeout=3) as response:
            return json.load(response)

    with tempfile.TemporaryDirectory(prefix='relayhush-ux-') as tmp:
        profile = Path(tmp)
        env = {k:v for k,v in os.environ.items() if not k.startswith('RELAYHUSH_')}
        env.update(XDG_DATA_HOME=str(profile/'data'), XDG_CONFIG_HOME=str(profile/'config'),
                   RELAYHUSH_BIND='127.0.0.1:8081', RELAYHUSH_DB=str(profile/'test.sqlite'),
                   LIBGL_ALWAYS_SOFTWARE='1', WINIT_X11_SCALE_FACTOR='1', XDG_RUNTIME_DIR=str(profile/'runtime'))
        (profile/'runtime').mkdir(mode=0o700)
        env.pop('WAYLAND_DISPLAY', None)
        server_process = subprocess.Popen([server], cwd=tmp, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        gui = None
        delay_path = None
        delayed = threading.Event()
        class FixtureProxy(BaseHTTPRequestHandler):
            def relay(self):
                if self.command == 'GET' and self.path.split('?')[0] == delay_path and not delayed.is_set():
                    delayed.set()
                    time.sleep(3.0)
                length = int(self.headers.get('Content-Length', 0))
                conn = http.client.HTTPConnection('127.0.0.1', 8081, timeout=5)
                try:
                    conn.request(self.command, self.path, self.rfile.read(length) if length else None,
                                 {k:v for k,v in self.headers.items() if k.lower() in ('authorization','content-type')})
                    response = conn.getresponse(); data = response.read()
                    self.send_response(response.status)
                    self.send_header('Content-Type', response.getheader('Content-Type', 'application/json'))
                    self.send_header('Content-Length', str(len(data))); self.end_headers(); self.wfile.write(data)
                except (ConnectionError, TimeoutError, OSError):
                    self.send_error(503)
                finally:
                    conn.close()
            do_GET = do_POST = do_DELETE = do_PATCH = do_PUT = relay
            def log_message(self, *_):
                pass
        proxy = ThreadingHTTPServer(('127.0.0.1',8080),FixtureProxy)
        worker = threading.Thread(target=proxy.serve_forever,daemon=True); worker.start()
        try:
            for i in range(60):
                try:
                    assert api('/health')['status'] == 'ok'
                    break
                except (URLError, TimeoutError, ConnectionError):
                    if server_process.poll() is not None or i == 59:
                        raise
                    time.sleep(.25)
            people = [api('/api/register', {'name': name}) for name in ['Morgan', 'Jules', 'Riley']]
            morgan, jules, riley = people
            token = morgan['token']
            group = api('/api/spaces', {'name':'Night Crew'}, token)['id']
            base = f'/api/spaces/{group}'
            for person in people[1:]:
                invite = api(base+'/invite', {}, token)['code']
                api('/api/join', {'code':invite}, person['token'])
                api('/api/friends/request', {'user_id':person['user_id']}, token)
                api('/api/friends/respond', {'user_id':morgan['user_id'], 'accept':True}, person['token'])
                api('/api/dms/'+str(person['user_id']), {}, token)
            channels = {}
            for name, kind in [('general','text'),('game-plan','text'),('voice lobby','voice'),('raid night','voice')]:
                channels[name] = api(base+'/channels', {'name':name,'kind':kind}, token)['id']
            chat = f"/api/spaces/{channels['general']}/messages"
            for person, text in [(morgan,'Welcome to Night Crew! Let’s play co-op tonight.'),(jules,'Sounds good. I have the map ready.'),(riley,'I’ll join the voice lobby at 20:30.'),(morgan,'Use game-plan for loadouts and notes.')]:
                api(chat, {'text':text}, person['token'])

            def command(*parts):
                return subprocess.check_output(parts, text=True, timeout=15, env=env).strip()

            def locate_window():
                for _ in range(40):
                    try:
                        ids=command('xdotool','search','--onlyvisible','--name','^Relayhush$').splitlines()
                        for wid in reversed(ids):
                            if int(command('xdotool','getwindowpid',wid)) == gui.pid:
                                return wid
                    except subprocess.CalledProcessError:
                        pass
                    if gui.poll() is not None:
                        raise RuntimeError('Native desktop process exited before sign-in: '+(profile/'gui-stderr.log').read_text(errors='replace')[-3500:])
                    time.sleep(.25)
                raise RuntimeError('Native X11 window not found')

            def start_gui(scale='1'):
                nonlocal gui, window
                env['WINIT_X11_SCALE_FACTOR']=scale
                with (profile/'gui-stderr.log').open('wb') as stderr:
                    gui=subprocess.Popen([desktop], cwd=tmp, env=env, stdout=subprocess.DEVNULL, stderr=stderr)
                window=locate_window()
                command('xdotool','windowmove',window,'0','0')
                command('xdotool','windowfocus',window)
                time.sleep(1)

            def capture(path):
                assert int(command('xdotool','getwindowpid',window)) == gui.pid
                subprocess.run(['import','-window',window,str(path)],check=True,timeout=10,env=env)

            scratch=profile/'ocr.png'
            enlarged=profile/'ocr-large.png'
            ocr_languages='rus+eng'
            def words(psm='11'):
                capture(scratch)
                # Native 14-point antialiased glyphs are too small for sparse OCR at 1x.
                level = float(command('convert',str(scratch),'-colorspace','gray','-format','%[fx:mean]','info:'))
                # Preserve dark letters on light screenshots; invert only the dark theme.
                cmd=['convert',str(scratch),'-resize','200%','-colorspace','gray']
                if level < 0.5:
                    cmd+=['-negate']
                command(*cmd,str(enlarged))
                result=command('tesseract',str(enlarged),'stdout','-l',ocr_languages,'--psm',psm,'tsv')
                return list(csv.DictReader(io.StringIO(result),delimiter='\t'))

            def find_text(word):
                for psm in ('11','6'):
                    for row in words(psm):
                        if row['text'].casefold().strip('#+:,.') == word.casefold():
                            return ((int(row['left'])+int(row['width'])//2)//2,
                                    (int(row['top'])+int(row['height'])//2)//2)
                return None

            def wait_text(word):
                for _ in range(12):
                    xy=find_text(word)
                    if xy:return xy
                    time.sleep(.25)
                raise RuntimeError(f'Native UI label not found: {word}')

            def click_text(word): click_xy(*wait_text(word))
            def assert_text(word): wait_text(word)

            def click_xy(x,y):
                assert int(command('xdotool','getwindowpid',window)) == gui.pid
                command('xdotool','mousemove','--window',window,str(x),str(y),'click','1')
                time.sleep(.65)

            def switch_english(scale=1.0):
                # Owned 1180x760 current clean capture 52271664858 measured EN x1137 y27.
                geometry=dict(line.split('=',1) for line in command('xdotool','getwindowgeometry','--shell',window).splitlines() if '=' in line)
                click_xy(int(geometry['WIDTH'])-round(43*scale),round(27*scale))

            def authenticate(scale=1.0):
                # Current clean sign-in capture 52271664858: RU y276, x554; EN may
                # have one fewer subtitle line. Use the overlapping selector area.
                command('xdotool','windowsize',window,str(round(1180*scale)),str(round(760*scale)))
                click_xy(round(548*scale),round(267*scale))
                label=find_text('SESSION')
                y=label[1]+round(30*scale) if label else round(415*scale)
                click_xy(round(500*scale),y)
                # Synthetic token is never logged. Return is the native form submission.
                result=subprocess.run(['xdotool','type','--clearmodifiers','--file','-'],input=token,text=True,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                if result.returncode:raise RuntimeError('Synthetic token entry failed')
                command('xdotool','key','Return')
                time.sleep(.7)
                if not find_text('Morgan'):
                    connect=find_text('Connect')
                    click_xy(*(connect if connect else (round(590*scale),round(466*scale))))
                assert_text('Morgan')

            def confirm_theme(path, light):
                capture(path)
                level=float(command('convert', str(path), '-colorspace','gray','-format','%[fx:mean]','info:'))
                if not (level > 0.62 if light else level < 0.40):
                    raise RuntimeError('Actual native palette mismatch at '+path.name)

            def restart_same_profile():
                nonlocal gui, window
                # Appearance writes are initiated in-app only after explicit user interaction.
                # This fixture deliberately performs no writes to the app's preferences file.
                time.sleep(2)
                if int(command('xdotool','getwindowpid',window)) != gui.pid:
                    raise RuntimeError('Refused to terminate a window not owned by the synthetic fixture')
                gui.terminate(); gui.wait(timeout=10); gui=None
                start_gui()
                command('xdotool','windowsize',window,'1180','760')
                time.sleep(.8)

            window=None
            start_gui()
            assert_text('Обновления')
            confirm_theme(output/'ux-first-launch-ru-dark.png',False)
            # The compact native EN language switch is the rightmost control in the actual 1180px login.
            switch_english()
            ocr_languages='eng'
            assert_text('Updates')
            capture(output/'ux-login-en.png')
            authenticate()
            capture(output/'ux-home-en.png')
            click_text('Night')
            delay_path = chat
            click_text('general')
            if not delayed.wait(1):
                raise RuntimeError('No real message request reached the local fixture')
            capture(output/'ux-chat-loading-en.png')
            assert_text('Welcome')
            delay_path = None
            capture(output/'ux-chat-en.png')
            # Native sign-in/window size is pinned above. Real capture ux-chat-en.png
            # places the text editor at (302, 585)..(1158, 641); verify server receipt below.
            editor=find_text('Write')
            click_xy(*(editor if editor else (440,632)))
            command('xdotool','type','--clearmodifiers','Native composer smoke')
            command('xdotool','key','Return')
            for _ in range(20):
                if any(m['text']=='Native composer smoke' for m in api(chat, token=token)):
                    break
                time.sleep(.25)
            else:
                raise RuntimeError('Native composer message did not reach isolated server')
            command('xdotool','windowsize',window,'760','520')
            time.sleep(.6)
            capture(output/'ux-compact-en.png')
            # The top-left native toggle geometry was verified in the prior 760×520 capture.
            click_xy(58,22)
            command('xdotool','mousemove','--window',window,'400','300')
            time.sleep(.5)
            capture(output/'ux-compact-collapsed-en.png')
            command('xdotool','windowsize',window,'1600','900')
            time.sleep(.5)
            capture(output/'ux-wide-en.png')
            click_xy(58,22)
            capture(output/'ux-wide-expanded-en.png')
            command('xdotool','windowsize',window,'1180','760')
            time.sleep(.5)
            click_text('Settings')
            command('xdotool','mousemove','--window',window,'300','100')
            time.sleep(.5)
            capture(output/'ux-settings-en.png')
            click_text('Light')
            assert_text('Profile')
            confirm_theme(output/'ux-settings-light-en.png',True)
            click_text('Reduce')
            capture(output/'ux-settings-reduced-motion-en.png')
            restart_same_profile()
            assert_text('Updates')
            confirm_theme(output/'ux-restarted-light-en.png',True)
            authenticate()
            click_text('Settings')
            ocr_languages='rus+eng'
            click_text('Русский')
            assert_text('Оформление')
            click_text('Тёмная')
            assert_text('Аватар')
            command('xdotool','mousemove','--window',window,'300','100')
            time.sleep(.6)
            confirm_theme(output/'ux-settings-ru.png',False)
            restart_same_profile()
            assert_text('Обновления')
            confirm_theme(output/'ux-restarted-dark-ru.png',False)
            print('NATIVE_APPEARANCE_PASS: pristine RU dark, explicit EN light survives process restart, reselected RU dark survives independent restart. Both actual settings palettes captured.')
            print('Actual text desktop sign-in, group/channel navigation, composer server round trip, compact layout and native settings captures produced; screenshots must be visually inspected.')
            # New independent native logical scale profile. Runtime DPI is set by winit.
            gui.terminate(); gui.wait(timeout=10); gui=None
            env['XDG_DATA_HOME']=str(profile/'dpi-data');env['XDG_CONFIG_HOME']=str(profile/'dpi-config')
            start_gui('1.25')
            command('xdotool','windowsize',window,'950','650')
            time.sleep(.7)
            capture(output/'ux-login-125pct.png')
            switch_english(1.25)
            ocr_languages='eng'
            authenticate(1.25)
            click_text('Night')
            click_text('general')
            assert_text('Welcome')
            command('xdotool','windowsize',window,'950','650')
            time.sleep(.8)
            capture(output/'ux-chat-125pct-dark.png')
            click_text('Settings')
            click_text('Light')
            time.sleep(.7)
            confirm_theme(output/'ux-settings-125pct-light.png',True)
            print('NATIVE_OUTLINE_COMPACT_PASS: actual signed-in chat and light settings captured at 125% logical scale; Linux virtual DPI, not Windows DPI acceptance.')
        finally:
            proxy.shutdown(); proxy.server_close(); worker.join(timeout=3)
            for process in [gui, server_process]:
                if process is not None and process.poll() is None:
                    process.terminate()
                    try:
                        process.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        process.kill(); process.wait(timeout=5)


if __name__ == '__main__':
    main()
