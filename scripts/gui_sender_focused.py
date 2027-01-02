"""One private three-window synthetic comparison; no identifiers or samples output."""
import array
import json
import math
import re
import time
from pathlib import Path
from statistics import median

from gui_capture_clock import DeliveryClock
from gui_mix_bracket import checked_tenths
from gui_mix_signal import trace
from gui_sender_stats import checked_result
from run_sfu_loopback_lab import LabError

PHASES=('BEFORE_B_DEAFEN','AFTER_B_DEAFEN','AFTER_A_REPUBLISH')
READERS=('a','a_input','a_remap','c','c_input')
SAMPLES=96000
BYTES=2*SAMPLES

def exact_scope(rows, accounts):
    """Only three exact authenticated synthetic identities; retain in memory."""
    if not isinstance(rows,list) or len(rows)!=3 or not all(isinstance(p,dict) for p in rows):
        return None
    if set(accounts)!=set('abc') or len(set(accounts.values()))!=3:
        return None
    result={}
    for role,uid in accounts.items():
        if type(uid) is not int or uid<=0:return None
        peers=[p for p in rows if isinstance(p.get('identity'),str) and
               re.fullmatch(r'user-'+str(uid)+r'\.[0-9a-f]{32}',p['identity'])]
        if len(peers)!=1:return None
        p=peers[0]
        if p.get('state') not in ('ACTIVE',2):return None
        tracks=p.get('tracks')
        if not isinstance(tracks,list) or len(tracks)>8 or not all(isinstance(t,dict) for t in tracks):return None
        mics=[t for t in tracks if t.get('source') in ('MICROPHONE',2)]
        if len(mics)>1:return None
        if any(not isinstance(t.get('sid'),str) or not 1<=len(t['sid'])<=128
               or type(t.get('muted',False)) is not bool for t in mics):return None
        result[role]=(p['identity'],tuple((t['sid'],t.get('muted',False)) for t in mics))
    return result

def valid_phase(current, previous, phase):
    if current is None or phase not in PHASES:return False
    def open_mic(role):return len(current[role][1])==1 and not current[role][1][0][1]
    if not open_mic('a') or not open_mic('c'):return False
    if phase==PHASES[0]:return previous is None and open_mic('b')
    if previous is None or any(current[r][0]!=previous[r][0] for r in 'abc'):return False
    if open_mic('b') or current['c']!=previous['c']:return False
    if phase==PHASES[1]:return current['a']==previous['a']
    return current['b']==previous['b'] and current['a'][1][0][0]!=previous['a'][1][0][0]

def tightly_covered(clock, timing, sender, receiver,sender_timing):
    if not timing or not sender or not receiver or sender_timing is None:return False
    if not (0<=sender_timing[0]<=200 and 0<=sender_timing[1]<=250):return False
    ack,elapsed,tail=timing
    if not (0<=ack<=200 and 1850<=elapsed<=2300 and 0<=tail<=250):return False
    if not (1850<=sender['elapsed_ms']<=2300 and 1850<=sender['duration_ms']<=2300
            and abs(sender['duration_ms']-elapsed)<=200):return False
    if not (receiver['same']==receiver['pub']==receiver['sub']==receiver['enabled']==1
            and receiver['muted']==0 and receiver['packets']>0 and receiver['bytes']>0
            and receiver['rms_ppm']>0 and receiver['concealed']>=0
            and receiver['inserted']>=0 and receiver['removed']>=0
            and 1850<=receiver['duration_ms']<=2300 and abs(receiver['duration_ms']-elapsed)<=200):return False
    for role in READERS:
        row=clock.summary(role,BYTES)
        if row is None:return False
        start,first,first100,firstsec,full,gap=row
        if not (0<=start<=200 and start<=first<=350 and first<=first100<=500
                and 800<=firstsec-start<=1300 and 1800<=full-start<=2300 and gap<=350):return False
    return True

def pcm_summary(raw):
    if len(raw)!=BYTES:return None
    values=array.array('h');values.frombytes(raw)
    rms=round(math.sqrt(sum(v*v for v in values)/len(values))/32768*1_000_000)
    carrier=trace(raw,400)
    return (rms,round(min(carrier)),round(median(carrier)),round(max(carrier)))

def private_json(path,limit):
    if path.is_symlink() or not path.is_file() or not 0<path.stat().st_size<=limit:return None
    try:return json.loads(path.read_text(encoding='ascii'))
    except (OSError,ValueError,TypeError):return None

