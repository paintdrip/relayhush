"""Normal GPUI controls on owned private X servers, used only inside the isolated native call lab."""
import os
import subprocess as sp
import time
from pathlib import Path
import pyatspi
from gui_match_receipt import match_counts
from gui_recovery_transfer import transfer_once
from run_native_gui_voice_lab import Gui, LabError, api

def start_private_accessibility():
    if not os.environ.get('DBUS_SESSION_BUS_ADDRESS'):
        raise LabError('FAIL_GPUI_ISOLATED_SESSION_BUS_MISSING')
    base=['gdbus','call','--session','--dest','org.a11y.Bus','--object-path','/org/a11y/bus']
    sp.run(base+['--method','org.freedesktop.DBus.Properties.Set','org.a11y.Status','IsEnabled','<true>'],check=True,capture_output=True,timeout=8)
    if 'true' not in sp.check_output(base+['--method','org.freedesktop.DBus.Properties.Get','org.a11y.Status','IsEnabled'],text=True,timeout=5):
        raise LabError('FAIL_GPUI_PRIVATE_ACCESSIBILITY_NOT_ENABLED')

def owned_control_class(key):
    # Fixed allowlist. Names, member IDs, clipboard, and arbitrary accessible text never leave the fixture.
    named={'Контакты':'CONTACTS','Войти в звонок':'JOIN','Настройки':'SETTINGS',
           'Мой профиль':'OWN_PROFILE','Выбрать PNG…':'PHOTO_PICK','Сохранить фото':'PHOTO_CONFIRM',
           'Удалить фото':'PHOTO_REMOVE','Демонстрация экрана':'SCREEN_PANEL','Экран собеседника':'SCREEN_IMAGE',
           'Перестать смотреть':'SCREEN_STOP','Назад':'BACK','Участники и громкость':'MIXER',
           'Выключить звук':'DEAFEN','Включить звук':'LISTEN','Выключить голос':'VOICE_MUTE','Включить голос':'VOICE_RESTORE',
           'Приглушить трансляцию':'STREAM_MUTE','Вернуть звук трансляции':'STREAM_RESTORE'}
    for prefix,label in (('Настроить громкость: ','MEMBER_MIX'),('Голос #','VOICE_GAIN'),('Звук трансляции #','STREAM_GAIN'),
                         ('Смотреть экран: ','WATCH'),('Слушать трансляцию','STREAM_LISTEN'),('Остановить прослушивание','STREAM_STOP')):
        if key.startswith(prefix):return label
    if key.startswith('Открыть личный чат: '):return 'CONTACT_ROW'
    return named.get(key,'OTHER')

