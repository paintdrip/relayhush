from pathlib import Path
import unittest

class OwnedTermsReadback(unittest.TestCase):
    def test_exact_native_text_and_choice_before_receipt(self):
        root=Path(__file__).resolve().parents[1]
        helper=(root/'scripts/windows_portable_terms_ui.ps1').read_text()
        self.assertIn('SendMessageTimeoutW',helper)
        self.assertIn('0x000D',helper)
        self.assertIn('GetWindowThreadProcessId',helper)
        self.assertIn('GetDlgItem',helper)
        self.assertIn('0x00F5',helper)
        self.assertIn('GetForegroundWindow',helper)
        self.assertIn('expectedCaption',helper)
        self.assertIn('ExpectedTerms',helper)
        self.assertIn('Contains($expected)',helper)
        self.assertLess(helper.index('Contains($expected)'),helper.index('[RelayhushOwnedTerms]::Click($hw'))
