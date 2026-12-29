"""Disposable no-WebRTC control for the existing private output-monitor observer.
Records only two generator-owned null sinks. No member binary, SFU, coturn,
network service, mic, physical device, credentials, samples or file exports."""
import argparse
import json
import os
from pathlib import Path
import stat
import subprocess as sp
import tempfile
import threading
import time

from gui_capture_clock import DeliveryClock
import gui_speech_witness as speech
import run_sfu_loopback_lab as sfu
import run_two_peer_media_lab as lab

CASES=(('BOTH_WARM',()),('A_STOPPED',('a',)),('B_STOPPED',('b',)),('BOTH_STOPPED',('a','b')))
ROLES=('a','b')
LEAD=1.25
def need(test):
    if not test:raise ValueError('Unconfirmed fixed control')
def owned_output(sinks,streams,pid,warm):
    need(type(pid) is int and pid>1 and type(warm) is bool and type(sinks) is list and type(streams) is list)
    out=[s for s in sinks if s.get('name')=='out']
    need(len(out)==1 and type(out[0].get('index')) is int and 0<=out[0]['index']<128)
    need(len(streams)==int(warm))
    for st in streams:
        need(st.get('sink')==out[0]['index'] and st.get('properties',{}).get('application.process.id')==str(pid) and
             (st.get('corked') is False or st.get('corked')=='no'))
    state={'IDLE':0,'RUNNING':1,'SUSPENDED':2}.get(out[0].get('state'))
    need(state is not None)
    return state

def scope(root,envs):
    speech.check_scope(root,envs)
    need(set(envs)==set(ROLES))
    for r in ROLES:
        p=root/r; cfg=p/'client.conf';sock=p/'pulse.sock'
        need(p.resolve()==p and p.stat().st_uid==os.geteuid() and not p.stat().st_mode&0o077 and
             envs[r]['PULSE_SERVER']=='unix:'+str(sock) and stat.S_ISSOCK(sock.lstat().st_mode) and
             envs[r]['PULSE_CLIENTCONFIG']==str(cfg) and cfg.resolve()==cfg and
             cfg.is_file() and cfg.stat().st_uid==os.geteuid() and not cfg.stat().st_mode&0o077 and
             cfg.stat().st_size==len(b'autospawn = no\n') and cfg.read_bytes()==b'autospawn = no\n')

def snapshot(e,p,warm):
    def listed(kind):
        proc=sp.run(['/usr/bin/pactl','-f','json','list',kind],stdin=sp.DEVNULL,stdout=sp.PIPE,
                    stderr=sp.DEVNULL,env=e,cwd=e['HOME'],timeout=2,check=True)
        need(len(proc.stdout)<=196608)
        return json.loads(proc.stdout)
    return owned_output(listed('sinks'),listed('sink-inputs'),p.pid,warm)

def play(group,e,inp):
    return lab.spawn(group,['/usr/bin/pacat','--playback','--raw','--rate=48000','--channels=1',
                            '--format=s16le','--device=out','--latency-msec=100'],e,e['HOME'],stdin=inp)

