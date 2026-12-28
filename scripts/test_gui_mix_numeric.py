"""Offline geometry contracts for the native mixer GUI acceptance harness."""
import unittest
from run_native_gui_mix_lab import LabError, lane_rects, percent_point


def rows_for(points):
    rows = []
    for line, (label, x, y) in enumerate(points, 1):
        for i, word in enumerate(label.split()):
            rows.append(dict(text=word, block_num='1', par_num='1', line_num=str(line),
                             left=str(x*2+i*54), top=str(y*2-10), width='50', height='20'))
    return rows


class MixerGeometryTests(unittest.TestCase):
    def fixture(self):
        return rows_for([
            ('Only on your computer', 500, 300),
            ('Participant volume', 500, 330),
            ('Mute participant', 500, 395),
            ('Stream volume', 500, 420),
            ('Mute stream', 500, 480),
        ])

    def test_numeric_fields_are_in_disjoint_caption_bound_rows(self):
        voice, stream = lane_rects(self.fixture(), (1180, 760))
        self.assertLess(voice[1]+voice[3], stream[1])
        self.assertGreater(voice[0], 500)
        self.assertGreater(stream[0], 500)

    def test_reject_duplicate_and_unordered_labels(self):
        for points in [
            [('Participant volume', 500, 500)],
            [('Stream volume', 900, 420)],
        ]:
            with self.assertRaises(LabError):
                lane_rects(self.fixture()+rows_for(points), (1180, 760))

    def test_reject_wrong_or_ambiguous_value(self):
        rect = (100, 100, 180, 40)
        self.assertEqual(percent_point([(150,120)], rect), (150,120))
        for boxes in [[], [(150, 120), (200, 120)], [(150, 145)], [(90,120)]]:
            self.assertIsNone(percent_point(boxes, rect))


if __name__ == '__main__':
    unittest.main()
