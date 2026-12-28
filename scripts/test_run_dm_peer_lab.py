import unittest
from run_dm_peer_lab import verify_relay_signals, LabError


def event(kind, payload, sender=2):
    return {'kind': kind, 'payload': payload, 'sender': sender}


class RelaySignals(unittest.TestCase):
    def test_requires_real_relay_address_and_redacted_base(self):
        candidate = 'candidate:123 1 udp 125 192.0.2.1 50004 typ relay raddr 0.0.0.0 rport 0'
        offer = 'v=0\r\no=- 1 1 IN IP4 0.0.0.0\r\nc=IN IP4 0.0.0.0\r\n'
        verify_relay_signals([event('offer', offer), event('candidate', candidate)], 2, 'offer')
        for bad in (candidate.replace('relay', 'host'), candidate.replace('50004','1234'),
                    candidate.replace('raddr 0.0.0.0','raddr 192.0.2.2'), candidate.replace('192.0.2.1','192.0.2.2')):
            with self.assertRaises(LabError):
                verify_relay_signals([event('offer', offer), event('candidate', bad)], 2, 'offer')
        with self.assertRaises(LabError):
            verify_relay_signals([event('offer', offer)], 2, 'offer')
        with self.assertRaises(LabError):
            verify_relay_signals([event('answer', offer), event('candidate', candidate)], 2, 'offer')
