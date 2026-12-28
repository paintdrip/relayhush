#!/usr/bin/env python3
"""Measure four production local cues on a dedicated local virtual output, never system audio."""
import argparse, os, subprocess, tempfile, time
from pathlib import Path
import numpy as np


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--test-bin', required=True, type=Path)
    binary=parser.parse_args().test_bin.resolve(strict=True)
    with tempfile.TemporaryDirectory(prefix='relayhush-cues-') as tmp:
        root=Path(tmp)
        # Native protocol is only this 0700 directory's Unix socket; no hardware, TCP or user config.
        env={**os.environ, 'HOME': tmp, 'XDG_RUNTIME_DIR': tmp, 'PULSE_RUNTIME_PATH': tmp,
             'PULSE_SERVER': 'unix:'+str(root/'pulse.sock'), 'PULSE_SINK': 'relayhush_private_cues',
             'PULSE_COOKIE': str(root/'cookie'), 'RELAYHUSH_ISOLATED_CUE_LAB':'1','RH_CUE_FIXTURE':tmp}
        (root/'client.conf').write_text('autospawn = no\n')
        env.update(PULSE_CLIENTCONFIG=str(root/'client.conf'), PULSE_STATE_PATH=tmp, DBUS_SYSTEM_BUS_ADDRESS='unix:path='+str(root/'no-system-bus'), DBUS_SESSION_BUS_ADDRESS='unix:path='+str(root/'no-session-bus'))
        conf=root/'private.pa'
        conf.write_text('.fail\nload-module module-null-sink sink_name=relayhush_private_cues format=s16le rate=24000 channels=1 channel_map=mono\n'
                        'set-default-sink relayhush_private_cues\n'
                        f'load-module module-native-protocol-unix socket={root/"pulse.sock"} auth-anonymous=1\n')
        daemon=subprocess.Popen(['/usr/bin/pulseaudio','-n','-F',str(conf),'--daemonize=no','--use-pid-file=no','--exit-idle-time=-1','--disable-shm=yes','--log-target=stderr'],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
        rec=None
        def pactl(*cmd):
            return subprocess.run(['/usr/bin/pactl',*cmd],env=env,capture_output=True,text=True,timeout=3)
        try:
            for _ in range(60):
                if (root/'pulse.sock').is_socket() and pactl('info').returncode==0: break
                if daemon.poll() is not None: raise RuntimeError('private sound server exited')
                time.sleep(.1)
            else: raise RuntimeError('private audio socket unavailable; not falling back to default audio')
            for category, expected in [('sinks','relayhush_private_cues'),('sources','relayhush_private_cues.monitor')]:
                rows=pactl('list','short',category);rows.check_returncode()
                assert [l.split('\t')[1] for l in rows.stdout.splitlines()]==[expected], 'not a private one-sink fixture'
            with open(root/'monitor.pcm','wb') as output:
                rec=subprocess.Popen(['/usr/bin/parec','--raw','--device=relayhush_private_cues.monitor','--rate=24000','--channels=1','--format=s16le','--latency-msec=35'],env=env,stdout=output,stderr=subprocess.DEVNULL)
                # A null sink initially starts with a long idle buffer. Start the actions only
                # after actual samples arrive on our named virtual monitor (never a timed guess).
                for _ in range(120):
                    if rec.poll() is not None: raise RuntimeError('private monitor exited')
                    if os.fstat(output.fileno()).st_size >= 2*6000: break
                    time.sleep(.05)
                else: raise RuntimeError('private monitor produced no initial samples')
                subprocess.run([binary,'--ignored','--exact','isolated_linux_dispatcher','--test-threads=1','--nocapture'],env=env,check=True,timeout=12)
                time.sleep(.5)
                rec.terminate();rec.wait(timeout=3);rec=None
            signal=np.fromfile(root/'monitor.pcm',dtype='<i2').astype('float64')
            refs=[np.fromfile(root/(s+'.pcm'),dtype='<i2').astype('float64') for s in ('mute','unmute','deafen','undeafen')]
            if len(signal)<24000 or len(signal)>14*24000: raise AssertionError('unexpected monitor duration')
            energy=np.concatenate(([0.],np.cumsum(signal*signal)))
            mask=np.ones(len(signal), dtype=bool)
            prior=-1;results=[]
            for name, ref in zip(('mute','unmute','deafen','undeafen'),refs):
                n=len(ref);size=1<<(len(signal)+n-1).bit_length()
                correlation=np.fft.irfft(np.fft.rfft(signal,size)*np.conj(np.fft.rfft(ref,size)),size)[:len(signal)-n+1]
                denominator=np.sqrt(np.maximum(1.,(energy[n:]-energy[:-n])*(ref@ref)))
                normalized=correlation/denominator
                index=int(normalized.argmax());score=float(normalized[index])
                results.append((name,index,score,prior))
                mask[max(0,index-240):min(len(mask),index+n+240)]=False
                prior=index+n
                print(f'LOCAL_CUE {name}: measured private monitor correlation={score:.3f} offset={index/24000:.3f}s')
            for name,index,score,previous in results:
                assert index>previous and score>=.95,f'{name} missing or out of order: correlation {score:.3f}'
            if np.mean(signal[mask]**2)>max(1.,np.mean(signal**2)*.012): raise AssertionError('unexpected extra signal during disabled/quiet windows')
            print('LOCAL_CUES_REAL_PULSE_PASS four actual separately rendered original waveforms; disabled/quiet intervals silent; virtual sink, not physical Windows audio')
        finally:
            for child in (rec,daemon):
                if child is not None and child.poll() is None:
                    child.terminate()
                    try: child.wait(timeout=3)
                    except subprocess.TimeoutExpired: child.kill();child.wait()


if __name__=='__main__': main()
