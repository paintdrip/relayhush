"""Actual native GPUI mixer fixture. No private state writes, simulated ACKs or other windows."""
import subprocess as sp
import time
import pyatspi
from gpui_fixture_controls import GpuiGui
from gpui_fixture_picture import expected_pixel_boxes, has_marker
from run_native_gui_voice_lab import LabError

class NativeMix(GpuiGui):
    gpui_mix=True
    def image_absent(self,wait):
        deadline=time.monotonic()+wait
        while time.monotonic()<deadline:
            try:self.node('Экран собеседника',role_type='image',timeout=.45)
            except LabError as e:
                if str(e)=='FAIL_GPUI_REQUIRED_OWNED_CONTROL':return
                raise
            time.sleep(.15)
        raise LabError('FAIL_GPUI_REMOTE_FRAME_RETAINED')
    def verify_remote_picture(self):
        # Consent is per track. Watching does not start the independently offered stream sound.
        self.press('Демонстрация экрана');self.node('Смотреть экран: Casey')
        self.image_absent(2);self.node('Слушать трансляцию: Casey')
        self.press('Смотреть экран: Casey')
        self.node('Перестать смотреть');self.node('Слушать трансляцию: Casey')
        deadline=time.monotonic()+18
        while time.monotonic()<deadline:
            n=self.node('Экран собеседника',role_type='image',timeout=10)
            r=n.queryComponent().getExtents(pyatspi.DESKTOP_COORDS)
            if self.command('xdotool','getwindowpid',self.window)!=str(self.proc.pid):
                raise LabError('FAIL_GPUI_PICTURE_IDENTITY')
            if not self.env.get('XAUTHORITY','').startswith(str(self.root)) or not self.env.get('DISPLAY','').startswith(':'):
                raise LabError('FAIL_GPUI_PICTURE_PRIVATE_DISPLAY')
            try:boxes=expected_pixel_boxes((r.x,r.y,r.width,r.height),self.dimensions())
            except ValueError as e:raise LabError('FAIL_GPUI_PICTURE_NOT_IN_OWNED_WINDOW') from e
            matches=[]
            for (x,y),rgb in zip(boxes,((216,49,157),(43,167,90))):
                # The isolated X server has only this owned fullscreen work area. No files or full screen grab.
                pick=sp.run(['import','-silent','-window','root','-crop',f'7x7+{x}+{y}','+repage','-depth','8','rgb:-'],
                             cwd=self.root,env=self.env,stdout=sp.PIPE,stderr=sp.DEVNULL,timeout=4)
                matches.append(pick.returncode==0 and has_marker(pick.stdout,rgb))
            if all(matches):break
            time.sleep(.15)
        else:raise LabError('FAIL_GPUI_ACTUAL_REMOTE_PRESENTED_BARS')
        self.press('Перестать смотреть');self.node('Смотреть экран: Casey');self.image_absent(7)
        self.node('Слушать трансляцию: Casey');self.press('Назад');self.node('Участники и громкость')
        print('GPUI_REMOTE_SCREEN_TWO_ACTUAL_MARKERS_EXPLICIT_CONSENT_SEPARATE_FROM_SOUND_AND_CLEAR_'+self.role.upper(),flush=True)
    def open_mix(self,name):
        if name!='Casey':raise LabError('FAIL_MIX_UNEXPECTED_FIXTURE')
        self.press('Участники и громкость');self.press(name)
        self.mixer_peer=name
        self.level_node('Participant volume')
    def close_mix(self):
        self.press('Назад');self.node('Участники и громкость')
    def level_node(self,lane):
        prefix={'Participant volume':'Голос #','Stream volume':'Звук трансляции #'}.get(lane)
        if prefix is None:raise LabError('FAIL_MIX_UNEXPECTED_LANE')
        return self.node(prefix,part=True,role_type='slider')
    def level(self,lane,expect):
        until=time.monotonic()+8
        while time.monotonic()<until:
            n=self.level_node(lane)
            val=n.queryValue()
            if (val.minimumValue,val.maximumValue)==(0.,100.) and abs(val.currentValue-expect)<0.001:
                return n
            time.sleep(.10)
        raise LabError('FAIL_GPUI_DISPLAYED_GAIN_MISMATCH')
    def set_level(self,lane,before,after):
        n=self.level(lane,before)
        if n.queryComponent().grabFocus() is not True:
            raise LabError('FAIL_GPUI_MIX_KEYBOARD_FOCUS')
        if after in (0,100):
            self.command('xdotool','key','Home' if after==0 else 'End')
        else:
            # Real pointer release, checked against this slider's owned accessible bounds.
            b=n.queryComponent().getExtents(pyatspi.DESKTOP_COORDS)
            if b.width<100 or b.height<8:raise LabError('FAIL_GPUI_GAIN_VISIBLE_BOUNDS')
            x=b.x+round(b.width*after/100); y=b.y+b.height//2
            if not (b.x<x<b.x+b.width):raise LabError('FAIL_GPUI_GAIN_POINT')
            self.command('xdotool','mousemove',str(x),str(y),'click','1')
        self.level(lane,after)
    def click_label(self,name,_stage,**_):
        if name in ('Mute participant','Mute stream'):
            options=('Выключить голос','Включить голос') if name=='Mute participant' else ('Приглушить трансляцию','Вернуть звук трансляции')
            for k in options:
                try:self.node(k,timeout=.6)
                except LabError as e:
                    if str(e)!='FAIL_GPUI_REQUIRED_OWNED_CONTROL':raise
                else:self.press(k);return
            raise LabError('FAIL_GPUI_OWN_LANE_MUTE_ACTION')
        target={'Deafen':'Выключить звук','Listen':'Включить звук','Listen to stream sound':'Слушать трансляцию',
                'Stop listening to stream sound':'Остановить прослушивание'}.get(name)
        if target is None:raise LabError('FAIL_GPUI_UNKNOWN_MIX_ACTION')
        self.press(target)
    def locate(self,name,_stage,**_):
        known={'Listen to stream sound':'Слушать трансляцию','Stop listening to stream sound':'Остановить прослушивание'}
        if name not in known:raise LabError('FAIL_GPUI_UNKNOWN_MIX_STATE')
        return self.node(known[name])
