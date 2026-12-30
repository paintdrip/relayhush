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
    def bind_mixer_member(self,member):
        # The account came from this empty private room's real registration, not a row index.
        if type(member) is not int or not 1<=member<=2**63-1 or hasattr(self,'mixer_member'):
            raise LabError('FAIL_GPUI_MIX_MEMBER_SCOPE')
        self.mixer_member=member
    def open_mix(self,name):
        if name!='Casey' or not hasattr(self,'mixer_member'):raise LabError('FAIL_MIX_UNEXPECTED_FIXTURE')
        self.press('Участники и громкость')
        self.press(f'Настроить громкость: Casey (#{self.mixer_member})')
        self.level_node('Participant volume')
    def close_mix(self):
        self.press('Назад');self.node('Участники и громкость')
    def level_node(self,lane):
        prefix={'Participant volume':'Голос #','Stream volume':'Звук трансляции #'}.get(lane)
        if prefix is None or not hasattr(self,'mixer_member'):raise LabError('FAIL_MIX_UNEXPECTED_LANE')
        return self.node(prefix+str(self.mixer_member),role_type='slider')
    def level(self,lane,expect):
        until=time.monotonic()+8;last='unknown'
        while time.monotonic()<until:
            n=self.level_node(lane)
            val=n.queryValue()
            v=val.currentValue
            if (val.minimumValue,val.maximumValue)==(0.,100.) and 0<=v<=100:
                last=round(v)
                if abs(v-expect)<0.001:return n
            time.sleep(.10)
        kind='VOICE' if lane=='Participant volume' else 'STREAM'
        print(f'GPUI_MIX_GAIN_NOT_CONFIRMED {kind} required={expect} last={last}',flush=True)
        raise LabError('FAIL_GPUI_DISPLAYED_GAIN_MISMATCH')
    def foreground_mixer(self):
        if (self.command('xdotool','getwindowfocus')!=self.window or
            self.command('xdotool','getwindowpid',self.window)!=str(self.proc.pid)):
            raise LabError('FAIL_GPUI_MIX_FOREGROUND_OWNER')
    def focused_lane(self,lane):
        deadline=time.monotonic()+3
        while time.monotonic()<deadline:
            self.foreground_mixer()
            if self.level_node(lane).getState().contains(pyatspi.STATE_FOCUSED):return
            time.sleep(.075)
        raise LabError('FAIL_GPUI_MIX_CONFIRMED_KEYBOARD_FOCUS')
    def set_level(self,lane,before,after):
        n=self.level(lane,before)
        self.foreground_mixer()
        if after in (0,100):
            if n.queryComponent().grabFocus() is not True:raise LabError('FAIL_GPUI_MIX_KEYBOARD_FOCUS')
            self.focused_lane(lane) # Requesting focus is not proof it reached this exact native slider.
            self.command('xdotool','key','Home' if after==0 else 'End')
        else:
            # Real pointer release, checked against the exact member, lane and owned window.
            b=n.queryComponent().getExtents(pyatspi.DESKTOP_COORDS)
            if b.width<100 or b.height<8:raise LabError('FAIL_GPUI_GAIN_VISIBLE_BOUNDS')
            x=b.x+round(b.width*after/100); y=b.y+b.height//2
            width,height=self.dimensions()
            if not (b.x<x<b.x+b.width and 0<=x<width and 0<=y<height):raise LabError('FAIL_GPUI_GAIN_POINT')
            self.command('xdotool','mousemove',str(x),str(y),'click','1')
        self.level(lane,after)
        if after in (0,100):self.focused_lane(lane) # The confirmed receipt must not remove focus.
    def verify_assisted_level(self):
        # No direct app state mutation: the native accessibility provider receives the normal range action.
        self.open_mix('Casey')
        lane='Participant volume';n=self.level(lane,40)
        self.foreground_mixer()
        if n.queryComponent().grabFocus() is not True:raise LabError('FAIL_GPUI_MIX_KEYBOARD_FOCUS')
        self.focused_lane(lane)
        n.queryValue().currentValue=41.
        self.level(lane,41);self.focused_lane(lane)
        # No second grabFocus: the same lane must receive the key after a real media receipt.
        self.command('xdotool','key','Left');self.level(lane,40);self.focused_lane(lane)
        self.close_mix()
        print('GPUI_VOICE_RANGE_ASSISTIVE_SET41_THEN_SAME_FOCUS_KEY40_ACKNOWLEDGED',flush=True)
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
