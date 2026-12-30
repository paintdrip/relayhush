"""Abrupt SFU shutdown: one contiguous test-only monitor sample per actual GUI."""
import array, math, unittest
import run_two_peer_media_lab as lab
import run_native_gui_voice_lab as gui

class Tail(unittest.TestCase):
    def test_strict_same_silence_threshold_in_every_post_drain_second_and_both_clients(self):
        n = lab.SAMPLE_RATE
        quiet = bytes(2*n)
        voiced = array.array('h', (int(2000*math.sin(2*math.pi*400*i/n)) for i in range(n))).tobytes()
        a = quiet * 6
        b = voiced * 2 + quiet * 4
        stats = gui.loss_window_stats({'a':a,'b':b})
        self.assertEqual(len(stats['b']),6)
        self.assertGreater(stats['b'][0]['peer'],1000)
        self.assertTrue(gui.loss_window_is_quiet(stats))
        for bad in (voiced*6,quiet*5+voiced,quiet*2+voiced+quiet*3,voiced*3+quiet*3):
            self.assertFalse(gui.loss_window_is_quiet(gui.loss_window_stats({'a':bad,'b':b})))
        for bad in ({'a':a},{'a':a,'b':quiet*5},{'a':a,'b':b+b[:2]}):
            with self.assertRaises(lab.LabError):
                gui.loss_window_stats(bad)
