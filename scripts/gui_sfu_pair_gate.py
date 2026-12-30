"""One fixed SFU fixture observation. Do not retry, capture, or reinterpret its original verdict."""
from statistics import median

import gui_mix_signal
import run_two_peer_media_lab as lab
from run_sfu_loopback_lab import LabError

# Values are the original expected muted flags, in the original A, B checking order.
PHASES = {
    'START_MUTED': (True, True),
    'BOTH_LIVE': (False, False),
    'AFTER_IDLE_DUPLEX': (False, False),
    'A_MIC_OFF': (False, True),
    'REJOIN_MUTED': (True, True),
    'REJOIN_DUPLEX': (False, False),
}
LANES = (('a', 700, 400), ('b', 400, 700))

def describe(data, wanted, own):
    """Two original one-second cells and the last ten separate 100-ms cells; no new readers."""
    cells = lab.audio_cell_metrics(data, wanted, own)
    peer = gui_mix_signal.trace(data, wanted)
    if len(cells) != 2 or len(peer) != 10:
        raise ValueError('incomplete fixed synthetic interval')
    def nums(values):
        return ','.join(str(round(x)) for x in values)
    return ('one_second_peer='+nums(c['peer'] for c in cells)
            +' one_second_own='+nums(c['local'] for c in cells)
            +' one_second_rms='+nums(c['rms'] for c in cells)
            +' last_100ms_peer='+nums((min(peer),median(peer),max(peer))))

def verify(stage, held):
    if (stage not in PHASES or set(held) != {'a','b'} or
            any(not isinstance(held[r],bytes) or len(held[r]) != 4*lab.SAMPLE_RATE for r in ('a','b'))):
        raise LabError('FAIL_GUI_TWO_MEMBER_OBSERVATION_SCOPE')
    expected = PHASES[stage]
    for index,(role,peer,own) in enumerate(LANES):
        try:
            lab.verify_audio(held[role],peer,own,expected[index])
        except LabError:
            try:
                for j,(recipient,wanted,local) in enumerate(LANES):
                    metrics = describe(held[recipient],wanted,local)
                    state = 'silent' if expected[j] else 'on'
                    print(f'GPUI_TWO_MEMBER_HELD_AUDIO {stage} {recipient} expected={state} first_failed={role} '+metrics,flush=True)
            except (ArithmeticError,OSError,TypeError,ValueError,LabError):
                print(f'GPUI_TWO_MEMBER_HELD_AUDIO {stage} UNKNOWN first_failed={role}',flush=True)
            raise
