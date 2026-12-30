"""Private offline utterances only. No human audio or generated/captured audio is exported."""
import io
import math
import os
from pathlib import Path
import stat
import subprocess as sp
import tempfile
import wave

RATE=48000
TEXT={'a':'Seven paper cups. A green ladder by the gate.',
      'b':'Quiet winter boots. Four boxes under the chair.',
      'c':'Marble tiles. A yellow scarf beside the door.'}
BANDS=((190,315),(475,565),(1020,1150),(1530,1800),(1850,2100),
       (2140,2480),(2550,2920),(3000,3500),(3600,4350),(4500,5600))


def features(raw):
    import numpy as np
    if not isinstance(raw,bytes) or len(raw)%2 or not 32000<=len(raw)<=RATE*2*12:
        raise ValueError('incomplete or oversized private utterance')
    pcm=np.frombuffer(raw,dtype='<i2').astype(float)
    frames=np.lib.stride_tricks.sliding_window_view(pcm,960)[::480]
    win=np.hanning(960);fft=np.abs(np.fft.rfft(frames*win,n=1024,axis=1))**2
    hz=np.fft.rfftfreq(1024,1/RATE)
    # Exclude every original 400/700/900/1300 tone neighborhood. The original
    # fine-frequency assertions still run independently and can never be rescued here.
    amps=np.stack([np.sqrt(2*fft[:,(hz>=lo)&(hz<=hi)].sum(axis=1)/(1024*(win@win)))
                   for lo,hi in BANDS],axis=1)
    above=np.maximum(0,amps-np.quantile(amps,.12,axis=0)-4.)
    return np.log1p(above/15.),above


def match(reference,captured):
    import numpy as np
    x,_=features(reference);y,amps=features(captured);n=len(x)
    if n<30 or n>550:raise ValueError('unknown template duration')
    if len(y)<n:return {'score':0.,'foil':0.,'band_level':0.,'offset_ms':-1,'hit':False}
    x=x-x.mean(axis=0);norm=float(np.linalg.norm(x))
    if norm<2.:raise ValueError('template has no speech pattern')
    ref=x/norm;foil=ref[::-1];best,bad,at=-1.,0.,0
    for i in range(len(y)-n+1):
        segment=y[i:i+n];seg=segment-segment.mean(axis=0)
        e=float(np.linalg.norm(seg))
        if e<2.:continue
        score=float(np.sum(ref*seg))/e
        bad=max(bad,float(np.sum(foil*seg))/e)
        if score>best:best,at=score,i
    best=max(0.,best);level=float(np.percentile(amps[at:at+n].max(axis=1),85))
    return {'score':best,'foil':bad,'band_level':level,'offset_ms':at*10,
            'hit':best>=.61 and best-bad>=.16 and level>=14.}


def section_matches(reference,captured):
    """Where did each fixed third of this *same* private utterance appear? Diagnostic only."""
    if not isinstance(reference,bytes) or len(reference)%2 or not 3*32000<=len(reference)<=5*RATE*2:
        raise ValueError('incomplete or oversized private three-part template')
    samples=len(reference)//2;out=[]
    for i in range(3):
        start=i*samples//3;stop=(i+1)*samples//3
        row=match(reference[2*start:2*stop],captured)
        # Compare arrival to the beginning of each slice: complete unwarped
        # speech produces approximately the same lag in all three entries.
        lag=row['offset_ms']-round(start*1000/RATE) if row['hit'] else None
        out.append({'hit':row['hit'],'score':row['score'],'foil':row['foil'],'lag_ms':lag})
    return out


def phrase(role):
    import numpy as np
    if role not in TEXT:raise ValueError('unknown invented speaker')
    process=sp.run(['espeak-ng','--stdout','-v','en-us' if role=='a' else 'en-gb','-s','167',TEXT[role]],
                   capture_output=True,timeout=10)
    if process.returncode or not 12000<=len(process.stdout)<=1000000:raise ValueError('no bounded local speech')
    with wave.open(io.BytesIO(process.stdout)) as w:
        rate=w.getframerate()
        if w.getnchannels()!=1 or w.getsampwidth()!=2 or not 12000<=rate<=48000:raise ValueError('unexpected local TTS format')
        signal=np.frombuffer(w.readframes(rate*6),dtype='<i2').astype(float)
    if not rate*.5<=len(signal)<=rate*4.9:raise ValueError('unexpected private phrase duration')
    x=np.arange(len(signal));points=np.arange(0,len(signal)-1,rate/RATE)
    signal=np.interp(points,x,signal)
    peak=np.max(np.abs(signal))
    if peak<32:raise ValueError('local TTS was silent')
    return (signal*(10000./peak)).astype('<i2').tobytes()


