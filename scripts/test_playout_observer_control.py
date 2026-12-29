"""Fixed no-device control; never a way to turn a failed product observation into a pass."""
import os
import unittest
from unittest.mock import patch

class Protocol(unittest.TestCase):
    def test_exact_four_fresh_phases_and_role_reversal(self):
        from playout_observer_control import CASES
        self.assertEqual(CASES,(('BOTH_WARM',()),('A_STOPPED',('a',)),('B_STOPPED',('b',)),('BOTH_STOPPED',('a','b'))))
    def test_only_exact_only_known_open_output_owner_is_counted(self):
        from playout_observer_control import owned_output
        sink=[{'name':'out','index':3,'state':'RUNNING'}]
        mine={'sink':3,'properties':{'application.process.id':'52'},'corked':False}
        self.assertEqual(owned_output(sink,[mine],52,True),1)
        self.assertEqual(owned_output([{'name':'out','index':3,'state':'IDLE'}],[],52,False),0)
        for bad in ([mine,mine], [dict(mine,sink=9)], [dict(mine,corked=True)], [dict(mine,properties={})]):
            with self.assertRaises(ValueError):owned_output(sink,bad,52,True)
        with self.assertRaises(ValueError):owned_output(sink,[mine],52,False)
    def test_refuses_same_netns_before_generating_a_signal_or_opening_sound(self):
        from playout_observer_control import run
        with patch('playout_observer_control.speech.phrase',side_effect=AssertionError('unexpected TTS')) as p,patch('playout_observer_control.lab.start_pulse',side_effect=AssertionError('unexpected endpoint')) as q:
            with self.assertRaises(Exception):run(os.stat('/proc/self/ns/net').st_ino)
            p.assert_not_called();q.assert_not_called()

if __name__=='__main__':unittest.main()
