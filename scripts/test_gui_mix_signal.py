import array
import math
import unittest
from gui_mix_signal import trace, check

def signal(amplitudes, freq=400, flip=False):
    a=array.array('h')
    for index, amp in enumerate(amplitudes):
        phase=math.pi if flip and index>=5 else 0
        a.extend(round(amp*math.sin(2*math.pi*freq*i/48000+phase)) for i in range(4800))
    return a.tobytes()

class MixSignal(unittest.TestCase):
    def test_decoded_continuous_full_level_survives_phase_reversal(self):
        normal=trace(signal([1000]*10),400)
        flipped=signal([1000]*10,flip=True)
        a=array.array('h');a.frombytes(flipped)
        old=2*abs(sum(v*math.sin(2*math.pi*400*i/48000) for i,v in enumerate(a)))/len(a)
        self.assertLess(old,0.01)
        self.assertTrue(check(trace(flipped,400),normal,.65,1.35))
        self.assertTrue(check(trace(signal([400]*10,flip=True),400),normal,.30,.50))
    def test_short_privacy_leak_gap_and_wrong_track_still_fail(self):
        ref=trace(signal([1000]*10),400)
        self.assertTrue(check(trace(signal([0]*10),400),ref,0,.12))
        self.assertFalse(check(trace(signal([0]*8+[1000,0]),400),ref,0,.12))
        self.assertFalse(check(trace(signal([1000]*7+[0]*3),400),ref,.65,1.35))
        self.assertFalse(check(trace(signal([1000]*10,900),400),ref,.65,1.35))
        self.assertFalse(check(trace(signal([1000]*10),400),trace(signal([0]*10),400),.65,1.35))
