"""No device: exact timestamps or refusal, never padding/stretching/second takes."""
import unittest
from bounded_window import Lane
class Window(unittest.TestCase):
    def make(self,delay=None):
        lane=Lane();seq=bytes(i%251 for i in range(960));t=1_000_000_000
        for i in range(1000):
            stamp=t+(i+1)*10_000_000+(delay(i) if delay else 0)
            lane.add(stamp,seq)
        return lane,seq,t
    def test_original_samples_and_exact_duration(self):
        d,x,t=self.make();r,g,s=d.take(t+2_000_000_000,5)
        self.assertEqual(r,x*500);self.assertEqual(g,10);self.assertEqual(s,0)
    def test_unseen_source_cannot_be_zero_filled_or_cropped_late(self):
        d,_,t=self.make()
        for start in (t-100_000_000,t+6_000_000_000):
            with self.assertRaises(ValueError):d.take(start,5)
    def test_a_real_gap_is_not_relabelled_silence(self):
        d,_,t=self.make(lambda i:80_000_000 if i>=300 else 0)
        with self.assertRaises(ValueError):d.take(t+2_000_000_000,5)