class GpuiGui(Gui):
    def __init__(self,role,desktop,root,env,processes):
        private=env | {'DBUS_SESSION_BUS_ADDRESS':os.environ['DBUS_SESSION_BUS_ADDRESS'],'NO_AT_BRIDGE':'0','GPUI_X11_SCALE_FACTOR':'1'}
        super().__init__(role,desktop,root,private,processes)
        # Native X11 ownership is required independently of the accessibility bus.
        if self.command('xdotool','getwindowpid',self.window)!=str(self.proc.pid):
            raise LabError('FAIL_GPUI_PRIVATE_WINDOW_OWNER')

    def node(self,key, *, part=False, editable=False, selected=False, role_type=None, timeout=16):
        limit=time.monotonic()+timeout
        while time.monotonic()<limit:
            if self.proc.poll() is not None:
                raise LabError('FAIL_GPUI_CLIENT_EXIT_'+self.role.upper()+'_'+str(self.proc.returncode)+'_'+self.crash_receipt())
            applications=[a for a in pyatspi.Registry.getDesktop(0) if a is not None and a.get_process_id()==self.proc.pid]
            stack=applications[:]; seen=0; found=[]
            while stack and seen<1500:
                n=stack.pop();seen+=1
                try:
                    role=n.getRoleName()
                    allowed=(role_type,) if role_type else ('text','entry','password text') if editable else ('push button','button','radio button','toggle button')
                    if (key in n.name if part else key==n.name) and role in allowed:
                        if not selected or n.getState().contains(pyatspi.STATE_SELECTED) or n.getState().contains(pyatspi.STATE_CHECKED): found.append(n)
                    stack.extend(c for c in n if c is not None)
                except (RuntimeError,ValueError): continue
            if len(found)==1:return found[0]
            if len(found)>1:
                # Summarize the already matched nodes in this exact owned process, never click one.
                def bounds(node):
                    r = node.queryComponent().getExtents(pyatspi.DESKTOP_COORDS)
                    return (r.x, r.y, r.width, r.height)
                counts = match_counts(found, len(applications), bounds)
                print("GPUI_OWNED_AMBIGUITY_COUNTS roots/matches/inspected/wrappers/known_boxes/distinct_boxes/empty_boxes="
                      + "/".join(str(n) for n in counts), flush=True)
                raise LabError('FAIL_GPUI_AMBIGUOUS_CONTROL_'+owned_control_class(key)+'_'+self.role.upper())
            time.sleep(.15)
        # No field contents, clipboard bytes, window text or tokens in diagnostic output.
        if timeout>=10:print('GPUI_MISSING_OWNED_ACTION_'+owned_control_class(key)+'_'+self.role.upper(),flush=True)
        raise LabError('FAIL_GPUI_REQUIRED_OWNED_CONTROL')

    def press(self,key,**kwargs):
        n=self.node(key,**kwargs)
        b=n.queryComponent().getExtents(pyatspi.DESKTOP_COORDS)
        if b.width<=0 or b.height<=0:raise LabError('FAIL_GPUI_NOT_VISIBLE')
        # offscreen scrollable controls use AccessKit action only on this verified process.
        width,height=self.dimensions()
        if 0<=b.x+b.width//2<width and 0<=b.y+b.height//2<height:
            self.command('xdotool','mousemove',str(b.x+b.width//2),str(b.y+b.height//2),'click','1')
        else:
            actions=n.queryAction()
            for i in range(actions.nActions):
                if actions.getName(i).lower() in ('press','click','activate') and actions.doAction(i):break
            else:raise LabError('FAIL_GPUI_OWNED_CONTROL_NOT_ACTIONABLE')

    def require_private_clipboard(self):
        # The selection belongs to this role's independent TCP-disabled Xvfb, not the host.
        authority=self.root/'Xauthority'
        if self.env.get('XAUTHORITY')!=str(authority) or not authority.is_file() or self.env.get('DISPLAY')!={'a':':91','b':':92','c':':93'}.get(self.role):
            raise LabError('FAIL_GPUI_CLIPBOARD_ISOLATION')
        if self.command('xdotool','getwindowpid',self.window)!=str(self.proc.pid) or self.command('xdotool','getwindowfocus')!=self.window:
            raise LabError('FAIL_GPUI_PRIVATE_WINDOW_OWNER')

    def clipboard_once(self,value,consume):
        self.require_private_clipboard()
        transfer_once(value,consume,self.env,self.root,LabError)

    def clipboard(self,value):
        self.require_private_clipboard()
        cp=sp.Popen(['xclip','-selection','clipboard','-in'],env=self.env,cwd=self.root,stdin=sp.PIPE,stdout=sp.DEVNULL,stderr=sp.DEVNULL)
        cp.communicate(value.encode('utf-8'),timeout=4)
        if cp.returncode:raise LabError('FAIL_GPUI_FIXTURE_CLIPBOARD')

    def login(self,account):
        print('GPUI_'+self.role.upper()+'_FIND_RECOVERY_OPTION',flush=True)
        self.press('Другие способы входа')
        # Wait for the actual expanded recovery action before selecting its field.
        # The old exact baseline had one shared invitation label; the new form has
        # a distinct recovery origin label. Never fall back on ambiguous/failed UI.
        self.node('Войти с ключом из буфера')
        print('GPUI_'+self.role.upper()+'_FIND_ORIGIN_FIELD',flush=True)
        origin_label='Адрес сервера или приглашение'
        try:self.node(origin_label,editable=True,timeout=3)
        except LabError as e:
            if str(e)!='FAIL_GPUI_REQUIRED_OWNED_CONTROL':raise
            origin_label='Ссылка-приглашение'
        self.press(origin_label,editable=True)
        self.clipboard_once('http://127.0.0.1:8080',lambda:self.command('xdotool','key','ctrl+a','ctrl+v'))
        print('GPUI_'+self.role.upper()+'_EXPECT_ORIGIN_TEXT',flush=True)
        # Check actual copy from the focused field, not the original clipboard or
        # an AT-SPI Text interface that the pinned AccessKit platform may not expose.
        sentinel='relayhush-independent-copy-check'
        self.clipboard(sentinel)
        until=time.monotonic()+3
        while time.monotonic()<until:
            if self.command('xclip','-o','-selection','clipboard',allow_empty=True)==sentinel:break
            time.sleep(.1)
        else:raise LabError('FAIL_GPUI_RECOVERY_COPY_SENTINEL')
        self.command('xdotool','key','ctrl+a','ctrl+c')
        end=time.monotonic()+3
        while time.monotonic()<end:
            if self.command('xclip','-o','-selection','clipboard',allow_empty=True)=='http://127.0.0.1:8080':break
            time.sleep(.1)
        else:raise LabError('FAIL_GPUI_RECOVERY_ORIGIN_INPUT')
        self.command('xdotool','key','End')
        self.clipboard_once(account['token'],lambda:self.press('Войти с ключом из буфера'))
        self.node('NightCrew'); self.clipboard('')
        print('GPUI_'+self.role.upper()+'_AUTHENTICATED_OWN_WINDOW',flush=True)

    def join_call(self, account, call):
        self.press('NightCrew'); self.press('Lobby'); self.join_selected_room(account,call)

    def join_selected_room(self, account, call):
        self.press('Войти в звонок')
        deadline=time.monotonic()+20
        while time.monotonic()<deadline:
            if api('GET',call+'/route',token=account['token'],allow_missing_route=True) is not None:break
            time.sleep(.2)
        else: raise LabError('FAIL_GPUI_AUTHENTICATED_CALL_LEASE')
        self.node('Включить микрофон')

    def select_input_output(self):
        self.press('Настройки');self.press('Микрофон и звук')
        for fixture in ('Juniper','Cobalt'):
            self.press(fixture,part=True);self.node(fixture,part=True,selected=True)
        # Audio's actual Back returns to Settings, not the selected voice
        # room. Return from the second real pane before testing its state.
        self.press('Назад')
        self.press('Назад')
        self.node('Включить микрофон')
        self.node('На связи с голосовым каналом',role_type='heading')

    def unmute(self):
        self.press('Включить микрофон');self.node('Выключить микрофон');self.verify_named_capture(True)
    def mute(self):
        self.press('Выключить микрофон');self.node('Включить микрофон');self.verify_named_capture(False)
    def leave(self):
        self.press('Завершить звонок');self.node('Войти в звонок')
