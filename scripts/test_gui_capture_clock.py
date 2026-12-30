"""Acquisition timestamps are diagnostic only. No PCM, speech matching, retries or gain changes."""
import unittest
class PlayoutClock(unittest.TestCase):
    def test_records_first_delivered_bytes_and_sample_landmarks_on_one_clock(self):
        from gui_capture_clock import DeliveryClock
        c=DeliveryClock(7.)
        c.started('a_input',7.002);c.started('b',7.008)
        for tag,base in [('a_input',7.1),('b',8.2)]:
            for i in range(1,21):c.read(tag,i*9600,base+(i-1)*.1)
        self.assertEqual(c.summary('a_input',192000), (2,100,100,1000,2000,100))
        self.assertEqual(c.summary('b',192000), (8,1200,1200,2100,3100,100))
        self.assertIsNone(c.summary('c',192000))
    def test_bad_timing_sizes_and_foreign_reader_never_become_evidence(self):
        from gui_capture_clock import DeliveryClock
        for tag,count,at in [('b',-2,.1),('unrecognized',9600,.1),('b',9600,-1),('b',9600,float('nan'))]:
            c=DeliveryClock(0.);c.started(tag,0.);c.read(tag,count,at)
            self.assertIsNone(c.summary(tag,count))
        c=DeliveryClock(0.);c.started('b',0.);c.read('b',9600,.1);c.read('b',9600,.2)
        self.assertIsNone(c.summary('b',9600))

    @unittest.skipUnless(__import__('sys').platform=='linux','actual Linux selector and fixture reader pipes')
    def test_existing_capture_entry_never_retimes_or_discards_bytes_for_observation(self):
        import subprocess,sys,tempfile,time
        from pathlib import Path
        from unittest.mock import patch
        import run_two_peer_media_lab as lab
        from run_sfu_loopback_lab import LabError
        from gui_capture_clock import DeliveryClock
        def supply(count):
            def start(family,argv,_env,_cwd,**kwargs):
                self.assertEqual(argv[0:2],['pacat','--record'])
                p=subprocess.Popen([sys.executable,'-c',f'import sys;sys.stdout.buffer.write(b"ab"*{count//2})'],
                                   start_new_session=True,stdout=kwargs['stdout'],stderr=subprocess.DEVNULL)
                family.append(p);return p
            return start
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/'a').mkdir()
            for clock in (None,DeliveryClock(time.monotonic())):
                with patch.object(lab,'spawn',supply(96000)):
                    family=[];got=lab.capture(root,{'a':{}},family,seconds=1,delivery_clock=clock)
                    self.assertEqual(got,{'a':b'ab'*48000});self.assertEqual(family,[])
                    if clock:self.assertIsNotNone(clock.summary('a',96000))
            clock=DeliveryClock(time.monotonic())
            with patch.object(lab,'spawn',supply(12000)),self.assertRaisesRegex(LabError,'CAPTURE_EOF'):
                lab.capture(root,{'a':{}},[],seconds=1,delivery_clock=clock)
            self.assertIsNone(clock.summary('a',96000))
