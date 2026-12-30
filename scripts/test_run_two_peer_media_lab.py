import array
import math
import unittest
from run_two_peer_media_lab import verify_audio, LabError, SAMPLE_RATE


def samples(freq):
    return array.array('h', (int(8000*math.sin(2*math.pi*freq*i/SAMPLE_RATE))
                             for i in range(SAMPLE_RATE))).tobytes()


class AudioEvidence(unittest.TestCase):
    def test_requires_remote_not_local_signal(self):
        verify_audio(samples(700), 700, 400)
        with self.assertRaises(LabError):
            verify_audio(samples(400), 700, 400)
        with self.assertRaises(LabError):
            verify_audio(bytes(SAMPLE_RATE*2), 700, 400)

    def test_mute_does_not_accept_active_peer(self):
        verify_audio(bytes(SAMPLE_RATE*2), 700, 400, muted=True)
        with self.assertRaises(LabError):
            verify_audio(samples(700), 700, 400, muted=True)

    def test_short_or_truncated_capture_rejected(self):
        with self.assertRaises(LabError):
            verify_audio(b'\x00', 700, 400, muted=True)
        with self.assertRaises(LabError):
            verify_audio(bytes(100), 700, 400)
