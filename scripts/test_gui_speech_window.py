"""No device: exact timestamps or refusal, never padding/stretching/second takes."""
import importlib.util
import unittest
from gui_speech_window import Lane
class Window(unittest.TestCase):
    def make(self,delay=None):
        lane=Lane();seq=bytes(i%251 for i in range(960));t=1_000_000_000
        for i in range(1000):
            stamp=t+(i+1)*10_000_000+(delay(i) if delay else 0)
            lane.add(stamp,seq)
        return lane,seq,t
    def test_original_samples_and_exact_duration(self):
        d,x,t=self.make();r,g,s=d.take(t+2_000_000_000,5)
        self.assertEqual(r,x*500);self.assertEqual(g,10);self.assertEqual(s,0)
    def test_unseen_source_cannot_be_zero_filled_or_cropped_late(self):
        d,_,t=self.make()
        for start in (t-100_000_000,t+6_000_000_000):
            with self.assertRaises(ValueError):d.take(start,5)
    def test_a_real_gap_is_not_relabelled_silence(self):
        d,_,t=self.make(lambda i:80_000_000 if i>=300 else 0)
        with self.assertRaises(ValueError):d.take(t+2_000_000_000,5)

    def test_fragmented_real_time_stream_keeps_the_exact_longest_window_or_refuses(self):
        # 23 frames per kernel delivery (2,087/s), as a busy private monitor may
        # deliver. Never coalesce arrivals, substitute samples, or raise the cap.
        from gui_speech_window import BPS,NS
        lane=Lane(compare_previous=True);origin=10*NS
        full=bytes(i%251 for i in range(18*BPS))
        for index in range(0,len(full),46):
            chunk=full[index:index+46]
            lane.add(origin+(index+len(chunk))*NS//BPS,chunk)
        actual,gap,spread=lane.take(origin+9*NS,8)
        self.assertEqual(actual,full[9*BPS:17*BPS])
        self.assertLessEqual(gap,1);self.assertEqual(spread,0)
        self.assertLessEqual(len(lane.rows),30000)
        self.assertEqual(lane.previous_ceiling_span,30001*46)
        self.assertIsNone(lane.recent_starts)
        self.assertLessEqual(lane.end-lane.rows[0][1],12*BPS)
        with self.assertRaises(ValueError):lane.take(origin+NS,8)

    def test_excessive_tiny_fragment_input_still_stops_at_same_ceiling(self):
        lane=Lane()
        for i in range(30000):lane.add(i*20833,b'xx')
        with self.assertRaisesRegex(ValueError,'excessive private fragment count'):
            lane.add(30000*20833,b'yy')

class IntegrationGuard(unittest.TestCase):
    def test_denies_non_fixture_before_observing(self):
        from pathlib import Path
        from unittest.mock import patch
        from gui_speech_window import PrivateWindow
        from run_sfu_loopback_lab import LabError
        with patch('run_two_peer_media_lab.spawn') as spawn:
            with self.assertRaises((ValueError,LabError)):
                PrivateWindow(Path('/tmp/not-a-relayhush-fixture'),{'a':{},'b':{},'c':{}})
            spawn.assert_not_called()
    def test_original_and_extra_rooms_are_separate_and_all_gates_remain(self):
        from pathlib import Path
        root=Path(__file__).resolve().parents[1]
        w=(root/'.github/workflows/gpui-participant-mix.yml').read_text(encoding='utf-8')
        calls=[s.strip().split()[-1] for s in w.splitlines() if 'run: bash scripts/run_isolated_gpui_mix.sh ' in s]
        self.assertEqual(calls,['tones','speech','speech-continuous','tones-control','tones-overlap','speech-covered'])
        self.assertNotIn('continue-on-error',w)

@unittest.skipUnless(importlib.util.find_spec('numpy'),'private speech fixture needs numpy')
class SpeechEvidence(unittest.TestCase):
    def test_passing_witness_cannot_rescue_failed_ordinary_and_audible_leaks_or_wrong_latency_never_pass(self):
        import math
        from types import SimpleNamespace
        from unittest.mock import Mock,patch
        from gui_speech_window import BPS,judge
        from test_gui_speech_witness import VoicedEvidence
        from run_sfu_loopback_lab import LabError
        parts=[VoicedEvidence.phrase(i) for i in (3,11,63)];m=min(len(p) for p in parts)//2*2
        ref=b''.join(p[:m] for p in parts);n=math.ceil(1.25+len(ref)/BPS+1.2)
        def timed(offset):
            v=bytearray(n*BPS);i=offset*96;v[i:i+len(ref)]=ref;return bytes(v)
        empty=bytes(n*BPS);raw=dict.fromkeys(('a','b','c','a_input','b_input','c_input'),empty)
        raw.update(b_input=timed(1200),c=timed(1300))
        who={'a':False,'c':True};obs=Mock();timer=SimpleNamespace(origin=1.0)
        with patch('builtins.print'):
            obs.observe.return_value=(raw,10,2);out=judge(ref,raw,timer,'b',who,obs)
            self.assertEqual(set(out),set(out.original))
            for bad in (raw|{'c':empty},raw|{'a':timed(1000)},raw|{'c':timed(1780)},raw|{'a_input':timed(1100)}):
                obs.observe.return_value=(bad,10,2)
                with self.assertRaises(LabError):judge(ref,raw,timer,'b',who,obs)
            obs.observe.return_value=(raw,10,2)
            with self.assertRaises(LabError):judge(ref,raw|{'c':empty},timer,'b',who,obs)
