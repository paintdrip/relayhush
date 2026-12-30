"""Private-counter timing only. A late/missing RTC report is never contemporaneous evidence."""
import sys
import unittest
from run_sfu_loopback_lab import LabError

class CaptureBracketWindow(unittest.TestCase):
    def test_only_confirmed_start_and_end_overlapping_last_second_are_usable(self):
        from gui_mix_bracket import covered
        self.assertTrue(covered(92,2150,70))
        for a,b,c in [(None,2120,100),(701,2100,24),(-1,2100,24),(120,1250,20),
                       (120,3801,20),(120,2220,801),(120,2220,-1),(True,2100,30)]:
            self.assertFalse(covered(a,b,c))
    def test_window_reductions_admit_only_fixed_numeric_slices_and_require_real_coverage(self):
        from gui_mix_bracket import checked_tenths
        self.assertEqual(checked_tenths([[100,140]]*7), (7,100,100,100,140,140,140))
        self.assertIsNone(checked_tenths(None))
        for bad in ([],[[100,140]]*4,[[100,140]]*17,[[True,30]]*10,[[0,70000]]*10,[[1,2,3]]*10):
            self.assertIsNone(checked_tenths(bad))
    @unittest.skipUnless(sys.platform=='linux','private Linux fixture')
    def test_only_c_original_output_in_opt_in_room_may_mark_the_scored_second(self):
        from gui_capture_clock import DeliveryClock
        from gui_mix_bracket import CaptureBrackets
        from pathlib import Path
        import tempfile
        for enabled in (False,True):
            with tempfile.TemporaryDirectory(prefix='rhgui-',dir='/tmp') as td:
                p=Path(td)/'c';p.mkdir(mode=0o700)
                if enabled:(p/'enable-private-decoder-overlap').write_bytes(b'1')
                obs=CaptureBrackets(p)
                clock=DeliveryClock(0,on_delivery=obs.primary_delivery)
                with obs.capture():
                    for role in ('c_input','b','c'):clock.started(role,.1)
                    clock.read('c_input',192000,1.);clock.read('b',192000,1.)
                    clock.read('c',95999,1.)
                    self.assertFalse((p/'rtc-1-core-start').exists())
                    clock.read('c',96009,1.1);self.assertEqual((p/'rtc-1-core-start').is_file(),enabled)
                    self.assertFalse((p/'rtc-1-core-stop').exists())
                    clock.read('c',192000,2.1);self.assertEqual((p/'rtc-1-core-stop').is_file(),enabled)
    def test_non_linux_rejects_before_any_fixture_filesystem_touch(self):
        from unittest.mock import patch
        from gui_mix_bracket import CaptureBrackets
        with patch('sys.platform','win32'), patch('pathlib.Path.resolve',side_effect=AssertionError('unexpected path access')):
            with self.assertRaisesRegex(LabError,'FAIL_MIX_BRACKET_LINUX_ONLY'):
                CaptureBrackets('unused')
    @unittest.skipUnless(sys.platform=='linux','actual private Linux ownership/mode and no-uplink fixture')
    def test_private_target_is_explicitly_owned_and_a_missing_observer_does_not_replace_primary(self):
        from gui_mix_bracket import CaptureBrackets
        from pathlib import Path
        import tempfile
        with tempfile.TemporaryDirectory(prefix='rhgui-',dir='/tmp') as td:
            root=Path(td)
            with self.assertRaises((ValueError,LabError)):CaptureBrackets(root)
            private=root/'c';private.mkdir(mode=0o700)
            obs=CaptureBrackets(private)
            with self.assertRaisesRegex(RuntimeError,'original'):
                with obs.capture():raise RuntimeError('original')
            self.assertTrue((private/'rtc-1-begin').is_file())
            self.assertTrue((private/'rtc-1-end').is_file())
            self.assertIsNone(obs.summary(wait=0))
    @unittest.skipUnless(sys.platform=='linux','actual private Linux ownership/mode and no-uplink fixture')
    def test_reads_matching_numeric_result_only_after_the_original_end(self):
        from gui_mix_bracket import CaptureBrackets
        from pathlib import Path
        import json,tempfile,threading,time
        with tempfile.TemporaryDirectory(prefix='rhgui-',dir='/tmp') as td:
            root=Path(td)/'c';root.mkdir(mode=0o700)
            obs=CaptureBrackets(root)
            fields={'pub':1,'sub':1,'muted':0,'enabled':1,'same':1,'packets':98,'bytes':8900,
                    'duration_ms':2000,'rms_ppm':85000,'concealed':0,'inserted':0,'removed':480,'emitted':96000}
            def fake_private_existing_receiver():
                limit=time.monotonic()+3
                for mark in ['begin','end']:
                    while not (root/('rtc-1-'+mark)).exists() and time.monotonic()<limit:time.sleep(.01)
                    if mark=='begin':(root/'rtc-1-ack').write_bytes(b'1')
                (root/'rtc-1-result').write_text(json.dumps({'a':fields,'b':fields}))
            reader=threading.Thread(target=fake_private_existing_receiver);reader.start()
            with obs.capture():
                self.assertIsNone(obs.summary(wait=0))
                time.sleep(1.86)
            reader.join(1)
            times,summary=obs.summary()
            self.assertTrue(times[0]<=700 and 1800<=times[1]<=3800)
            self.assertEqual(summary['b']['removed'],480)
