"""Numerical speech-shape detector controls; end-to-end fixture uses two actual locally synthesized phrases."""
import importlib.util
import unittest

@unittest.skipUnless(importlib.util.find_spec('numpy'),'private voiced-content fixture uses the Linux job numpy package')
class VoicedEvidence(unittest.TestCase):
    @staticmethod
    def phrase(seed):
        import numpy as np
        rng=np.random.default_rng(seed)
        out=[]
        for _ in range(6):
            n=int(rng.integers(4700,9600)); t=np.arange(n)/48000
            envelope=np.sin(np.linspace(0,np.pi,n))**1.5
            parts=np.zeros(n)
            for hz in rng.choice([245,505,1070,1610,2000,2400,2960,3490],size=4,replace=False):
                parts+=np.sin(2*np.pi*hz*t)*rng.uniform(.4,1)
            out.extend((1700*envelope*parts).tolist());out.extend([0.]*int(rng.integers(720,5500)))
        return np.array(out).astype('<i2').tobytes()
    def test_identifies_attenuated_delayed_phrase_above_loud_unrelated_fixture_carriers(self):
        import numpy as np
        from gui_speech_witness import match
        ref=self.phrase(7);sig=np.frombuffer(ref,dtype='<i2').astype(float)*.27
        out=np.pad(sig,(33840,40000));t=np.arange(out.size)/48000
        out+=4300*np.sin(2*np.pi*700*t)+3300*np.sin(2*np.pi*1300*t)
        good=match(ref,out.astype('<i2').tobytes())
        self.assertTrue(good['hit'], good)
        self.assertGreater(good['score'],.85); self.assertLess(abs(good['offset_ms']-705),30)
    def test_wrong_pattern_quiet_and_continuous_carriers_do_not_prove_a_phrase(self):
        import numpy as np
        from gui_speech_witness import match
        ref=self.phrase(7);wrong=self.phrase(53)
        t=np.arange(3*48000)/48000
        for other in (wrong,bytes(3*96000),(4900*(1+.2*np.sin(2*np.pi*5*t))*np.sin(2*np.pi*700*t)).astype('<i2').tobytes()):
            other=bytes(24000)+other+bytes(96000)
            self.assertFalse(match(ref,other)['hit'])
        with self.assertRaises(ValueError):match(bytes(120),wrong)

class QuietInput(unittest.TestCase):
    def test_quarter_level_keeps_exact_timing_and_both_signs(self):
        import struct
        from gui_speech_witness import quarter_level
        original=struct.pack('<5h',12000,-12000,4096,-4096,0)*4800
        got=quarter_level(original)
        self.assertEqual(len(got),len(original))
        self.assertEqual(struct.unpack('<5h',got[:10]),(3000,-3000,1024,-1024,0))
        with self.assertRaises(ValueError):quarter_level(b'bad')

class SpeechConsentBoundary(unittest.TestCase):
    def test_denied_existing_capture_prevents_any_synthetic_playback_and_retains_original(self):
        from unittest.mock import Mock,patch
        from gui_speech_witness import while_both_open
        from run_sfu_loopback_lab import LabError
        blocked,second=Mock(spec=['verify_named_capture']),Mock(spec=['verify_named_capture'])
        blocked.verify_named_capture.side_effect=LabError('denied')
        with patch('gui_speech_witness.verify') as v,patch('builtins.print') as note:
            while_both_open(None,None,None,[blocked,second],supplemental=True)
            v.assert_not_called();second.verify_named_capture.assert_not_called()
            note.assert_called_once_with('GUI_SPEECH_SUPPLEMENTAL_UNKNOWN_ORIGINAL_FAILURE_RETAINED',flush=True)
            with self.assertRaisesRegex(LabError,'denied'):
                while_both_open(None,None,None,[blocked,second],supplemental=False)
            v.assert_not_called()
    def test_incomplete_or_unowned_paths_never_start_a_recorder_or_player(self):
        from pathlib import Path
        from gui_speech_witness import verify
        from run_sfu_loopback_lab import LabError
        with self.assertRaisesRegex(LabError,'PRIVATE_SCOPE'):
            verify(Path('/tmp/unrelated'),{'a':{},'b':{}},[])

@unittest.skipUnless(importlib.util.find_spec('numpy'),'private speech fixture needs numpy')
class SpeechSectionDiagnosis(unittest.TestCase):
    def test_localizes_lost_middle_in_same_recording_without_accepting_arbitrary_words(self):
        from gui_speech_witness import section_matches
        a,b,c=(VoicedEvidence.phrase(i) for i in [3,11,63])
        n=min(len(a),len(b),len(c))//2*2
        a,b,c=(piece[:n] for piece in (a,b,c));ref=a+b+c
        lead=bytes(48000);tail=bytes(86400)
        full=section_matches(ref,lead+ref+tail)
        self.assertEqual(len(full),3)
        self.assertTrue(all(row['hit'] and .85<=row['score']<=1.001 and abs(row['lag_ms']-500)<50 for row in full),full)
        dropped=section_matches(ref,lead+a+bytes(n)+c+tail)
        self.assertTrue(dropped[0]['hit'] and dropped[2]['hit'],dropped)
        self.assertFalse(dropped[1]['hit'],dropped)
        self.assertTrue(all(not row['hit'] for row in section_matches(ref,bytes(len(lead+ref+tail)))))
    def test_incomplete_or_unbounded_section_template_is_refused(self):
        from gui_speech_witness import section_matches
        for ref in [bytes(32000),bytes(2*48000*7)]:
            with self.assertRaises(ValueError):section_matches(ref,bytes(len(ref)+96000))
