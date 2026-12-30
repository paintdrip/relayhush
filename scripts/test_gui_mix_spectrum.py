import array
import math
import unittest
from gui_mix_signal import trace
from gui_mix_spectrum import fingerprint

def samples(tones):
    return array.array('h',(round(sum(amp*math.sin(2*math.pi*freq*i/48000) for amp,freq in tones))
                            for i in range(48000))).tobytes()

class PrivateFrequencyWitness(unittest.TestCase):
    def test_detects_detuned_voice_without_turning_old_fixed_bin_into_a_pass(self):
        shifted=samples([(1600,420),(6500,900)])
        self.assertLess(max(trace(shifted,400)),1)
        f=fingerprint(shifted,(400,))[400]
        self.assertEqual(f['windows'],10)
        self.assertLess(abs(f['hz']-420),2)
        self.assertLess(abs(f['rms']-1600/math.sqrt(2)),8)
        self.assertGreater(f['tonal'],.97)
    def test_loud_other_track_does_not_count_as_voice_and_silence_has_no_pitch(self):
        for raw in (samples([]),samples([(13000,900),(6000,1300)])):
            f=fingerprint(raw,(700,))[700]
            self.assertLess(f['rms'],2);self.assertEqual(f['hz'],-1);self.assertEqual(f['windows'],0)
        with self.assertRaises(ValueError):fingerprint(samples([]),(42,))
