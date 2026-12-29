"""Fixed virtual stimuli only. No device I/O; no capture buffer is attenuated or exported."""
from functools import lru_cache
import math

PHASE = {
    'ALL_JOIN_MUTED':('a',''), 'A_BASELINE':('a','bc'), 'B_BASELINE':('b','ac'),
    'C_BASELINE':('c','ab'), 'C_A_HEARS_40_B_UNCHANGED':('c','ab'),
    'A_STILL_HEARD_AFTER_CHANGING_C':('a','bc'), 'C_LISTENER_LOCAL_MUTE':('c','b'),
    'A_NOT_MUTED_BY_CASEY_CONTROL':('a','bc'), 'C_RESTORED_LOCALLY':('c','ab'),
}
for actor,other in [('a','b'),('b','a')]:
    tag=actor.upper()
    PHASE.update({tag+'_DEAFEN_STOPS_OWN_VOICE':(actor,''),tag+'_DEAFEN_BLOCKS_INCOMING':(other,'c'),
                  tag+'_LISTEN_ONLY':(other,actor+'c'),tag+'_LISTEN_DOES_NOT_OPEN_MIC':(actor,''),
                  tag+'_EXPLICIT_SPEECH_RESUME':(actor,other+'c')})
TURN=0
ACTIVE=None

def quarter(reference):
    import numpy as np
    if not isinstance(reference,bytes) or not 32000<=len(reference)<=480000 or len(reference)%2:
        raise ValueError('unbounded synthetic template')
    x=np.frombuffer(reference,dtype='<i2').astype(float)
    if np.max(np.abs(x))>10000 or np.sqrt(np.mean(x*x))<20:
        raise ValueError('unknown synthetic amplitude')
    return np.rint(x*.25).astype('<i2').tobytes()

@lru_cache(maxsize=3)
def nominal(reference):
    from gui_speech_witness import match
    row=match(reference,bytes(120000)+reference+bytes(115200))
    if not row['hit'] or row['score']<.98:raise ValueError('unknown nominal synthetic template')
    return row['band_level']

def check_ratios(nom,phase,sender,heard,rows):
    if (phase not in PHASE or sender not in 'abc' or PHASE[phase]!=(sender,''.join(sorted(k for k,v in heard.items() if v)))
            or set(heard)!=set('abc')-{sender} or any(type(v) is not bool for v in heard.values())
            or set(rows)!={sender+'_input',*heard} or not math.isfinite(nom) or nom<=0
            or any(type(x) not in (int,float) or not math.isfinite(x) or x<0 for x in rows.values())):
        raise ValueError('incorrect low-level control')
    src=rows[sender+'_input'];at_source=src/nom
    if not .20<=at_source<=.31:raise ValueError('private source did not measure at quarter amplitude')
    transfers={}
    for role,enabled in sorted(heard.items()):
        if not enabled:continue  # Full quiet gate on the original samples is already mandatory.
        attenuated=(sender=='c' and role=='a' and phase in ('C_A_HEARS_40_B_UNCHANGED','C_RESTORED_LOCALLY'))
        floor=.08 if attenuated else .20
        ratio=rows[role]/src
        transfers[role]=ratio
        if not ratio>=floor:raise ValueError('unacceptably reduced quiet-voice level')
    return at_source,transfers

def start_phase(phase):
    global ACTIVE
    if ACTIVE is not None or TURN>=len(PHASE) or tuple(PHASE)[TURN]!=phase:raise ValueError('unexpected quiet turn order')
    ACTIVE=phase

def observe(reference,sender,heard,cold,full):
    global ACTIVE,TURN
    if ACTIVE is None:raise ValueError('missing quiet turn')
    for acquisition,rows in [('original',cold),('whole',full)]:
        nom=nominal(reference)
        print(f'GPUI_QUIET_OBSERVED phase={ACTIVE} obs={acquisition} source_vs_nominal={rows[sender+"_input"]/nom:.3f} '+
              ' '.join(f'{sender}_to_{r}={rows[r]/rows[sender+"_input"]:.3f}' for r in sorted(heard) if heard[r] and rows[sender+'_input']>0),flush=True)
        check_ratios(nom,ACTIVE,sender,heard,rows)
    TURN+=1;ACTIVE=None

def finish():
    if ACTIVE is not None or TURN!=19 or len(PHASE)!=TURN:raise ValueError('incomplete quiet-voice preflight')
    print('GPUI_QUIET_REAL_INPUT_19_TURNS_BOTH_OBSERVATIONS_PASS virtual_not_hardware',flush=True)
