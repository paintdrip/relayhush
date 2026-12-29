import array
import math
import unittest
from gui_mix_signal import trace, check, capture_summary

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

class OwnSpeakerBand(unittest.TestCase):
    def test_existing_readings_distinguish_the_transmit_frequency_from_loud_unrelated_playout(self):
        from gui_mix_signal import own_speaker_band
        # Construct independent original PCM; only the existing ten-band readings reach this observer.
        opposite=trace(signal([4800]*10,700),400)
        own=trace(signal([300]*10,400),400)
        source=trace(signal([3000]*10,400),400)
        lanes={'a_input':{400:source},'a':{400:opposite},'b':{400:own}}
        self.assertEqual(own_speaker_band(lanes,'a'),(3000,0,0,0))
        lanes['a'][400]=own
        self.assertEqual(own_speaker_band(lanes,'a'),(3000,300,300,100000))
        self.assertIsNone(own_speaker_band(lanes,'b'))  # Never take another sender's reference.
        lanes['a_input'][400]=(0,)*10
        self.assertIsNone(own_speaker_band(lanes,'a'))
        lanes['a_input'][400]=source;lanes['a'][400]=(float('nan'),)*10
        self.assertIsNone(own_speaker_band(lanes,'a'))

class PrivateCaptureSummary(unittest.TestCase):
    def test_only_exact_synthetic_mic_and_launched_process_count(self):
        sources=[{'index':8,'name':'mic'},{'index':9,'name':'out.monitor'}]
        mine={'source':8,'properties':{'application.process.id':'51'},'mute':False,'corked':False}
        other=dict(mine,properties={'application.process.id':'63'})
        self.assertEqual(capture_summary(sources,[other,dict(mine,source=9),mine],51),(1,0,0))
        self.assertEqual(capture_summary(sources,[dict(mine,mute=True,corked=True)],51),(1,1,1))
        self.assertEqual(capture_summary(sources,[other],51),(0,0,0))

class ThreePeerIndependence(unittest.TestCase):
    def test_role_reversal_preserves_third_receiver_and_both_existing_gains(self):
        from gui_mix_signal import expected_tracks
        ref=expected_tracks(40,35)
        self.assertEqual(ref,{('a',900):40,('a',1300):35,('a',700):100,('b',900):100,('b',1300):100,
                              ('b',400):100,('c',400):100,('c',700):100})
        self.assertEqual(expected_tracks(40,35,b_deaf=True),ref|{('a',700):0,('b',900):0,
            ('b',1300):0,('b',400):0,('c',700):0})
        self.assertEqual(expected_tracks(40,35,b_mic_off=True),ref|{('a',700):0,('c',700):0})
        self.assertEqual(expected_tracks(40,35,a_deaf=True),ref|{('a',900):0,('a',1300):0,
            ('a',700):0,('b',400):0,('c',400):0})
        self.assertEqual(expected_tracks(40,35,a_mic_off=True),ref|{('b',400):0,('c',400):0})
        self.assertEqual(expected_tracks(40,35,b_stream_withdrawn=True),ref|{('b',1300):0})
