import unittest
from unittest.mock import Mock
class FixedExperiment(unittest.TestCase):
    def test_only_the_requested_a_stream_can_change_across_fixed_time_matched_observers(self):
        from gui_carrier_control import expectation,MARKS
        self.assertEqual(MARKS,((2,4),(12,14),(22,24),(32,34)))
        self.assertEqual([expectation('carrier-sham',i) for i in range(4)],[(False,False)]*4)
        self.assertEqual([expectation('carrier-toggle',i) for i in range(4)],[(False,False),(True,True),(True,False),(True,True)])
        for opt,idx in [('tones',0),('carrier-sham',4),('carrier-toggle',-1)]:
            with self.assertRaises(ValueError):expectation(opt,idx)
    def test_untouched_source_and_each_receiver_still_can_individually_fail(self):
        from gui_carrier_control import verdict
        from gui_mix_signal import expected_tracks
        expected=expected_tracks(40,35)|{('a_input',400):100,('b_input',700):100}
        ref={k:[1000]*10 for k in expected};sample={k:[10*v]*10 for k,v in expected.items()}
        self.assertTrue(all(verdict(sample,ref,False).values()))
        for key in (('a',700),('c',700),('b_input',700)):
            bad=sample|{key:[0]*10};self.assertFalse(verdict(bad,ref,False)[key]);self.assertEqual(sum(not a for a in verdict(bad,ref,False).values()),1)
        self.assertFalse(verdict(sample,ref,True)[('a',1300)])
