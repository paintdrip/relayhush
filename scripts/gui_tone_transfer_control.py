"""No-WebRTC transfer control for the same six private Pulse readers and fixed historical tone gates.

No real mic, system sink, user recording, GUI, account, network or candidate proof. Generated
samples go only to Unix sockets of three freshly created null-sink servers. Output is numeric only.
"""
import array
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time

import run_two_peer_media_lab as lab
from gui_mix_signal import trace,expected_tracks,ratios,check

def stimulus(levels):
    if (not isinstance(levels,dict) or not levels or not set(levels)<={400,700,900,1300} or
        any(type(n) is not int or not 0<=n<=100 for n in levels.values())):raise ValueError('unknown synthetic tone')
    return array.array('h',(round(sum(3100*n/100*math.sin(math.tau*f*i/48000) for f,n in levels.items()))
                            for i in range(4800))).tobytes()

def scope(root,role,env):
    socket=root/role/'pulse.sock'
    if (role not in ('a','b','c') or socket.resolve()!=socket or not socket.is_socket() or
        env.get('PULSE_SERVER')!='unix:'+str(socket) or (root/role).stat().st_mode&0o077):raise ValueError('non-private synthetic socket')
    names=lambda kind:{v['name'] for v in json.loads(subprocess.check_output(
        ['pactl','-f','json','list',kind],env=env,timeout=2))}
    if names('sinks')!={'micfeed','altfeed','out'} or names('sources')!={'micfeed.monitor','altfeed.monitor','out.monitor','mic','alt'}:
        raise ValueError('unexpected source or sink: refuse to read')

def writer_failed(error,stopping):
    return not (stopping and isinstance(error,BrokenPipeError))

def finish_player(thread,proc):
    thread.join(1)
    if thread.is_alive() or proc.poll() is None:raise lab.sfu.LabError('FAIL_PRIVATE_TONE_PLAYER_TEARDOWN')
    if proc.stdin:
        try:proc.stdin.close()
        except BrokenPipeError:
            # BufferedWriter.close flushes. We already deliberately stopped and reaped this
            # private playback child; EPIPE here is not an acquisition or numeric failure.
            pass

def run():
    if sys.platform!='linux' or sys.byteorder!='little':raise ValueError('requires private Linux s16le virtual sources')
    procs=[];threads=[];stop=threading.Event();fault=threading.Event()
    with tempfile.TemporaryDirectory(prefix='rh-transfer-',dir='/tmp') as name:
        root=Path(name)
        try:
            envs={r:lab.start_pulse(root,r,procs) for r in 'abc'}
            for role,env in envs.items():scope(root,role,env)
            cells={}
            def play(role,device,frequencies):
                key=role,device;cells[key]=stimulus(frequencies)
                p=lab.spawn(procs,['pacat','--playback','--raw','--rate=48000','--channels=1','--format=s16le',
                                  '--latency-msec=100','--device='+device],envs[role],root/role,stdin=subprocess.PIPE)
                def write():
                    try:
                        while not stop.is_set():p.stdin.write(cells[key]);p.stdin.flush()
                    except OSError as err:
                        if writer_failed(err,stop.is_set()):fault.set()
                th=threading.Thread(target=write,daemon=True);th.start();threads.append((th,p))
            for role,hz in zip('abc',(400,700,900)):play(role,'micfeed',{hz:100})
            play('a','out',{700:100,900:100,1300:100});play('b','out',{400:100,900:100,1300:100});play('c','out',{400:100,700:100})
            def read():
                pcm=lab.capture(root,envs,procs,include_fixture_inputs=True)
                return {role:{f:trace(data,f) for f in (400,700,900,1300)} for role,data in pcm.items()}
            time.sleep(.8);base=read();bad=0;worst=100.;highest=0.
            for phase,voice,stream in [('STEADY_1',100,100),('STEADY_2',100,100),('VOICE_40_STREAM_35',40,35),('VOICE_0_STREAM_35',0,35),('RESTORE',100,100)]:
                cells['a','out']=stimulus({700:100,900:voice,1300:stream});time.sleep(.8)
                got=read();observed=0
                for (r,f),n in {**expected_tracks(voice,stream),('a_input',400):100,('b_input',700):100}.items():
                    lo,hi=(0,.12) if n==0 else (.65,1.35) if n==100 else (.5*n/100,1.65*n/100)
                    vals=ratios(got[r][f],base[r][f])
                    if not check(got[r][f],base[r][f],lo,hi):bad+=1
                    if n==100 and vals:worst=min(worst,min(vals));highest=max(highest,max(vals))
                    observed+=1
                print(f'VIRTUAL_TONE_TRANSFER {phase} gates={observed} failed_to_here={bad}',flush=True)
            print(f'VIRTUAL_TONE_TRANSFER_TOTAL channels_checks=50 scored_tenths=500 out_of_range_rows={bad} unchanged_tenths_min={worst:.3f} max={highest:.3f} no_WebRTC_or_member_proof',flush=True)
            if bad:raise lab.sfu.LabError('FAIL_PRIVATE_TONE_CONTROL_NUMERIC')
        finally:
            original=sys.exc_info()[0] is not None
            stop.set();trouble=[]
            for proc in reversed(procs):
                try:lab.sfu.terminate_group(proc)
                except (OSError,lab.sfu.LabError) as err:trouble.append(err)
            for th,p in threads:
                try:finish_player(th,p)
                except (OSError,lab.sfu.LabError) as err:trouble.append(err)
            if fault.is_set():trouble.append(lab.sfu.LabError('FAIL_PRIVATE_TONE_WRITER'))
            if trouble:
                if original:print('VIRTUAL_TONE_TRANSFER_OTHER_IO_FAILED_ORIGINAL_FAILURE_RETAINED',flush=True)
                else:raise trouble[0]

if __name__=='__main__':run()
