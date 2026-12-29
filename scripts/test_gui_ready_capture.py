import unittest
from unittest.mock import patch

class ReadyCaptureContract(unittest.TestCase):
    def test_requires_contiguous_original_reader_counts_from_every_exact_private_role(self):
        from gui_ready_capture import ReadyClock
        clock=ReadyClock(('a','b'),0.)
        for r in ('a','b'):clock.started(r,.001)
        clock.read('a',9600,.101);clock.read('b',9598,.102)
        clock.read('c',9600,.102);self.assertFalse(clock.ready.is_set())
        clock.read('b',9600,.103);self.assertTrue(clock.ready.is_set())
        self.assertAlmostEqual(clock.ready_at,.103)
        clock.read('a',9900,.120);self.assertAlmostEqual(clock.ready_at,.103)
    def test_never_confirms_nonmonotonic_failed_or_partial_open(self):
        from gui_ready_capture import ReadyClock
        clock=ReadyClock(('a','b'),0.);clock.started('a',.1);clock.started('b',.15)
        clock.read('a',9600,.2);clock.read('b',500,.199);clock.read('b',9600,.16)
        self.assertFalse(clock.ready.is_set())
    def test_refuses_foreign_socket_or_unbounded_duration_before_starting_any_reader(self):
        from gui_ready_capture import ContinuousCapture
        from unittest.mock import Mock
        with patch('gui_ready_capture.speech.check_scope',side_effect=ValueError('bad scope')),patch('gui_ready_capture.lab.capture') as read:
            with self.assertRaises((ValueError,TypeError)):ContinuousCapture(None,{'a':{},'b':{}},seconds=9,inputs=False)
            with self.assertRaises((ValueError,TypeError)):ContinuousCapture(None,{'a':{},'b':{}},seconds=14,inputs=False)
            read.assert_not_called()
