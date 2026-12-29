"""Normal GPUI controls and in-memory energy of the two deliberately silent virtual outputs only."""
import os, re, stat, subprocess, threading, time
from pathlib import Path
import numpy as np
from run_sfu_loopback_lab import LabError, terminate_group
from run_two_peer_media_lab import spawn
from cue_score import grade,load_refs

ON='Звуки звонка: Вкл.'
OFF='Звуки звонка: Выкл.'
def focus_owner(a):
    expected=str(a.proc.pid)
    if a.command('xdotool','getwindowpid',a.window)!=expected:raise LabError('FAIL_CUE_X11_WINDOW_OWNER')
    a.command('xdotool','windowfocus','--sync',a.window)
    if a.command('xdotool','getwindowfocus','getwindowpid')!=expected:raise LabError('FAIL_CUE_X11_FOCUS_OWNER')

def restart_sound_off(a,desktop,root,env,procs):
    from gpui_fixture_controls import GpuiGui
    if a.role!='a' or a.root!=root/'a' or a.proc not in procs or a.xvfb not in procs:
        raise LabError('FAIL_CUE_RESTART_SCOPE')
    a.node('Другие способы входа');a.press('Настройки');a.press(ON);a.node(OFF)
    focus_owner(a);a.command('xdotool','key','ctrl+w')
    try: result=a.proc.wait(timeout=10)
    except subprocess.TimeoutExpired:raise LabError('FAIL_CUE_NORMAL_CLOSE_TIMEOUT') from None
    if result!=0:raise LabError('FAIL_CUE_NORMAL_CLOSE_STATUS')
    terminate_group(a.proc);terminate_group(a.xvfb)
    procs.remove(a.proc);procs.remove(a.xvfb)
    until=time.monotonic()+3
    while any(Path(x).exists() for x in ('/tmp/.X11-unix/X91','/tmp/.X91-lock')):
        if time.monotonic()>until:raise LabError('FAIL_CUE_PRIVATE_DISPLAY_DID_NOT_CLOSE')
        time.sleep(.05)
    a=GpuiGui('a',desktop,root,env,procs)
    a.node('Другие способы входа');a.press('Настройки');a.node(OFF);a.press('Назад');a.node('Другие способы входа')
    print('GPUI_CUE_OFF_SURVIVED_NORMAL_CLOSE_AND_NEW_MEMBER_PROCESS',flush=True)
    return a

class Monitor:
    def __init__(self,role,root,env,procs):
        parent=root/role;sock=parent/'pulse.sock'
        if (role not in ('a','b') or root.parent!=Path('/tmp') or not re.fullmatch(r'rhgui-dm-[a-zA-Z0-9_-]+',root.name)
            or env.get('PULSE_SERVER')!='unix:'+str(sock) or env.get('XDG_RUNTIME_DIR')!=str(parent)
            or not all(p.is_dir() and not p.is_symlink() and p.stat().st_uid==os.geteuid() and stat.S_IMODE(p.stat().st_mode)==0o700 for p in (root,parent))
            or not stat.S_ISSOCK(sock.lstat().st_mode) or sock.lstat().st_uid!=os.geteuid()):
            raise LabError('FAIL_CUE_MONITOR_NOT_FIXED_PRIVATE_OWNER')
        self.p=spawn(procs,['/usr/bin/pacat','--record','--server='+env['PULSE_SERVER'],'--device=out.monitor',
                             '--raw','--format=s16le','--rate=24000','--channels=1','--latency-msec=40'],env,parent,stdout=subprocess.PIPE)
        self.data=bytearray();self.armed=threading.Event();self.failed=threading.Event();self.stopping=threading.Event()
        def read():
            try:
                while True:
                    b=os.read(self.p.stdout.fileno(),4096)
                    if not b:
                        if not self.stopping.is_set():self.failed.set()
                        return
                    if len(self.data)+len(b)>24000*2*15:self.failed.set();return
                    self.data.extend(b)
                    if len(self.data)>=4800:self.armed.set()
            except OSError:self.failed.set()
        self.t=threading.Thread(target=read,daemon=True);self.t.start()
    def close(self):
        self.stopping.set();terminate_group(self.p);self.t.join(timeout=2)
        self.p.stdout.close()
        if self.t.is_alive():self.failed.set()

def measure(root,envs,procs,refs,label,wanted,action):
    monitors={};opened=time.monotonic()
    try:
        for r in ('a','b'):monitors[r]=Monitor(r,root,envs[r],procs)
        while not all(m.armed.is_set() for m in monitors.values()):
            if time.monotonic()-opened>6 or any(m.failed.is_set() for m in monitors.values()):raise LabError('FAIL_CUE_TWO_MONITORS_ARMING')
            time.sleep(.015)
        action();time.sleep(1.05)
    finally:
        for m in monitors.values():
            m.close();procs.remove(m.p)
    if time.monotonic()-opened>15:raise LabError('FAIL_CUE_ACTION_EXCEEDED_MEASUREMENT')
    for role,expected in [('a',wanted),('b',None)]:
        m=monitors[role]
        if m.failed.is_set() or len(m.data)%2:raise LabError('FAIL_CUE_PRIVATE_MONITOR_WINDOW')
        try:score,gain=grade(np.frombuffer(m.data,dtype='<i2'),refs,expected)
        except ValueError:raise LabError('FAIL_CUE_OUTPUT_'+label+'_'+role.upper()) from None
        print(f'GPUI_CUE_{label}_{role.upper()}_EXPECTED_{(expected or "silent").upper()} corr_permille={round(score*1000)} gain_permille={round(gain*1000)}',flush=True)

def exercise(clients,envs,procs,root):
    a,b=clients['a'],clients['b']; refs=load_refs(Path(__file__).resolve().parent.parent/'known-cues')
    b.verify_named_capture(False)
    def step(tag,name,callback):
        measure(root,envs,procs,refs,tag,name,callback)
        b.verify_named_capture(False)
    def setting(now,after):
        a.press('Настройки');a.press(now);a.node(after);a.press('Назад')
    step('RESTARTED_OFF',None,a.unmute)
    setting(OFF,ON);a.node('Выключить микрофон')
    step('ONE','mute',a.mute);step('TWO','unmute',a.unmute)
    def deafen():
        a.press('Выключить звук');a.node('Включить звук');a.verify_named_capture(False)
    def undeafen():
        a.press('Включить звук');a.node('Включить микрофон');a.verify_named_capture(False)
    step('THREE','deafen',deafen);step('FOUR','undeafen',undeafen)
    setting(ON,OFF);a.node('Включить микрофон')
    step('SWITCHED_OFF',None,a.unmute);a.mute()
