import unittest
from gui_mix_signal import trace

class GeneratedReference(unittest.TestCase):
    def test_silent_step_cannot_hide_a_spur_or_use_a_real_source(self):
        from gui_tone_transfer_control import stimulus
        full=stimulus({700:100,900:40,1300:0})*10
        self.assertEqual(len(full),96000)
        self.assertTrue(all(3090<v<3110 for v in trace(full,700)))
        self.assertTrue(all(1230<v<1250 for v in trace(full,900)))
        self.assertTrue(all(v<1 for v in trace(full,1300)))
        self.assertEqual(stimulus({400:0}),bytes(9600))
        for bad in ({400:101},{441:50},{400:True}):
            with self.assertRaises(ValueError):stimulus(bad)
