#!/usr/bin/env python3
"""Exercise the normal GPUI desktop against a temporary private loopback service, never real users."""
import contextlib
import hashlib
import json
import os
import re
import select
from pathlib import Path
import subprocess as sp
import sys
import tempfile
import time
from urllib.error import HTTPError
from urllib.request import build_opener, ProxyHandler, Request
import pyatspi
import gui_lab_footprint as footprint


def until(f, label, timeout=16):
    until_time = time.monotonic() + timeout
    while time.monotonic() < until_time:
        try:
            if result := f():
                return result
        except (RuntimeError, ValueError, OSError, sp.CalledProcessError):
            pass
        time.sleep(0.15)
    raise RuntimeError('Missing expected fixture state: ' + label)


def main():
    client, server, output = (Path(s).resolve() for s in sys.argv[1:])
    output.mkdir(parents=True, exist_ok=True)
    measure = os.environ.get('RELAYHUSH_TEXT_PAIR_FOOTPRINT') == '1'
    pins_only = os.environ.get('RELAYHUSH_LINUX_PINS_ONLY') == '1'
    if measure and pins_only:
        raise RuntimeError('independent pin diagnostic cannot stand in for measurement')
    if pins_only and any(output.iterdir()):
        raise RuntimeError('pin diagnostic requires a fresh output directory')
    def fingerprint(path):
        with path.open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()
    if measure or pins_only:
        if (os.environ.get('RELAYHUSH_PRIVATE_XVFB_SCREENSHOT') != '1' or
                not re.fullmatch(r':\d+(?:\.0)?', os.environ.get('DISPLAY','')) or
                os.environ.get('WAYLAND_DISPLAY')):
            raise RuntimeError('measurement or pin diagnostic requires its own private Xvfb session')
        original = {"desktop_sha256":fingerprint(client),"server_sha256":fingerprint(server),"desktop_bytes":client.stat().st_size}
        # Avoid ever querying an unrelated process using a fixture's loopback port.
        footprint.require_free_fixture_port(18745)
    report = {} if measure else None
    self_check = sp.check_output([client, '--self-check'], text=True)
    assert 'GPUI workbench compiled: true' in self_check
    if measure: assert 'native voice compiled: false' in self_check
    op = build_opener(ProxyHandler({}))
    origin = 'http://127.0.0.1:18745'
    def api(path, body=None, token=None):
        headers = {'Content-Type': 'application/json'}
        if token:
            headers['Authorization'] = 'Bearer ' + token
        req = Request(origin + path, data=None if body is None else json.dumps(body).encode(), headers=headers)
        with op.open(req, timeout=2) as res:
            return json.load(res)
    with tempfile.TemporaryDirectory(prefix='relayhush-gpui-') as name, contextlib.ExitStack() as stack:
        root = Path(name)
        env = os.environ.copy()
        env.pop('WAYLAND_DISPLAY', None)
        env.update(GPUI_X11_SCALE_FACTOR='1',RELAYHUSH_BIND='127.0.0.1:18745', RELAYHUSH_DB=str(root/'fixture.sqlite'), XDG_CONFIG_HOME=str(root/'config'), NO_AT_BRIDGE='0', LIBGL_ALWAYS_SOFTWARE='1')
        def process(args):
            p = sp.Popen(args, cwd=root, env=env, **({'stdout':sp.DEVNULL,'stderr':sp.DEVNULL} if pins_only else {}))
            def close():
                if p.poll() is None:
                    p.terminate()
                    try: p.wait(timeout=5)
                    except sp.TimeoutExpired: p.kill(); p.wait()
            stack.callback(close)
            return p
        server_process=process([server]); until(lambda: server_process.poll() is None and api('/health')['status']=='ok','private service')
        owner = api('/api/register', {'name': 'Finch'})['token']
        room = api('/api/spaces', {'name': 'Night shift'}, owner)['id']
        path = f'/api/spaces/{room}'
        text_room=api(path+'/channels',{'name':'Squad chat','kind':'text'},owner)['id']
        api(path+'/channels',{'name':'Raid room','kind':'voice'},owner)
        messages=f'/api/spaces/{text_room}/messages'
        first_message=api(messages, {'text':'Ready when you are.'}, owner)
        if not measure and not pins_only:
            # Old clients' persisted reactions remain compatible but invisible now.
            api(f"{messages}/{first_message['id']}/reaction",{'emoji':'👍','selected':True},owner)
        invite = origin + '/invite#' + api(path+'/invite', {}, owner)['code']
        # AccessKit subscribes to this property. A minimal Xvfb desktop has no
        # screen reader to enable it automatically. Set only this private test bus.
        bus = ['gdbus','call','--session','--dest','org.a11y.Bus','--object-path','/org/a11y/bus']
        sp.run(bus+['--method','org.freedesktop.DBus.Properties.Set','org.a11y.Status','IsEnabled','<true>'],check=True,capture_output=True,env=env)
        assert 'true' in sp.check_output(bus+['--method','org.freedesktop.DBus.Properties.Get','org.a11y.Status','IsEnabled'],text=True,env=env)
        p = process([client])
        def owned_window():
            if p.poll() is not None: raise RuntimeError('desktop exited')
            ids=sp.run(['xdotool','search','--onlyvisible','--pid',str(p.pid),'--name','^Relayhush$'],capture_output=True,text=True).stdout.split()
            return ids[0] if ids else None
        def walk(limit=1000):
            desktop=pyatspi.Registry.getDesktop(0)
            stack=[a for a in desktop if a is not None and a.get_process_id()==p.pid]; result=[]
            while stack and len(result)<limit:
                n=stack.pop();result.append(n);stack.extend(c for c in n if c is not None)
            return result
        def named(label,role=None):
            # The pinned fixture renders the full latest 100 messages. Keep
            # the search bounded and owned, but include navigation after its timeline.
            for n in walk(2400):
                if n.name == label and (not role or n.getRoleName() == role): return n
            return None
        def target(label, role=None):
            try: return until(lambda:named(label,role),label)
            except RuntimeError:
                # Roles and process ownership only. Never log text/field values, links, or clipboard.
                desk=pyatspi.Registry.getDesktop(0)
                apps=sum(1 for a in desk if a is not None and a.get_process_id()==p.pid)
                from collections import Counter
                print('Owned AT-SPI applications:',apps,'role counts:',dict(Counter(n.getRoleName() for n in walk())),flush=True)
                raise
        def click(label,role=None):
            n=target(label,role); b=n.queryComponent().getExtents(pyatspi.DESKTOP_COORDS)
            if b.width<=0 or b.height<=0: raise RuntimeError('Control has no visible hit target: '+label)
            sp.run(['xdotool','mousemove',str(b.x+b.width//2),str(b.y+b.height//2),'click','1'],check=True)
        def paste(label, value):
            click(label,'entry')
            # Pin the disposable owner until the actual X11 contents
            # transfer has finished. xclip 0.13 does not count TARGETS
            # requests as content (-loops 1); replacing the owner before
            # this event races the application's ordinary asynchronous paste.
            cp=sp.Popen(['xclip','-i','-selection','clipboard','-loops','1','-quiet'],
                        stdin=sp.PIPE,stdout=sp.DEVNULL,stderr=sp.PIPE)
            try:
                cp.stdin.write(value.encode());cp.stdin.close()
                deadline=time.monotonic()+4;ready=bytearray()
                while b'Waiting for one selection request.' not in ready:
                    remaining=deadline-time.monotonic()
                    if remaining<=0 or len(ready)>4096 or not select.select([cp.stderr],[],[],remaining)[0]:
                        raise RuntimeError('private paste owner did not become ready')
                    chunk=os.read(cp.stderr.fileno(),4096)
                    if not chunk:raise RuntimeError('private paste owner exited before readiness')
                    ready.extend(chunk)
                sp.run(['xdotool','key','ctrl+a','ctrl+v'],check=True)
                if cp.wait(timeout=5)!=0:raise RuntimeError('paste-owner content transfer failed')
            except sp.TimeoutExpired:
                raise RuntimeError('paste-owner content transfer did not complete') from None
            finally:
                if cp.poll() is None:
                    cp.terminate()
                    try:cp.wait(timeout=3)
                    except sp.TimeoutExpired:cp.kill();cp.wait()
                cp.stderr.close()
            # This AccessKit backend need not implement AT-SPI Text, so validate
            # through ordinary Copy. A fresh sentinel is installed only AFTER
            # actual content transfer and still makes a false readback impossible.
            sentinel=b'relayhush-independent-copy-check'
            cp=sp.Popen(['xclip','-i','-selection','clipboard'],stdin=sp.PIPE,stdout=sp.DEVNULL,stderr=sp.DEVNULL)
            cp.communicate(sentinel,timeout=4)
            if cp.returncode:raise RuntimeError('private copy sentinel was not written')
            sp.run(['xdotool','key','ctrl+a','ctrl+c'],check=True)
            until(lambda:sp.run(['xclip','-o','-selection','clipboard'],capture_output=True,timeout=3).stdout==value.encode(),
                  'actual input copied back from named field: '+label,5)
            sp.run(['xdotool','key','End'],check=True)
            print('GPUI_NATIVE_FIELD_ACCEPTED '+label,flush=True)
        def paste_fixture_image():
            # PNG bytes are generated, never read from a real clipboard/file.
            import struct, zlib
            def chunk(kind, data):
                return struct.pack('>I',len(data))+kind+data+struct.pack('>I',zlib.crc32(kind+data)&0xffffffff)
            pixels=(b'\x00'+bytes([202,25,137,255])*8)*8
            png=b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',8,8,8,6,0,0,0))+chunk(b'IDAT',zlib.compress(pixels))+chunk(b'IEND',b'')
            click('Написать сообщение','entry')
            cp=sp.Popen(['xclip','-i','-selection','clipboard','-t','image/png','-loops','1','-quiet'],
                        stdin=sp.PIPE,stdout=sp.DEVNULL,stderr=sp.PIPE)
            try:
                cp.stdin.write(png);cp.stdin.close()
                deadline=time.monotonic()+4;ready=bytearray()
                while b'Waiting for one selection request.' not in ready:
                    remaining=deadline-time.monotonic()
                    if remaining<=0 or len(ready)>4096 or not select.select([cp.stderr],[],[],remaining)[0]:
                        raise RuntimeError('private PNG selection owner did not become ready')
                    part=os.read(cp.stderr.fileno(),4096)
                    if not part:raise RuntimeError('private PNG owner exited before readiness')
                    ready.extend(part)
                sp.run(['xdotool','key','ctrl+v'],check=True)
                if cp.wait(timeout=5)!=0:raise RuntimeError('private PNG content transfer failed')
                target('Отправить изображение','push button')
                caption=target('Предпросмотр PNG-вложения · <1 КБ','label').queryComponent().getExtents(pyatspi.DESKTOP_COORDS)
                if caption.width<2 or caption.height<2:raise RuntimeError('native PNG preview has no visible caption bounds')
                preview=target('Предпросмотр изображения','image').queryComponent().getExtents(pyatspi.DESKTOP_COORDS)
                if preview.width<80 or preview.height<80:raise RuntimeError('native PNG preview has no visible image bounds')
            finally:
                if cp.poll() is None:
                    cp.terminate()
                    try:cp.wait(timeout=3)
                    except sp.TimeoutExpired:cp.kill();cp.wait()
                cp.stderr.close()
        def snap(filename):
            if pins_only and filename != 'pinned-chat.png':
                return  # exactly one synthetic owned-window raster in this diagnostic
            wid=until(owned_window,'owned window')
            dest=output/filename
            def many_colors():
                count=sp.check_output(['identify','-format','%k',str(dest)],text=True).strip()
                return count.isdigit() and int(count)>=24
            def capture():
                sp.run(['import','-window',wid,str(dest)],check=True)
                if many_colors():return True
                # Direct GPU windows may not expose XGetImage's own-window backing.
                # Root crop is only allowed on the explicitly isolated fresh Xvfb
                # with exactly one visible top-level window belonging to our PID.
                if env.get('RELAYHUSH_PRIVATE_XVFB_SCREENSHOT')!='1':return False
                visible=sp.check_output(['xdotool','search','--onlyvisible','--name','.+'],text=True).split()
                visible_non_root=[v for v in visible if sp.run(['xdotool','getwindowpid',v],capture_output=True).returncode==0]
                if visible_non_root!=[wid]:return False
                geometry=sp.check_output(['xdotool','getwindowgeometry','--shell',wid],text=True).splitlines()
                v={k:int(n) for k,n in (ln.split('=',1) for ln in geometry if '=' in ln) if k in ('WIDTH','HEIGHT','X','Y')}
                if min(v.values())<0 or v['WIDTH']*v['HEIGHT']>2200000:return False
                sp.run(['import','-window','root','-crop','{WIDTH}x{HEIGHT}+{X}+{Y}'.format(**v),str(dest)],check=True)
                return many_colors()
            try:until(capture,'painted multiline-color owned surface',12)
            except RuntimeError:
                dest.unlink(missing_ok=True)
                raise
        def place_owned():
            wid=until(owned_window,'owned GPUI client')
            sp.run(['xdotool','windowmove','--sync',wid,'0','0','windowfocus','--sync',wid],check=True)
            assert set(sp.check_output(['xdotool','getwindowgeometry','--shell',wid],text=True).splitlines())>={'X=0','Y=0'}
            return wid
        def owned_dimensions(wid):
            g=sp.check_output(['xdotool','getwindowgeometry','--shell',wid],text=True).splitlines()
            v={k:int(n) for k,n in (ln.split('=',1) for ln in g if '=' in ln) if k in ('WIDTH','HEIGHT')}
            return v['WIDTH'],v['HEIGHT']
        def record_phase(label, target_name):
            target(target_name)
            if owned_window() != wid or owned_dimensions(wid)!=(1100,730):
                raise RuntimeError('owned measurement viewport changed')
            time.sleep(10)  # fixed short hosted warmup; not a physical acceptance interval
            report[label]=footprint.single_phase(p,20)
            if owned_window()!=wid or owned_dimensions(wid)!=(1100,730):
                raise RuntimeError('owned measurement viewport changed')
            target(target_name)
        wid=place_owned();base_w,base_h=owned_dimensions(wid)
        if measure:
            sp.run(['xdotool','windowsize','--sync',wid,'1100','730'],check=True)
            until(lambda: owned_dimensions(wid)==(1100,730),'matched measurement viewport')
        target('Другие способы входа');snap('join.png')  # before entering any private link or key
        if measure:
            record_phase('signed_out_idle','Другие способы входа')
            # The baseline predates inline invalid-link validation; both timed
            # trials use the same valid invitation path, not different UX actions.
            paste('Ссылка-приглашение',invite);paste('Ваше имя','Rook')
        else:
            validation='Неверное приглашение. Вставьте всю ссылку от владельца пространства'
            paste('Ссылка-приглашение','not-an-invite');paste('Ваше имя','Rook')
            assert named(validation) is None, 'validation appeared before the attempt to join'
            click('Войти в группу','push button');target(validation)
            paste('Ссылка-приглашение',invite)
            until(lambda: named(validation) is None,'corrected invitation clears field error')
            print('GPUI_NATIVE_SIGNIN_VALIDATION_CORRECTED',flush=True)
        until(lambda: named('Войти в группу','push button') and named('Войти в группу','push button').getState().contains(pyatspi.STATE_FOCUSABLE),'validated focusable join control')
        click('Войти в группу','push button')
        click('Night shift','push button');click('Squad chat','push button');target('Raid room','push button');paste('Написать сообщение','On my way.');sp.run(['xdotool','key','Return'],check=True)
        until(lambda:any(x['text']=='On my way.' and x['name']=='Rook' for x in api(messages,token=owner)),'message from authenticated GUI verified at server');target('Ready when you are.');snap('conversation.png')
        print('GPUI_NATIVE_AUTHENTICATED_SERVER_MESSAGE_VERIFIED',flush=True)
        if not measure and not pins_only:
            # A real persisted reaction seeded above must not turn into any visible chip.
            buttons='push button'
            attachment=target('Прикрепить изображение',buttons)
            assert attachment.getState().contains(pyatspi.STATE_FOCUSABLE)
            assert named('Выбрать PNG',buttons) is None and named('Вставить изображение',buttons) is None
            assert not any(n.getRoleName()==buttons and ('👍' in n.name or 'Реакци' in n.name) for n in walk())
            assert named('Копировать текст',buttons) is None
            trigger='Действия сообщения · Finch'
            click(trigger,buttons);target('Копировать текст',buttons)
            assert named('Закрепить',buttons) is None # current member is not owner
            sp.run(['xdotool','key','Escape'],check=True)
            until(lambda:named('Копировать текст',buttons) is None,'Escape closes message actions')
            until(lambda:target(trigger,buttons).getState().contains(pyatspi.STATE_FOCUSED),'message action focus restored')
            sp.run(['xdotool','key','Return'],check=True);target('Копировать текст',buttons)
            sp.run(['xdotool','key','space'],check=True)
            until(lambda:named('Копировать текст',buttons) is None,'Space toggles the focused message disclosure')
            click(trigger,buttons);click('Копировать текст',buttons)
            until(lambda:sp.run(['xclip','-o','-selection','clipboard'],capture_output=True,timeout=3).stdout==b'Ready when you are.','exact message text copied')
            count=len(api(messages,token=owner))
            paste_fixture_image();assert len(api(messages,token=owner))==count
            click('Отмена',buttons)
            until(lambda:named('Отправить изображение',buttons) is None,'cancel PNG preview')
            assert len(api(messages,token=owner))==count
            paste_fixture_image();assert len(api(messages,token=owner))==count
            click('Отправить изображение',buttons)
            until(lambda:len(api(messages,token=owner))==count+1 and any(x.get('image',{}).get('width')==8 for x in api(messages,token=owner)),
                  'explicit screenshot send accepted by authenticated server')
            print('GPUI_NATIVE_COMPACT_ACTIONS_AND_CTRL_V_PNG_CANCEL_SEND_VERIFIED',flush=True)
        if measure:
            record_phase('signed_in_text_idle','Ready when you are.')
            sp.run(['xdotool','windowfocus','--sync',wid,'key','ctrl+w'],check=True)
            if p.wait(timeout=8)!=0 or fingerprint(client)!=original['desktop_sha256'] or fingerprint(server)!=original['server_sha256']:
                raise RuntimeError('measured binary changed or actual owned close failed')
            payload={'schema':1,**original,'viewport':[1100,730],'warmup_seconds':10,
                     'language':'ru','native_voice':False,'software_graphics':True,
                     'clean_close':True,'phases':report}
            # Input fixture screenshots remain in temporary storage; only this
            # fixed numeric aggregate file is retained by the optional workflow.
            with (output/'footprint.json').open('x',encoding='utf-8') as f:
                json.dump(payload,f,sort_keys=True,indent=2);f.write('\n')
            print('GPUI_NATIVE_TEXT_FOOTPRINT_PAIR_TRIAL_PASS no_voice_or_physical_hardware',flush=True)
            return
        if not pins_only:
            sp.run(['xdotool','windowsize','--sync',wid,'620','680'],check=True)
            before_navigation=len(api(messages,token=owner))
            paste_fixture_image()
            click('Действия сообщения · Rook','push button');target('Копировать текст','push button')
            click('Каналы','push button');click('В чат','push button');target('Ready when you are.')
            until(lambda:named('Отправить изображение','push button') is None and named('Копировать текст','push button') is None,
                  'narrow navigation discards hidden draft and closes disclosure')
            # Keeping the chat visible while collapsing the wide sidebar preserves
            # both pending local choices. Resizing that navigation state to the
            # narrow layout then actually hides the chat and invalidates both.
            click('Каналы','push button');target('В чат','push button')
            sp.run(['xdotool','windowsize','--sync',wid,'1100','730'],check=True);target('Написать сообщение','entry')
            paste_fixture_image();click('Действия сообщения · Rook','push button');target('Копировать текст','push button')
            click('Каналы','push button');target('Отправить изображение','push button');target('Копировать текст','push button')
            click('Каналы','push button');target('Отправить изображение','push button')
            sp.run(['xdotool','windowsize','--sync',wid,'620','680'],check=True);target('В чат','push button')
            click('В чат','push button');target('Ready when you are.')
            until(lambda:named('Отправить изображение','push button') is None and named('Копировать текст','push button') is None,
                  'resize to navigation-only invalidates hidden image and message actions')
            assert len(api(messages,token=owner))==before_navigation
            snap('conversation-narrow.png')
            print('GPUI_NATIVE_NARROW_HIDDEN_DRAFT_AND_MENU_REVOKED_WIDE_PRESERVED',flush=True)
            print('GPUI_NATIVE_NARROW_CHANNEL_AND_CHAT_SWITCH_VERIFIED',flush=True)
        sp.run(['xdotool','windowsize','--sync',wid,'1100','730'],check=True)
        # Pins are exercised in a new private synthetic channel, separately from
        # the ordinary clipboard/navigation tests above. The real server owns
        # all history and pin state; the signed-in Rook GUI is only a member.
        pin_room = api(path+'/channels', {'name':'Вечер пятницы','kind':'text'}, owner)['id']
        pin_messages = f'/api/spaces/{pin_room}/messages'
        pin_button = 'Закреплённое сообщение'
        pin_selector = 'Все закреплённые сообщения'
        pin_row = 'Перейти к сообщению'
        back_latest = 'К последним'
        # Entirely fictional Russian conversation (never real user messages).
        old_text = ('Архив: в прошлую пятницу договорились собираться без спешки. '
                    'Если кто-то опаздывает, начинаем с короткого ролика, а основной фильм ждём до общего голосования. '
                    'Список вариантов оставляем в этом канале.')
        first_text = ('Проверка звука: перед началом каждый скажет пару слов в голосовом канале. '
                      'Если у кого-то слишком громко, поправим громкость отдельно, а микрофоны выключим на время фильма. '
                      'Заодно проверим, всем ли слышно заставку.')
        second_text = ('Кино в 20:00: встречаемся в голосовом канале за десять минут до начала. '
                       'Поставьте чайник и приготовьте что-нибудь вкусное; фильм выберем вместе, когда соберутся все. '
                       'После просмотра можно остаться и обсудить финал.')
        assert len({old_text, first_text, second_text}) == 3 and all(len(text)>96 for text in (old_text,first_text,second_text))
        latest_text = 'Я уже на месте, жду вас.'
        archive_notes = ('Записал предложение на следующую встречу.', 'Давайте решим ближе к пятнице.',
                         'В прошлый раз было уютно.', 'Можно добавить короткометражку.',
                         'Посмотрю список вечером.', 'Мне нравится эта идея.', 'Сохраню себе заметку.',
                         'Заставку тоже проверим.', 'Доберусь после работы.', 'Думаю, успею вовремя.',
                         'Старые варианты ещё актуальны.', 'Тогда до встречи!')
        mid_notes = ('Подключусь чуть раньше.', 'Наушники заряжены.', 'Слышно нормально?', 'Теперь звук отличный.',
                     'Я убавил громкость.', 'Спасибо, так лучше.', 'Буду на связи.', 'Возьму чай с лимоном.',
                     'Можно сделать небольшую паузу.', 'Подойдёт любой из вариантов.', 'Выбирайте без меня пока.',
                     'Я за комедию.', 'Давайте что-нибудь не слишком длинное.', 'Отличная мысль.',
                     'Скину своё предложение позже.', 'До вечера!')
        recent_notes = ('Мне подходит.', 'Я принесу печенье.', 'Чай уже готов.', 'Звучит здорово!',
                        'Список фильмов посмотрел.', 'У меня свободен весь вечер.', 'Буду через минуту.',
                        'Не спешите начинать.', 'Согласен, ждём всех.', 'Можно включить субтитры.',
                        'Только без спойлеров!', 'Я за первый вариант.', 'А мне нравится второй.',
                        'Решим голосованием.', 'Поставлю телефон на беззвучный.', 'Свет уже приглушил.',
                        'Устроился поудобнее.', 'Проверю ещё раз звук.', 'Всё готово.', 'Пора собираться.')
        def seed(text):
            return api(pin_messages, {'text':text}, owner)['id']
        old_id = seed(old_text)
        for i in range(84): seed(archive_notes[i % len(archive_notes)])
        first_id = seed(first_text)
        for text in mid_notes: seed(text)
        second_id = seed(second_text)
        for text in recent_notes: seed(text)
        latest_id = seed(latest_text)
        assert len(mid_notes)==16 and len(recent_notes)==20  # keep exact history window geometry
        # Do not let a text label in a preview or an offscreen AT-SPI node
        # count as the original message being reached. The full long bodies
        # exceed the bounded pin excerpt. Check actual native screen geometry
        # against the timeline (strip/header above, composer below).
        def full_message(label):
            # GPUI Role::Paragraph maps directly to AT-SPI Paragraph in
            # pinned accesskit_atspi_common 0.19.1. A pin button/label cannot
            # count as the original timeline paragraph, even if its name matches.
            matches = [node for node in walk(2400) if node.name == label and
                       node.getRoleName() == 'paragraph']
            return matches[0] if len(matches) == 1 else None
        def bounds(node):
            return node.queryComponent().getExtents(pyatspi.DESKTOP_COORDS)
        def strip_control(label, prefix=None):
            matches = [node for node in walk(2400) if node.name == label and
                       node.getRoleName() == 'push button' and
                       (prefix is None or prefix in (node.description or ''))]
            return matches[0] if len(matches) == 1 else None
        def visible_message(label):
            node = full_message(label)
            composer = named('Написать сообщение','entry')
            if node is None or composer is None:return None
            b, c = bounds(node), bounds(composer)
            top = 70
            for control in (strip_control(pin_button), strip_control(back_latest)):
                if control is not None:
                    r = bounds(control);top = max(top,r.y+r.height)
            w, h = owned_dimensions(wid)
            if b.width <= 0 or b.height <= 0 or b.x < 0 or b.x+b.width > w+2:return None
            if b.y < top or b.y+b.height > min(c.y,h):return None
            return b.y
        def visible(label):
            return lambda: (y,) if (y := visible_message(label)) is not None else None
        def strip_absent():
            return not any(node.name in (pin_button,pin_selector,pin_row,back_latest,
                                         'Закреплённые сообщения','Скрыть закреплённые')
                           for node in walk(2400))
        def focused_control(label,prefix=None):
            node=strip_control(label,prefix)
            return node is not None and node.getState().contains(pyatspi.STATE_FOCUSED)
        def tab_to(label,prefix=None):
            for _ in range(9):
                if focused_control(label,prefix):return
                sp.run(['xdotool','key','Tab'],check=True)
                deadline=time.monotonic()+.35
                while time.monotonic()<deadline:
                    if focused_control(label,prefix):return
                    time.sleep(.04)
            raise RuntimeError('native pin control was not reached by keyboard Tab')
        def click_pin_row(prefix):
            node=until(lambda:strip_control(pin_row,prefix),'unique pinned list row by excerpt')
            b=bounds(node)
            if b.width<1 or b.height<1:raise RuntimeError('pin list row not physically clickable')
            sp.run(['xdotool','mousemove',str(b.x+b.width//2),str(b.y+b.height//2),'click','1'],check=True)
        # Legacy array shape and exact opt-in shape are independently checked
        # on the actual server before a UI action; do not query pinned-context
        # here (the GUI must initiate that request through an explicit click).
        raw=api(pin_messages,token=owner)
        assert len(raw)==100 and isinstance(raw,list)
        current={m['id'] for m in raw}
        assert old_id not in current and {first_id,second_id,latest_id}<=current
        empty=api(pin_messages+'?include_pins=true',token=owner)
        assert isinstance(empty,dict) and empty['messages']==raw and empty['pinned']==[]
        # The preceding layout regression deliberately leaves wide navigation
        # collapsed. Resizing does not discard that preference. Reveal the real
        # sidebar, then explicitly reselect the group to refresh the authorized
        # channel list: the owner created this channel after Rook's initial load.
        assert any(row['id']==pin_room and row['name']=='Вечер пятницы' and row['kind']=='text'
                   for row in api(path+'/channels',token=owner)), 'owner-created text channel missing from server list'
        until(lambda: owned_dimensions(wid)==(1100,730),'restored owned wide viewport')
        target('Написать сообщение','entry')
        if named('Night shift','push button') is None:
            click('Каналы','push button')
        target('Night shift','push button')
        click('Night shift','push button')
        target('Вечер пятницы','push button')
        click('Вечер пятницы','push button')
        until(visible(latest_text),'latest genuine timeline message visible before pinning')
        print('GPUI_NATIVE_PIN_FIXTURE_CHANNEL_REACHED_AFTER_GROUP_REFRESH',flush=True)
        assert strip_absent(), 'empty room history has a pinned strip or retired pinned button'
        assert visible_message(first_text) is None and visible_message(second_text) is None
        # Server-owned permission: actual owner pins the three existing IDs;
        # the member UI may navigate but must not display an Unpin action.
        for mid in (old_id,first_id,second_id):
            item=api(f'{pin_messages}/{mid}/pin',{'pinned':True},owner)
            assert item['id']==mid and item['pinned'] is True
        pin_state=api(pin_messages+'?include_pins=true',token=owner)['pinned']
        assert [row['id'] for row in pin_state]==[second_id,first_id,old_id]
        assert all(not row['has_image'] and len(row['preview'])<=100 for row in pin_state)
        member=api('/api/register',{'name':'Мира'})['token']
        api('/api/join',{'code':api(path+'/invite',{},owner)['code']},member)
        assert [row['id'] for row in api(pin_messages+'?include_pins=true',token=member)['pinned']]==[second_id,first_id,old_id]
        try:api(f'{pin_messages}/{second_id}/pin',{'pinned':False},member)
        except HTTPError as error:
            if error.code!=403:raise RuntimeError('unexpected member pin permission response') from None
        else:raise RuntimeError('non-owner unpin unexpectedly succeeded')
        main_pin=until(lambda:strip_control(pin_button,'Кино в 20:00:'),'newest pinned message identity')
        selector=until(lambda:strip_control(pin_selector),'multiple pins selector')
        assert main_pin.getState().contains(pyatspi.STATE_FOCUSABLE)
        assert selector.getState().contains(pyatspi.STATE_FOCUSABLE) and selector.description=='3'
        assert bounds(main_pin).height<=80, 'pinned strip is not compact at 100% scale'
        assert visible_message(second_text) is None, 'prior selected target was already visible'
        click(pin_button,'push button')
        y_before=until(visible(second_text),'main press scrolled to actual full recent message')[0]
        # One more genuine server message triggers the ordinary history refresh
        # while scrolled: arrival must not yank this member back to the bottom.
        passive_text='Захватил попкорн, скоро буду.'
        seed(passive_text)
        until(lambda:full_message(passive_text),'real application received later history refresh')
        y_after=until(visible(second_text),'recent jump remains visible after passive refresh')[0]
        assert abs(y_after-y_before)<=3 and visible_message(passive_text) is None
        assert strip_control(pin_button,'Кино в 20:00:') is not None and strip_control(back_latest) is None
        snap('pinned-chat.png')
        # Navigate by the list's still-focusable selector on the native keyboard.
        # First use Tab/Enter to open the list, then click the other actual row.
        click(pin_button,'push button')
        until(lambda:focused_control(pin_button,'Кино в 20:00:'),'native main pin button took focus')
        tab_to(pin_selector)
        sp.run(['xdotool','key','Return'],check=True)
        for prefix in ('Архив:','Проверка звука:','Кино в 20:00:'):
            until(lambda p=prefix:strip_control(pin_row,p),'all three distinct pin list identities')
        assert named('Открепить','push button') is None, 'member was offered owner-only unpin'
        assert visible_message(first_text) is None, 'other recent target was already visible before list choice'
        click_pin_row('Проверка звука:')
        until(lambda:strip_control(pin_row,'Проверка звука:') is None,'list closed after explicit row selection')
        until(visible(first_text),'selected stable earlier recent ID was actually reached')
        # Old ID was not in the latest 100. Only explicit row selection may
        # change to bounded older context, and the full original becomes visible.
        assert full_message(old_text) is None and strip_control(back_latest) is None
        click(pin_selector,'push button')
        until(lambda:strip_control(pin_row,'Архив:'),'old pinned row offered by list')
        tab_to(pin_row,'Архив:')
        sp.run(['xdotool','key','Return'],check=True)
        until(lambda:strip_control(back_latest),'old context uses explicit return-to-latest action')
        until(visible(old_text),'old pinned original outside the latest 100 reached in actual context')
        assert full_message(latest_text) is None, 'old context was not isolated from latest view'
        click(back_latest,'push button')
        until(lambda:strip_control(back_latest) is None and full_message(latest_text) is not None and
              full_message(old_text) is None,'explicit return restores ordinary latest history')
        until(visible(latest_text),'explicit return reaches actual latest tail')
        # Leaving an open list must invalidate both the strip and its old rows.
        # Verify again after a later real history poll in the new room, not just
        # one transient render; no stale-response claim beyond observed UI.
        click(pin_selector,'push button')
        until(lambda:strip_control(pin_row,'Архив:'),'open pin rows before scope switch')
        click('Squad chat','push button')
        target('Ready when you are.')
        until(strip_absent,'room switch clears previous pin surface')
        scope_witness='Встретимся в соседнем чате.'
        api(messages,{'text':scope_witness},owner)
        until(lambda:full_message(scope_witness),'actual subsequent other-room history refresh')
        assert strip_absent(), 'old pin controls came back after new room refresh'
        click('Вечер пятницы','push button')
        until(lambda:strip_control(pin_selector),'freshly selected pin room receives its own strip')
        for mid in (old_id,first_id,second_id):
            item=api(f'{pin_messages}/{mid}/pin',{'pinned':False},owner)
            assert item['id']==mid and item['pinned'] is False
        until(strip_absent,'ordinary refresh removes final unpinned strip')
        print('GPUI_NATIVE_PIN_STRIP_OFFSCREEN_RECENT_OLD_CONTEXT_KEYBOARD_AND_SCOPE_VERIFIED',flush=True)
        if pins_only:
            # This is not the ordinary member/workbench gate. Finish only after
            # all the very same shared pin assertions and an owned clean close.
            sp.run(['xdotool','windowfocus','--sync',wid,'key','ctrl+w'],check=True)
            if p.wait(timeout=8)!=0 or fingerprint(client)!=original['desktop_sha256'] or fingerprint(server)!=original['server_sha256']:
                raise RuntimeError('pin diagnostic binary changed or actual owned close failed')
            if {entry.name for entry in output.iterdir()}!={'pinned-chat.png'}:
                raise RuntimeError('unexpected pin diagnostic output')
            print('GPUI_NATIVE_PINS_ONLY_DIAGNOSTIC_PASS (not full workbench, no media/package/physical claim)',flush=True)
            return
        # The owner stays in one conversation. Every Copy must replace a fresh sentinel
        # on this private X server; never visit a clipboard URI or print a link/code.
        click('Создать группу','push button');paste('Название группы','Rook team');click('Создать','push button')
        buttons='push button'
        codes=[]
        for i in range(2):
            click('Пригласить',buttons);target('Скопировать ссылку',buttons)
            sentinel=f'relayhush-unused-clipboard-{i}'.encode()
            cp=sp.Popen(['xclip','-i','-selection','clipboard'],stdin=sp.PIPE,stdout=sp.DEVNULL,stderr=sp.DEVNULL)
            cp.communicate(sentinel,timeout=4)
            if cp.returncode:raise RuntimeError('private clipboard sentinel was not written')
            click('Скопировать ссылку',buttons)
            def copied_private_invite():
                result=sp.run(['xclip','-o','-selection','clipboard'],capture_output=True,timeout=3)
                # Only this loopback origin, exact fixed path and one bounded code.
                m=re.fullmatch(re.escape(origin.encode())+b'/invite#([A-Za-z0-9_-]{43})',result.stdout) if result.returncode==0 else None
                return m.group(1).decode('ascii') if m else None
            codes.append(until(copied_private_invite,'locally generated invitation copied to owned clipboard',5))
            if i==0:
                target('Буфер обмена не подтвердил копирование. Если ссылка не вставилась, нажмите «Скопировать снова».')
                target('Скопировать снова',buttons)
                # Take the private selection away only after the actual prior copy. The app
                # never reads that other selection. Retry must restore exactly the same code.
                other=sp.Popen(['xclip','-i','-selection','clipboard'],stdin=sp.PIPE,stdout=sp.DEVNULL,stderr=sp.DEVNULL)
                other.communicate(b'relayhush-independent-owner',timeout=4)
                if other.returncode or copied_private_invite() is not None:raise RuntimeError('private selection did not change')
                click('Скопировать снова',buttons)
                if until(copied_private_invite,'same invitation after explicit retry',5)!=codes[0]:raise RuntimeError('retry minted or chose a different invitation')
                print('GPUI_PRIVATE_SELECTION_REPLACED_SAME_OWNER_LINK_RESTORED_ON_EXPLICIT_CLICK',flush=True)
            print('GPUI_NATIVE_PRIVATE_INVITE_COPIED index='+str(i+1),flush=True)
        if codes[0]==codes[1]:raise RuntimeError('a spent single-use link would be shared twice')
        # Both outstanding codes still work after issuing the next one; verify
        # recipients and replays against our hard-coded private service only.
        group_ids=[]
        for guest,code in zip(('Copy Guest One','Copy Guest Two'),codes):
            token=api('/api/register',{'name':guest})['token']
            joined=api('/api/join',{'code':code},token)
            if joined['name']!='Rook team':raise RuntimeError('invited to wrong conversation')
            group_ids.append(joined['id'])
            try:api('/api/join',{'code':code},token)
            except HTTPError as e:
                if e.code!=409:raise RuntimeError('unexpected replay response') from None
            else:raise RuntimeError('one-use invitation replay was accepted')
        if group_ids[0]!=group_ids[1] or group_ids[0]==room:raise RuntimeError('different owner group')
        print('GPUI_NATIVE_TWO_DISTINCT_FRIEND_INVITATIONS_SAME_GROUP_REPLAY_REFUSED',flush=True)
        # The receipt is visible in the actual originating conversation even if
        # background server polling completed after the explicit copy.
        target('Буфер обмена не подтвердил копирование. Если ссылка не вставилась, нажмите «Скопировать снова».')
        target('Скопировать снова',buttons)
        click('Настройки','push button');target('Тема: Тёмная')
        def invite_feedback_absent():
            return not any(named(label) for label in (
                'Буфер обмена не подтвердил копирование. Если ссылка не вставилась, нажмите «Скопировать снова».',
                'Если ссылка не вставилась, нажмите «Скопировать снова».',
                'Скопировать снова', 'Приглашение создано', 'Ссылка скопирована. Для другого друга создайте новую.',
                'Не удалось скопировать приглашение. Нажмите «Скопировать ссылку» ещё раз.',
            ))
        until(invite_feedback_absent, 'no invitation copy feedback in native settings', 3)
        print('GPUI_NATIVE_INVITATION_FEEDBACK_SCOPED_TO_CONVERSATION',flush=True)
        snap('settings-dark.png');click('Тема: Тёмная','push button');click('Язык: Русский','push button');target('Theme: Light');snap('settings-light.png')
        # Groups are present in the real accessibility tree, not mere paint.
        def grouped(label, section):
            node=target(label,'push button');parent=node.parent
            for _ in range(10):
                if parent is None:break
                if parent.name==section:return node
                parent=parent.parent
            raise RuntimeError('Native settings action is not in its named group: '+label)
        grouped('Edit profile','Profile')
        grouped('Theme: Light','Appearance')
        grouped('Reduce animations: Off','Appearance')
        if any(named(label) for label in ('Reduce motion: Off','Reduce motion: On')):
            raise RuntimeError('Obsolete Reduce motion label on native settings surface')
        grouped('Updates','Application')
        grouped('Call sounds: On','Audio')
        grouped('Mute toggle: F9','Voice shortcuts')
        # Enlarge vertically to retain the group list while validating narrow native geometry.
        sp.run(['xdotool','windowsize','--sync',wid,'620','680'],check=True)
        for label in ('Language: English','Theme: Light','Reduce animations: Off'):
            row=grouped(label,'Appearance');b=row.queryComponent().getExtents(pyatspi.DESKTOP_COORDS)
            if b.width<160 or b.height<32 or b.x<0 or b.x+b.width>620:
                raise RuntimeError('Narrow settings action escaped the owned viewport: '+label)
        snap('settings-narrow.png')
        print('GPUI_NATIVE_SETTINGS_GROUPS_AND_NARROW_ROWS_VERIFIED',flush=True)
        sp.run(['xdotool','windowsize','--sync',wid,'1100','730'],check=True)
        # A normal mouse click sets focus; inspect the native focus order and invoke
        # the same theme button with Space. Never send input to another process.
        click('Theme: Light','push button')
        target('Theme: Dark','push button')
        def focused(label):
            node=named(label,'push button')
            return node and node.getState().contains(pyatspi.STATE_FOCUSED)
        until(lambda:focused('Theme: Dark'),'focused native theme button')
        sp.run(['xdotool','windowfocus','--sync',wid,'key','Tab'],check=True)
        until(lambda:focused('Reduce animations: Off'),'Tab moves to the next settings row')
        sp.run(['xdotool','key','shift+Tab'],check=True)
        until(lambda:focused('Theme: Dark'),'Shift+Tab returns to the native theme row')
        sp.run(['xdotool','key','space'],check=True)
        target('Theme: Light','push button')
        print('GPUI_NATIVE_KEYBOARD_TAB_AND_SPACE_VERIFIED',flush=True)
        # Ordinary close: request per-window WM_DELETE_WINDOW; no process kill as successful completion.
        sp.run(['xdotool','windowfocus','--sync',wid,'key','ctrl+w'],check=True);assert p.wait(timeout=8)==0
        p=process([client]);wid=place_owned();target('Other sign-in options');click('Settings','push button');target('Theme: Light')
        sp.run(['xdotool','windowfocus','--sync',wid,'key','ctrl+w'],check=True);assert p.wait(timeout=8)==0
        # The pinned X11 platform explicitly uses GPUI_X11_SCALE_FACTOR (not a zoomed bitmap).
        # Measure actual window dimensions and use an ordinary, owned settings button at each scale.
        for scale in (1.25,1.50,2.00):
            env['GPUI_X11_SCALE_FACTOR']=str(scale)
            p=process([client]);wid=place_owned();target('Other sign-in options')
            measured=owned_dimensions(wid)
            if any(abs(actual-base*scale)>4 for actual,base in zip(measured,(base_w,base_h))):
                raise RuntimeError(f'Native DPI mismatch: actual {measured}, base {(base_w,base_h)}, scale {scale}')
            click('Settings','push button');n=target('Theme: Light','push button')
            bounds=n.queryComponent().getExtents(pyatspi.DESKTOP_COORDS)
            if bounds.width<=0 or bounds.height<32:raise RuntimeError('Native preferences hit target compressed')
            print(f'GPUI_NATIVE_DPI_ACTUAL scale={scale} window={measured} row_height={bounds.height}',flush=True)
            # Keep the actual 620x680 logical setting surface within the private
            # display at every DPI; no scaled mockup or screenshot manipulation.
            width,height=round(620*scale),round(680*scale)
            sp.run(['xdotool','windowsize','--sync',wid,str(width),str(height)],check=True)
            n=target('Theme: Light','push button')
            b=n.queryComponent().getExtents(pyatspi.DESKTOP_COORDS)
            if b.width<round(160*scale) or b.height<round(32*scale) or b.x<0 or b.x+b.width>width:
                raise RuntimeError('Native DPI settings row clipped')
            snap(f'settings-light-{round(scale*100)}.png')
            click('Theme: Light','push button');target('Theme: Dark','push button')
            snap(f'settings-dark-{round(scale*100)}.png')
            click('Theme: Dark','push button');target('Theme: Light','push button')
            sp.run(['xdotool','windowfocus','--sync',wid,'key','ctrl+w'],check=True);assert p.wait(timeout=8)==0
        print('GPUI_NATIVE_MEMBER_PASS: origin-bound invite, actual GUI text round trip, dark/light and language persistence; no media or physical hardware claim')

if __name__ == '__main__': main()
