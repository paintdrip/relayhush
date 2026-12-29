"""A different input policy must not rewrite network flags, mute, AEC or the captured signal."""
import os
from pathlib import Path
import tempfile
import unittest
class Policy(unittest.TestCase):
    def test_exact_byte_edit_and_nonobserving_source(self):
        import prepare_policy as p
        stock=Path(os.environ['RH_PREFLIGHT_TEST_FACTORY']).read_bytes()
        fixed=p.before.apply_cpp(stock,'candidate')
        self.assertEqual(p.compose(fixed,'fixed-high'),fixed)
        other=p.compose(fixed,'gentle')
        self.assertEqual(p.before.digest(other),p.GENTLE)
        self.assertIn(b'audio_options.echo_cancellation = true;',other)
        self.assertIn(b'audio_options.noise_suppression = true;',other)
        self.assertIn(b'audio_options.auto_gain_control = false;',other)
        hdr=(p.HERE/'gentle_apm.h').read_bytes().replace(b'#pragma once\n',b'')
        for forbidden in (b'getenv(',b'fopen(',b'new std::thread',b'ofstream',b'printf('):
            self.assertNotIn(forbidden,hdr)
        restored=other.replace(b'\n'+hdr,b'').replace(b'std::make_unique<rh_speech::Builder>();',b'std::make_unique<webrtc::BuiltinAudioProcessingBuilder>();')
        self.assertEqual(restored,fixed)
        for wrong in (stock,fixed+b'\n'):
            with self.assertRaises(ValueError):p.compose(wrong,'gentle')
    def test_no_change_to_ordinary_verdict_or_actual_input(self):
        import prepare_policy as p
        current=Path.cwd()
        with tempfile.TemporaryDirectory() as work:
            dest=Path(work)/'normal'
            p.copy_normal(current,dest);p.add_failure_details(dest,'normal')
            original=(current/'scripts/gui_speech_window.py').read_text()
            patched=(dest/'scripts/gui_speech_window.py').read_text()
            self.assertEqual(patched.replace(p.AFTER,p.BEFORE),original)
            for name in ('gui_speech_call.py','gui_speech_witness.py','run_isolated_gpui_mix.sh'):
                self.assertEqual((current/'scripts'/name).read_bytes(),(dest/'scripts'/name).read_bytes())
            with self.assertRaises(ValueError):p.add_failure_details(dest,'normal')
    def test_quarter_fixture_retains_independent_diagnostics_without_rejecting_its_reviewed_observer(self):
        import prepare_policy as p
        with tempfile.TemporaryDirectory() as work:
            dest=Path(work)/'quiet'
            p.before.quiet_copy(Path.cwd(),dest)
            reader=dest/'scripts/gui_speech_window.py'
            original=reader.read_text()
            self.assertIn('from rh_fixed_input_preflight import observe',original)
            with self.assertRaisesRegex(ValueError,'unexpected original reader'):
                p.add_failure_details(dest,'normal')
            reader.write_text(original+'# changed\n')
            with self.assertRaisesRegex(ValueError,'unexpected original reader'):
                p.add_failure_details(dest,'quarter')
            reader.write_text(original)
            p.add_failure_details(dest,'quarter')
            self.assertEqual(reader.read_text().replace(p.AFTER,p.BEFORE),original)
