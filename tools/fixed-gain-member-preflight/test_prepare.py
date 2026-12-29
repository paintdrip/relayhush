"""Use the real, already prepared source only. No compiler, media, SDK or network in this test."""
import hashlib
import os
from pathlib import Path
import tempfile
import unittest

class SourceOnly(unittest.TestCase):
    def test_candidate_changes_only_automatic_gain_in_the_known_reviewed_file(self):
        from prepare import apply_cpp, STOCK, FIXED
        data=Path(os.environ['RH_PREFLIGHT_TEST_FACTORY']).read_bytes()
        self.assertEqual(hashlib.sha256(data).hexdigest(),STOCK)
        self.assertEqual(apply_cpp(data,'stock'),data)
        out=apply_cpp(data,'candidate')
        self.assertEqual(hashlib.sha256(out).hexdigest(),FIXED)
        self.assertEqual(out.replace(b'audio_options.auto_gain_control = false;',b'audio_options.auto_gain_control = true;'),data)
        self.assertNotIn(b'rh_fixture_',out)
        for src,mode in ((data+b'\n','candidate'),(out,'candidate'),(data,'other')):
            with self.assertRaises(ValueError):apply_cpp(src,mode)
    def test_low_fixture_keeps_original_reference_capture_duration_and_original_gates(self):
        from prepare import quiet_copy
        member=Path.cwd()
        old=(member/'scripts/gui_speech_witness.py').read_bytes()
        with tempfile.TemporaryDirectory() as work:
            dest=Path(work)/'quiet'
            quiet_copy(member,dest)
            wav=(dest/'scripts/gui_speech_witness.py').read_bytes()
            # This is the entire witness change: attenuate only the known outgoing bytes.
            self.assertEqual(wav.replace(b'from rh_fixed_input_preflight import quarter\n',b'').replace(b'+quarter(sample));original.seek(0)',b'+sample);original.seek(0)'),old)
            self.assertEqual((member/'scripts/gui_speech_witness.py').read_bytes(),old)
            self.assertIn(b'return sample,pcm',wav)
            self.assertIn(b'now=judge_turn(sender,ref,sample,heard)',(dest/'scripts/gui_speech_window.py').read_bytes())
            with self.assertRaises((ValueError,FileExistsError)):quiet_copy(member,dest)
