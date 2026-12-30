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
    def test_sound_row_handles_its_semantic_activation_on_itself_and_host_exercises_it(self):
        surface=(ROOT/'crates/desktop/src/gpui_shell/surface.rs').read_text(encoding='utf-8')
        row=surface[surface.index('"call-sounds"'):surface.index('if self.session.account.is_some()',surface.index('"call-sounds"'))]
        self.assertIn('AccessibleAction::Click', row)
        self.assertIn('Intent::Feedback(shown)',row)
        self.assertIn('owner.update',row)
        host=(ROOT/'scripts/smoke_gpui_windows.ps1').read_text(encoding='utf-8')
        probe=host[host.index('function Invoke-OwnedSoundSwitch('):host.index('function Assert-NoStagedPublisherAction')]
        for required in ('InvokePattern', '.Invoke()', '.ProcessId', 'OwnedForeground', 'FindOwn $after'):
            self.assertIn(required,probe)
        for fallback in ('KeysOwn','ClickOwn','SetFocus','Set-Content'):
            self.assertNotIn(fallback,probe)
        self.assertIn("Invoke-OwnedSoundSwitch 'Call sounds: On' 'Call sounds: Off'",host)
        self.assertIn("Invoke-OwnedSoundSwitch 'Call sounds: Off' 'Call sounds: On'",host)
    def test_not_implicitly_added_to_the_private_final_candidate(self):
        source=(ROOT/'scripts/smoke_gpui_windows.ps1').read_text(encoding='utf-8')
        self.assertIn('[switch]$VerifyShortcutEditor',source)
        self.assertIn('VerifyShortcutEditor=$true',(ROOT/'.github/workflows/gpui-windows-prepared.yml').read_text(encoding='utf-8'))
        for p in (ROOT/'.github/workflows').glob('*final*yml'):
            self.assertNotIn('VerifyShortcutEditor',p.read_text(encoding='utf-8'))
