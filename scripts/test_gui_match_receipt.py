"""Ambiguous fixture controls remain failures; only small counts can be printed."""
from pathlib import Path
import unittest
from gui_match_receipt import match_counts


class AmbiguousControl(unittest.TestCase):
    def test_duplicates_and_overlapping_boxes_remain_distinguishable(self):
        a, b = object(), object()
        receipt = match_counts([a, a, b], 2, lambda _: (700, 41, 126, 40))
        self.assertEqual(receipt, (2, 3, 3, 2, 3, 1, 0))

    def test_unavailable_bounding_boxes_are_not_rectangles_or_error_messages(self):
        def read(node):
            if node == 0:
                raise RuntimeError("PRIVATE FIXTURE TEXT")
            return (1, 1, 0, 0) if node == 1 else (1, 1, 20, 20)
        counts = match_counts(list(range(12)), 14, read)
        self.assertEqual(counts, (9, 9, 8, 8, 7, 2, 1))
        self.assertTrue(all(type(n) is int and 0 <= n <= 9 for n in counts))

    def test_an_ambiguous_control_never_turns_into_a_retry_or_click(self):
        src = Path(__file__).with_name("gpui_fixture_controls.py").read_text(encoding="utf-8")
        block = src.split("if len(found)>1:", 1)[1].split("time.sleep(.15)", 1)[0]
        self.assertIn("match_counts(", block)
        self.assertIn("raise LabError('FAIL_GPUI_AMBIGUOUS_CONTROL_'", block)
        self.assertNotIn("return found", block)