def measure(lab,root,envs,processes,observer):
    """Exactly two seconds per active reader; no B silent reader extends the bracket."""
    clock=DeliveryClock(time.monotonic(),on_delivery=observer.primary_delivery)
    with observer.capture():
        raw=lab.capture(root,{'a':envs['a'],'c':envs['c']},processes,seconds=2,
                         include_fixture_inputs=True,witness_named_mics=True,delivery_clock=clock)
    sample=observer.latest
    if not sample:return None
    # Wait only for bounded completion of this interval's existing witnesses.
    # No extra recording, no sender/receiver IDs or internal raw stats printed.
    directory=root/'a'
    seq=sample['sender_seq']
    until=time.monotonic()+1.0
    while time.monotonic()<until and not (directory/f'sender-{seq}-result').is_file():
        time.sleep(.025)
    result=observer.summary(sample=sample)
    if not result:return None
    timing,rows=result
    ack=directory/f'sender-{seq}-ack'
    sender=checked_result(private_json(directory/f'sender-{seq}-result',512),seq) if (
        ack.is_file() and not ack.is_symlink() and ack.stat().st_size==1 and ack.read_bytes()==b'1') else None
    decoder_path=sample['file'].with_name(sample['file'].name.removesuffix('result')+'decoded-tenths')
    decoder=private_json(decoder_path,1000)
    decoded=checked_tenths(decoder.get('a')) if isinstance(decoder,dict) and set(decoder)=={'a','b'} else None
    if any(sample.get(k) is None for k in ('sender_ack','sender_tail','start','end')):return None
    sender_timing=(round(1000*(sample['sender_ack']-sample['start'])),
                   round(1000*(sample['sender_tail']-sample['end'])))
    if not tightly_covered(clock,timing,sender,rows['a'],sender_timing) or not decoded or not 8<=decoded[0]<=10:return None
    pcm={r:pcm_summary(raw[r]) for r in ('a_input','a_remap','a','c')}
    if any(v is None for v in pcm.values()) or any(pcm[r][2]<40 for r in ('a_input','a_remap','c')):return None
    return pcm,sender,rows['a'],decoded,timing,sender_timing

def report(phase,result):
    if result is None:
        print(f'FOCUSED_WINDOW {phase} UNKNOWN',flush=True);return
    pcm,sender,receiver,decoded,timing,sender_timing=result
    print(f'FOCUSED_WINDOW {phase} KNOWN capture_ms={timing[1]} sender_ack_ms={sender_timing[0]} sender_tail_ms={sender_timing[1]} receiver_ack_ms={timing[0]} receiver_tail_ms={timing[2]} sender_ms={sender["duration_ms"]} receiver_ms={receiver["duration_ms"]} sender_rms_ppm={sender["rms_ppm"]} receiver_rms_ppm={receiver["rms_ppm"]} concealed={receiver["concealed"]} inserted={receiver["inserted"]} removed={receiver["removed"]}',flush=True)
    for role,row in pcm.items():
        print(f'FOCUSED_PCM {phase} {role.upper()} rms_ppm={row[0]} hz400_min={row[1]} hz400_med={row[2]} hz400_max={row[3]}',flush=True)
    print(f'FOCUSED_DECODER {phase} n={decoded[0]} rms_min={decoded[1]} rms_med={decoded[2]} rms_max={decoded[3]} tone_min={decoded[4]} tone_med={decoded[5]} tone_max={decoded[6]}',flush=True)

def run(lab,root,envs,processes,observer,a,b,snapshot):
    previous=None
    complete=True
    for phase in PHASES:
        if phase==PHASES[1]:
            b.click_label('Deafen','FOCUSED_B_DEAFEN_NOT_VISIBLE',min_y=b.bottom())
            b.verify_named_capture(False)
            b.locate('Listen','FOCUSED_B_NOT_DEAFENED',min_y=b.bottom())
        elif phase==PHASES[2]:
            # B stays deafened, only A changes its previously explicit consent.
            a.mute();a.unmute()
            b.verify_named_capture(False)
            b.locate('Listen','FOCUSED_B_NOT_DEAFENED',min_y=b.bottom())
        a.verify_named_capture(True)
        time.sleep(.8)
        before=snapshot()
        if not valid_phase(before,previous,phase):
            print(f'FOCUSED_SCOPE {phase} UNKNOWN',flush=True)
            raise LabError('FAIL_FOCUSED_SCOPE')
        result=measure(lab,root,envs,processes,observer)
        after=snapshot()
        if before!=after:
            print(f'FOCUSED_SCOPE {phase} UNKNOWN',flush=True)
            raise LabError('FAIL_FOCUSED_SCOPE')
        print(f'FOCUSED_SCOPE {phase} '+('BASELINE' if previous is None else 'SAME' if phase==PHASES[1] else 'REPUBLISHED'),flush=True)
        report(phase,result)
        if result is None:complete=False
        previous=after
    if not complete:raise LabError('FAIL_FOCUSED_COMPARISON_UNKNOWN')
    print('FOCUSED_COMPARISON_COMPLETE_ORIGINAL_RED_RETAINED',flush=True)
