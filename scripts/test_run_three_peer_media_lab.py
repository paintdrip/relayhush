import array
import math
import unittest
from run_three_peer_media_lab import verify_mix, LabError, SAMPLE_RATE


def samples(*freqs):
    return array.array('h', (int(sum(4000*math.sin(2*math.pi*f*i/SAMPLE_RATE) for f in freqs))
                             for i in range(SAMPLE_RATE))).tobytes()


class GroupEvidence(unittest.TestCase):
    def test_group_mix_requires_both_independent_speakers(self):
        verify_mix(samples(400, 700))
        for data in (samples(400), samples(700), bytes(SAMPLE_RATE*2), b''):
            with self.assertRaises(LabError):
                verify_mix(data)
