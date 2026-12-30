"""Only bounded fixed native APM bitsets may leave the private fixture."""
import unittest
from headset_receipts import ReceiptReader

class ReceiptTests(unittest.TestCase):
    def test_fragmented_receipt_and_private_text(self):
        r=ReceiptReader()
        self.assertEqual(r.feed(b'private token not printed\nRELAYHUSH_HEADSET_FIXED_PROCESSI'),[])
        self.assertEqual(r.feed(b'NG flags=31\nRELAYHUSH_HEADSET_FIXED_PROCESSING flags=7\r\n'),[31,7])
        self.assertEqual(r.feed(b'RELAYHUSH_HEADSET_PROCESSING flags=31\n'),[])
        self.assertEqual(r.feed(b'prefix RELAYHUSH_HEADSET_FIXED_PROCESSING flags=31\nRELAYHUSH_HEADSET_FIXED_PROCESSING flags=32\n'),[])

    def test_no_middle_of_long_line_and_fixed_bound(self):
        r=ReceiptReader()
        self.assertEqual(r.feed(b'x'*10000),[])
        self.assertEqual(r.feed(b'RELAYHUSH_HEADSET_FIXED_PROCESSING flags=31\n'),[])
        values=r.feed(b'RELAYHUSH_HEADSET_FIXED_PROCESSING flags=31\n'*128)
        self.assertEqual(len(values),64)
        self.assertEqual(r.feed(b'RELAYHUSH_HEADSET_FIXED_PROCESSING flags=0\n'),[])
