import array, math, unittest
from run_participant_mix_media_lab import amplitude, relation, LabError, SAMPLE_RATE

def tone(gain):
    return array.array('h',(int(4000*gain*math.sin(2*math.pi*400*i/SAMPLE_RATE)) for i in range(SAMPLE_RATE))).tobytes()

class Spectrum(unittest.TestCase):
    def test_real_gain_not_noop(self):
        self.assertGreater(amplitude(tone(1),400),3900)
        relation(tone(.4),tone(1),400,40,'fixture')
        relation(tone(0),tone(1),400,0,'fixture')
        with self.assertRaises(LabError):relation(tone(1),tone(1),400,40,'fixture-noop')
