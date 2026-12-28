"""Actual native GPUI mixer fixture. No private state writes, simulated ACKs or other windows."""
import time
import pyatspi
from gpui_fixture_controls import GpuiGui
from run_native_gui_voice_lab import LabError

class NativeMix(GpuiGui):
    gpui_mix=True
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
