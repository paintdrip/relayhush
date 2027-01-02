"""Private fixture panic diagnostics retain only allowlisted typed receipts."""
import unittest
from gui_panic_receipts import PanicReceiptReader

class PanicReceiptTest(unittest.TestCase):
    def test_fragmented_typed_receipt_beats_generic_and_is_never_overwritten(self):
        r=PanicReceiptReader()
        for chunk in [b'thread main pani',b'cked at secret/path.rs:78:2:\n',b'RELAYHUSH_PRIVATE_PANIC site=GPUI_',b'CALL line=91 phase=PEER_START\n',b'fatal runtime error\n']:
            r.feed(chunk)
        r.finish()
        self.assertEqual(r.code,'GPUI_CALL_LINE_91_PHASE_PEER_START')
    def test_opaque_payload_unknown_site_invalid_line_and_phase_are_not_exported(self):
        r=PanicReceiptReader()
        r.feed(b'RELAYHUSH_PRIVATE_PANIC site=PRIVATE_TOKEN line=213 phase=SIGNALING\n'
               b'RELAYHUSH_PRIVATE_PANIC site=RUSTLS line=7 phase=PRIVATE_TOKEN\n'
               b'RELAYHUSH_PRIVATE_PANIC site=RUSTLS line=12345678 phase=SIGNALING\n'
               b'RELAYHUSH_PRIVATE_PANIC site=UNKNOWN line=4567 phase=SIGNALING\n')
        self.assertEqual(r.code,'UNCLASSIFIED')
        r.feed(b'RELAYHUSH_PRIVATE_PANIC site=UNKNOWN line=0 phase=SIGNALING\n')
        self.assertEqual(r.code,'UNKNOWN_LINE_0_PHASE_SIGNALING')
    def test_overlong_line_never_yields_embedded_fake_receipt_and_tail_is_bounded(self):
        r=PanicReceiptReader();r.feed(b'X'*10000+b'RELAYHUSH_PRIVATE_PANIC site=GPUI_CALL line=12 phase=CONNECTED\n')
        self.assertEqual(r.code,'UNCLASSIFIED')
        self.assertEqual(r.tail,b'')
        r.feed(b'thread private path panicked at payload\n')
        self.assertEqual(r.code,'NATIVE_PANIC')
    def test_specific_accessibility_marker_survives_generic_fallback(self):
        r=PanicReceiptReader();r.feed(b'Duplicate a11y node id secret\nthread private panicked at payload\n')
        self.assertEqual(r.code,'DUPLICATE_ACCESSIBILITY_ID')
        r.feed(b'RELAYHUSH_PRIVATE_PANIC site=GPUI_ACCESSIBILITY line=8 phase=CONNECTED\n')
        self.assertEqual(r.code,'GPUI_ACCESSIBILITY_LINE_8_PHASE_CONNECTED')
        r.feed(b'RELAYHUSH_PRIVATE_PANIC site=RUSTLS line=3 phase=STARTUP\n')
        self.assertEqual(r.code,'GPUI_ACCESSIBILITY_LINE_8_PHASE_CONNECTED')