def one_case(label,stopped,original):
    need((label,stopped) in CASES)
    with tempfile.TemporaryDirectory(prefix='rhgui-',dir='/tmp') as tmp:
        root=Path(tmp);owned=[];talk=[];writing=None;cancel=threading.Event()
        try:
            envs={r:lab.start_pulse(root,r,owned) for r in ROLES}
            scope(root,envs)
            with open('/dev/zero','rb') as zeros:
                keep={r:play(owned,envs[r],zeros) for r in ROLES}
            time.sleep(2.)
            for r in ROLES:
                need(keep[r].poll() is None)
                snapshot(envs[r],keep[r],True)
            for r in stopped:sfu.terminate_group(keep[r])
            # Identical settling interval for every arm, before the observation.
            time.sleep(6.)
            states={r:snapshot(envs[r],keep[r],r not in stopped) for r in ROLES}
            # The product observer found a RUNNING, uncorked output *before*
            # starting its speech player in both failed Listen cases. Recreate
            # that stronger condition: resume only silence BEFORE recording.
            resumed={}
            with open('/dev/zero','rb') as zeros:
                for r in stopped:
                    resumed[r]=time.monotonic();keep[r]=play(owned,envs[r],zeros)
            time.sleep(.35)
            visible={r:snapshot(envs[r],keep[r],True) for r in ROLES}
            need(all(v==1 for v in visible.values()))
            clock=DeliveryClock(time.monotonic());launches={};fault=[]
            ages={r:round(1000*(clock.origin-resumed[r])) if r in resumed else -1 for r in ROLES}
            need(all(v==-1 or 300<=v<=650 for v in ages.values()))
            print(f'VIRTUAL_CONTROL_START {label} before_a={states["a"]} before_b={states["b"]} '+
                  f'now_a={visible["a"]} now_b={visible["b"]} a_resume_age_ms={ages["a"]} b_resume_age_ms={ages["b"]} only_owned_null_sinks',flush=True)
            def simultaneous_identical_players():
                try:
                    if cancel.wait(max(0,clock.origin+LEAD-time.monotonic())):return
                    for r in ROLES:
                        # Two independent seekable handles initialized from the SAME
                        # immutable, invented source. No microphone or recorded audio.
                        with tempfile.TemporaryFile(dir=root/r) as inp:
                            inp.write(original);inp.seek(0)
                            launches[r]=round((time.monotonic()-clock.origin)*1000)
                            play(talk,envs[r],inp)
                except (ValueError,OSError,sp.SubprocessError):
                    fault.append(True)
            writing=threading.Thread(target=simultaneous_identical_players,daemon=True);writing.start()
            # Original monitor invocation, same bounded six-second capture and
            # same whole/section matcher. No extra recorder/wait in front of it.
            received=lab.capture(root,envs,owned,seconds=6,delivery_clock=clock)
            writing.join(3)
            need(not writing.is_alive() and not fault and set(launches)==set(ROLES) and len(talk)==2 and
                 all(1220<=at<=1500 for at in launches.values()) and max(launches.values())-min(launches.values())<=90)
            for player in talk:need(player.wait(timeout=3)==0)
            rows={}
            for r in ROLES:
                raw=received[r];need(len(raw)==6*96000)
                row=speech.match(original,raw);parts=speech.section_matches(original,raw)
                timings=clock.summary(r,len(raw));need(timings is not None)
                values=' '.join(f'p{i}={int(p["hit"])}/{p["score"]:.2f}/'+(str(p['lag_ms']) if p['lag_ms'] is not None else 'NA')
                                for i,p in enumerate(parts,1))
                print(f'VIRTUAL_CONTROL_SAME_FILE {label} {r} player_ms={launches[r]} first_bytes_ms={timings[1]} '+
                      f'full_ms={timings[4]} whole={row["score"]:.2f} foil={row["foil"]:.2f} hit={int(row["hit"])} '+values,flush=True)
                rows[r]=bool(row['hit'])
            return rows
        finally:
            cancel.set()
            if writing is not None:writing.join(3)
            for p in reversed(talk+owned):sfu.terminate_group(p)