def while_both_open(root,envs,processes,clients,*,supplemental):
    from run_sfu_loopback_lab import LabError
    try:
        # Only passively inspect the already-enabled two normal GUI mics.
        # This routine never clicks, opens, changes a subscription or unmutes.
        for member in clients:member.verify_named_capture(True)
        verify(root,envs,processes)
    except (LabError,ValueError,OSError,RuntimeError,ImportError,sp.SubprocessError) as err:
        if not supplemental:raise
        # No message from a subprocess, local path, account or source leaves the runner.
        print('GUI_SPEECH_SUPPLEMENTAL_' +
              ('DIFFERENT_OR_ABSENT_SHAPE' if str(err).startswith('FAIL_GUI_SPEECH_TRACK_SHAPE_') else 'UNKNOWN')+
              '_ORIGINAL_FAILURE_RETAINED',flush=True)


def check_scope(root,envs):
    from run_sfu_loopback_lab import LabError
    root=Path(root)
    if (set(envs) not in ({'a','b'},{'a','b','c'}) or root.parent!=Path('/tmp') or
        not root.name.startswith('rhgui-') or root.resolve()!=root or
        root.stat().st_uid!=os.geteuid() or root.stat().st_mode&0o077):
        raise LabError('FAIL_GUI_SPEECH_PRIVATE_SCOPE')
    for role,env in envs.items():
        sock=root/role/'pulse.sock'
        if env.get('PULSE_SERVER')!='unix:'+str(sock) or not stat.S_ISSOCK(sock.lstat().st_mode) or sock.stat().st_uid!=os.geteuid():
            raise LabError('FAIL_GUI_SPEECH_PRIVATE_PULSE')


def quarter_level(sample):
    """Fixed -12.04 dB synthetic stimulus; do not normalize it back to full level."""
    import array
    import sys
    if not isinstance(sample, bytes) or len(sample)%2 or not 32000<=len(sample)<=5*RATE*2:
        raise ValueError('bad private quiet stimulus')
    source=array.array('h');source.frombytes(sample)
    if sys.byteorder!='little':source.byteswap()
    result=array.array('h',(int(value/4) for value in source))
    if sys.byteorder!='little':result.byteswap()
    return result.tobytes()


def acquire(root,envs,processes,sender,*,delivery_clock=None,prearmed=None,quiet_input=False):
    import run_two_peer_media_lab as lab
    from run_sfu_loopback_lab import LabError,terminate_group
    check_scope(root,envs)
    if sender not in envs or sender not in TEXT:raise LabError('FAIL_GUI_SPEECH_PRIVATE_SCOPE')
    sample=phrase(sender)
    if type(quiet_input) is not bool:raise LabError('FAIL_PRIVATE_QUIET_INPUT_SCOPE')
    if quiet_input:sample=quarter_level(sample)
    seconds=math.ceil(1.25+len(sample)/(2*RATE)+1.2)
    with tempfile.TemporaryFile(dir=root) as original:
        # This is solely our invented input, never a captured recording.
        original.write(bytes(int(1.25*2*RATE))+sample);original.seek(0)
        if delivery_clock is not None:delivery_clock.begin()
        talk=lab.spawn(processes,['pacat','--playback','--raw','--rate=48000','--channels=1',
                                 '--format=s16le','--device=micfeed','--latency-msec=100'],
                       envs[sender],root/sender,stdin=original)
        try:
            pcm=(lab.capture(root,envs,processes,seconds=seconds,include_fixture_inputs=True,delivery_clock=delivery_clock)
                 if prearmed is None else prearmed.finish())
            if talk.wait(timeout=3)!=0:raise LabError('FAIL_GUI_SPEECH_FIXTURE_PLAYBACK')
        finally:
            terminate_group(talk);processes.remove(talk)
    return sample,pcm


def verify(root,envs,processes):
    from run_sfu_loopback_lab import LabError
    check_scope(root,envs)
    for sender in ('a','b'):
        sample,pcm=acquire(root,envs,processes,sender)
        # One invented voice at a time: its occupied source and both independent
        # listeners. We never touch mic/track/subscription/gain or repeat a failed phase.
        expected=[sender+'_input']+[r for r in envs if r!=sender]
        outcomes=[]
        for r in expected:
            row=match(sample,pcm[r]);ok=row['hit'];outcomes.append(ok)
            print(f'GUI_SPEECH_SHAPE_{sender.upper()}_TO_{r.upper()} score={row["score"]:.2f} '
                  f'reversed_foil={row["foil"]:.2f} band_level={row["band_level"]:.0f} hit={int(ok)}',flush=True)
        if not all(outcomes):raise LabError('FAIL_GUI_SPEECH_TRACK_SHAPE_'+sender.upper())
    print('GUI_SPEECH_TWO_DIFFERENT_OFFLINE_PHRASES_CONFIRMED_AT_OTHER_RECEIVERS_NOT_HUMAN_OR_WAN',flush=True)
