"""Contract: the real Windows member shortcut test cannot send arbitrary keys or touch another HWND."""
from pathlib import Path
import unittest

ROOT=Path(__file__).resolve().parents[1]
class ShortcutFixtureContract(unittest.TestCase):
    def test_only_fixed_editor_keys_and_member_window_can_receive_input(self):
        text=(ROOT/'scripts/smoke_gpui_windows.ps1').read_text(encoding='utf-8')
        start=text.index('function Test-ShortcutEditor ')
        stop=text.index('function Test-OwnedPalette',start)
        body=text[start:stop]
        self.assertIn('[RelayGpuiWindow]::OwnedForeground($h,$p.Id)',body)
        self.assertIn('Automation.InvokePattern',body)
        self.assertNotIn('SendWait',body)
        self.assertEqual(body.count("KeysOwn '^+m'"),2)
        for key in ["KeysOwn '{ESC}'","KeysOwn '^+d'","KeysOwn '{DELETE}'","KeysOwn '^w'"]:
            self.assertIn(key,body)
        self.assertIn('WINDOWS_GPUI_SHORTCUTS_PERSISTED_AFTER_RESTART',text)
    def test_not_implicitly_added_to_the_private_final_candidate(self):
        source=(ROOT/'scripts/smoke_gpui_windows.ps1').read_text(encoding='utf-8')
        self.assertIn('[switch]$VerifyShortcutEditor',source)
        self.assertIn('VerifyShortcutEditor=$true',(ROOT/'.github/workflows/gpui-windows-prepared.yml').read_text(encoding='utf-8'))
        for p in (ROOT/'.github/workflows').glob('*final*yml'):
            self.assertNotIn('VerifyShortcutEditor',p.read_text(encoding='utf-8'))