def prearmed_case(label,stopped,original):
    # Independent fresh pair and SAME file/timing as ordinary observer. The only
    # acquisition change is opening ONE continuous capture while the sinks are idle.
    from gui_ready_capture import ContinuousCapture
    need((label,stopped) in CASES)
    with tempfile.TemporaryDirectory(prefix='rhgui-',dir='/tmp') as tmp:
        root=Path(tmp);owned=[];reader=None
        try:
            envs={r:lab.start_pulse(root,r,owned) for r in ROLES};scope(root,envs)
            with open('/dev/zero','rb') as zeros: keep={r:play(owned,envs[r],zeros) for r in ROLES}
            time.sleep(2.)
            for r in ROLES:need(snapshot(envs[r],keep[r],True)==1)
            for r in stopped:sfu.terminate_group(keep[r])
            stopped_at=time.monotonic();time.sleep(3.)
            for r in ROLES:snapshot(envs[r],keep[r],r not in stopped)
            reader=ContinuousCapture(root,envs,seconds=10,inputs=False);ready=reader.arm()
            # Same six seconds off, no extra delay after the restart. Reject an unready
            # instrument rather than postponing speech until the analysis can recover it.
            target=stopped_at+6.;need(ready<target);time.sleep(max(0,target-time.monotonic()))
            edge=time.monotonic();need(0<=edge-target<=.15)
            with open('/dev/zero','rb') as zeros:
                for r in stopped:keep[r]=play(owned,envs[r],zeros)
            time.sleep(.35)
            for r in ROLES:need(snapshot(envs[r],keep[r],True)==1)
            start=time.monotonic();need(.30<=start-edge<=.65)
            time.sleep(max(0,start+LEAD-time.monotonic()));players={};at={}
            for r in ROLES:
                with tempfile.TemporaryFile(dir=root/r) as inp:
                    inp.write(original);inp.seek(0);at[r]=time.monotonic();players[r]=play(owned,envs[r],inp)
            need(all(1.22<=v-start<=1.50 for v in at.values()) and max(at.values())-min(at.values())<=.09)
            raw=reader.finish();rows=[]
            for r in ROLES:
                need(players[r].wait(timeout=3)==0);row=speech.match(original,raw[r]);parts=speech.section_matches(original,raw[r]);clock=reader.clock.summary(r,len(raw[r]))
                ok=row['hit'] and row['score']>=.90 and all(v['hit'] and v['score']>=.85 for v in parts)
                print(f'VIRTUAL_PREARMED_CONTROL {label} {r} ready_before_resume_ms={round((edge-ready)*1000)} player_after_resume_ms={round((at[r]-edge)*1000)} first_bytes_ms={clock[1]} '+
                      f'whole={row["score"]:.2f} parts='+','.join(f'{v["score"]:.2f}' for v in parts)+f' ok={int(ok)}',flush=True)
                rows.append(ok)
            return all(rows)
        finally:
            if reader is not None:reader.close()
            for p in reversed(owned):sfu.terminate_group(p)

def run(host):
    sfu.require_isolation(host,'loopback')
    old=os.umask(0o077)
    try:
        # --stdout only; no OS sound device is used by the speech generator.
        original=speech.phrase('b')
        need(32000*3<=len(original)<=48000*2*4.5)
        for ms in (0,10,20,30,40,60):
            shortened=original[96*ms:]+bytes(96000)
            row=speech.match(original,shortened)
            print(f'FILE_ONLY_ALIGNMENT_CONTROL removed_ms={ms} whole={row["score"]:.2f} hit={int(row["hit"])}',flush=True)
        outcomes=[one_case(label,stopped,original) for label,stopped in CASES]
        misses=sum(not v for result in outcomes for v in result.values())
        print(f'VIRTUAL_OUTPUT_OBSERVER_CONTROL_COMPLETE fresh_cases=4 same_file_observations=8 original_misses={misses} no_product_or_RTC',flush=True)
        prearmed=[prearmed_case(label,stopped,original) for label,stopped in CASES]
        print(f'VIRTUAL_FIXED_PREARMED_CONTROL_COMPLETE pairs={len(prearmed)} strict_good={sum(prearmed)} no_product_no_RTC',flush=True)
        return 1 if misses or not all(prearmed) else 0
    finally:os.umask(old)
if __name__=='__main__':
    a=argparse.ArgumentParser(description=__doc__);a.add_argument('--host-inode',required=True,type=int)
    args=a.parse_args()
    try:raise SystemExit(run(args.host_inode))
    except (sfu.LabError,ValueError,OSError,TypeError,KeyError,sp.SubprocessError):
        raise SystemExit('FAIL_CONTROL_UNKNOWN_OR_NONPRIVATE_SOURCE_NO_RESULT') from None
