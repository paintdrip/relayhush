"""Private speech-only call: a loud wrong voice is not an allowed mute or successful match."""
import importlib.util
import unittest
from unittest.mock import Mock, patch

@unittest.skipUnless(importlib.util.find_spec('numpy'), 'native Linux voice lab provides numpy')
class SpeechTurn(unittest.TestCase):
    def test_requires_origin_and_exact_positive_and_quiet_receivers(self):
        import numpy as np
        from gui_speech_call import judge_turn
        from test_gui_speech_witness import VoicedEvidence
        from run_sfu_loopback_lab import LabError
        ref=VoicedEvidence.phrase(7); extra=VoicedEvidence.phrase(61)
        pad=lambda v: bytes(48000)+v+bytes(96000)
        good=pad((np.frombuffer(ref,dtype='<i2')*.45).astype('<i2').tobytes())
        clean={'c_input':pad(ref),'a':good,'b':bytes(len(good))}
        rows=judge_turn('c',ref,clean,{'a':True,'b':False},report=False)
        self.assertGreater(rows['a'],50)
        for key,value in [('a',pad(extra)),('b',pad(extra)),('c_input',bytes(len(good)))]:
            with self.assertRaises(LabError):
                judge_turn('c',ref,dict(clean,**{key:value}),{'a':True,'b':False},report=False)
    def test_simultaneous_control_distinguishes_local_gain_from_a_common_sender_change(self):
        from gui_speech_call import check_local_gain
        from run_sfu_loopback_lab import LabError
        self.assertAlmostEqual(check_local_gain({'a':100,'b':100},{'a':57,'b':143})[2],.3986013986,places=6)
        for baseline,adjusted in [({'a':100,'b':100},{'a':63,'b':66}),
                                  ({'a':100,'b':100},{'a':38,'b':56}),
                                  ({'a':0,'b':100},{'a':40,'b':100}),
                                  ({'a':100,'b':100},{'a':float('nan'),'b':100})]:
            with self.assertRaises(LabError):check_local_gain(baseline,adjusted)
    def test_refuses_partial_receiver_matrix_or_implicit_microphone_change(self):
        from gui_speech_call import consent_turn
        from run_sfu_loopback_lab import LabError
        people={r:Mock(spec=['verify_named_capture']) for r in 'abc'}
        with patch('gui_speech_call.acquire') as capture:
            with self.assertRaises(LabError):consent_turn(people,None,None,None,'a',{'b':True},{r:True for r in 'abc'})
            capture.assert_not_called()
            people['b'].verify_named_capture.side_effect=LabError('off')
            with self.assertRaisesRegex(LabError,'off'):
                consent_turn(people,None,None,None,'a',{'b':True,'c':True},{r:True for r in 'abc'})
            capture.assert_not_called()
