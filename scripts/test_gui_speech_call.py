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

class SpeechEntry(unittest.TestCase):
    def test_all_three_modes_reach_the_real_private_endpoint_owner_check(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from gui_speech_call import run
        with TemporaryDirectory() as work:
            root = Path(work)
            (root / 'c').mkdir()  # A previous owner's directory must never be reused.
            for options in ({}, {'continuous': True}, {'covered': True}):
                with self.subTest(options=options):
                    processes = []
                    with self.assertRaises(FileExistsError) as err:
                        run(None, None, root, {'a': {}, 'b': {}}, processes,
                            dict.fromkeys('abc'), None, **options)
                    self.assertEqual(Path(err.exception.filename), root / 'c')
                    self.assertEqual(processes, [])

class ListenPreparation(unittest.TestCase):
    def test_every_listen_edge_requires_owned_readers_before_click(self):
        from gui_speech_call import listen_with_ready_readers
        from run_sfu_loopback_lab import LabError
        events=[]
        peer=Mock()
        peer.click_label.side_effect=lambda *a:events.append('click')
        readers=Mock()
        readers.arm.side_effect=lambda:(events.append('ready') or 1.0)
        readers.close.side_effect=lambda:events.append('close')
        turn=Mock(side_effect=lambda *a,**k:events.append('turn'))
        people={r:Mock(spec=['verify_named_capture']) for r in 'abc'}
        with patch('gui_ready_capture.ContinuousCapture',return_value=readers),patch('gui_speech_call.time.monotonic',return_value=3.0),patch('gui_speech_call.time.sleep'):
            listen_with_ready_readers(peer,people,None,None,{r:True for r in 'abc'},turn,'A','b','a')
        self.assertEqual(events,['ready','click','turn','close'])
        self.assertEqual(turn.call_args.kwargs['after_listen'],3.0)
        self.assertIs(turn.call_args.kwargs['prearmed'],readers)
        self.assertTrue(turn.call_args.kwargs['a'])
        self.assertTrue(turn.call_args.kwargs['c'])
        events.clear();peer.reset_mock();turn.reset_mock();readers.arm.side_effect=LabError('not ready')
        with patch('gui_ready_capture.ContinuousCapture',return_value=readers):
            with self.assertRaises(LabError):
                listen_with_ready_readers(peer,people,None,None,{r:True for r in 'abc'},turn,'A','b','a')
        peer.click_label.assert_not_called();turn.assert_not_called()

    def test_complete_listener_capture_no_mode_can_opt_out(self):
        from pathlib import Path
        code=Path(__file__).with_name('gui_speech_call.py').read_text(encoding="utf-8")
        loop=code.split("for who,other in [('a','b'),('b','a')]:",1)[1].split("extra_error=None",1)[0]
        self.assertIn('listen_with_ready_readers(',loop)
        self.assertNotIn("g.click_label('Listen','LISTEN')",loop)
        # Supplemental resident room must still judge the same turn independently.
        self.assertIn('from gui_speech_window import judge',code)
        self.assertIn('return judge(sample,pcm,clock,sender,heard,window)',code)
