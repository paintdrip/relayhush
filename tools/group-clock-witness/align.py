"""One private acquisition, three independent landmarks, one common wall-clock window."""
from statistics import median
import math
RATE=96000 # bytes/s: 48kHz mono signed16
ROLES={'a','b','c','a_input','b_input','c_input'}
EXTRA=3
def align(raw,clock,seconds):
    if set(raw)!=ROLES or type(seconds)!=int or not 4<=seconds<=8:raise ValueError('bad witness')
    size=(seconds+EXTRA)*RATE; zero={}
    for role,buf in raw.items():
        value=clock.summary(role,size)
        if type(buf)!=bytes or len(buf)!=size or value is None:raise ValueError('incomplete original')
        spawn,first,tenth,one,end,gap=value
        if not (0<=spawn<=first<=tenth<=one<=end and 0<=gap<=50):raise ValueError('noncontinuous delivered samples')
        estimates=(tenth-100,one-1000,end-(seconds+EXTRA)*1000)
        if max(estimates)-min(estimates)>45 or min(estimates)<-35 or max(estimates)>2400:raise ValueError('untrustworthy delivery origin')
        zero[role]=int(median(estimates))
    common=max(zero.values());base={k:(common-v)*96 for k,v in zero.items()}
    if max(base.values())>2300*96:raise ValueError('no bounded same-time window')
    return {k:buf[base[k]:base[k]+seconds*RATE] for k,buf in raw.items()},zero
def compare(ref,raw,clock,sender,heard,*,report=True):
    from gui_speech_witness import match,section_matches
    from gui_speech_call import judge_turn,quiet
    from run_sfu_loopback_lab import LabError
    s=math.ceil(1.25+len(ref)/RATE+1.2)
    if sender not in 'abc' or len(sender)!=1 or set(heard)!=set('abc')-{sender}:raise LabError('FAIL_COMMON_SCOPE')
    cropped={k:v[:s*RATE] for k,v in raw.items()}
    try:judge_turn(sender,ref,cropped,heard,report=False);old=True
    except LabError:old=False
    if report:print(f'GPUI_COMMON_CLOCK_ORIGINAL_INDEXED pass={int(old)}',flush=True)
    try:same,zero=align(raw,clock,s)
    except ValueError:raise LabError('FAIL_COMMON_CLOCK_OBSERVATION') from None
    if report:print(f'GPUI_COMMON_CLOCK original_indexed_pass={int(old)} earliest_ms={min(zero.values())} latest_ms={max(zero.values())}',flush=True)
    # No extra time given to the transmitted phrase: this is exactly as many samples as the old gate.
    gains=judge_turn(sender,ref,same,heard,report=report)
    src=sender+'_input';origin=match(ref,same[src])['offset_ms']
    if not all(v['hit'] for v in section_matches(ref,same[src])):raise LabError('FAIL_COMMON_SPEECH_SOURCE_SECTION')
    for role,enabled in sorted(heard.items()):
        if not enabled:
            # Even a transient anywhere, including before the shared acquisition, must remain rejected.
            if not quiet(raw[role]):raise LabError('FAIL_COMMON_SILENCE_LEAK')
            continue
        v=match(ref,same[role]);delta=v['offset_ms']-origin;parts=section_matches(ref,same[role])
        # These are process/virtual-reader timings for stable delivered samples, not physical ears.
        if report:print(f'GPUI_COMMON_CLOCK_HEARD {sender}_to_{role} relative_lag_ms={delta} parts='+
                        ','.join(str(int(x['hit'])) for x in parts),flush=True)
        if not -80<=delta<=400 or not all(p['hit'] for p in parts):raise LabError('FAIL_COMMON_SPEECH_PATH_OR_400MS_BOUND')
    return gains
