"""Keep the settings sections and the actual GPUI fixture's assertions connected."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


class SettingsLayout(unittest.TestCase):
    def test_related_controls_stay_in_their_sections(self):
        source = (ROOT / 'crates/desktop/src/gpui_shell/surface.rs').read_text(encoding='utf-8')
        settings = source[source.index('fn settings('):source.index('fn dock(')]
        expected = [
            ('settings-profile', ('settings-open-profile',)),
            ('settings-appearance', ('language', 'theme', 'motion')),
            ('settings-application', ('updates', 'preview-owned-window')),
            ('settings-audio', ('voice-settings', 'call-sounds')),
            ('settings-hotkeys', ()),
            ('settings-account', ('copy-key', 'sign-out', 'forget')),
        ]
        for key, _ in expected:
            self.assertIn('"' + key + '"', settings, f'Missing settings section {key}')
        starts = [settings.index('"' + key + '"') for key, _ in expected]
        self.assertEqual(starts, sorted(starts))
        for (key, controls), start, end in zip(expected, starts, starts[1:] + [len(settings)]):
            for control in controls:
                self.assertIn('"' + control + '"', settings[start:end], f'{control} must be in {key}')
        hotkeys = settings[settings.index('"settings-hotkeys"'):settings.index('"settings-account"')]
        self.assertIn('hotkeys.child(self.shortcut_editor(prefs.hotkeys, p, cx))', hotkeys)
        editor = (ROOT / 'crates/desktop/src/gpui_shell/surface/hotkeys.rs').read_text(encoding='utf-8')
        self.assertIn('format!("hotkey-{i}")', editor)
        fixture = (ROOT / 'scripts/smoke_gpui_window.py').read_text(encoding='utf-8')
        self.assertIn('GPUI_NATIVE_SETTINGS_GROUPS_AND_NARROW_ROWS_VERIFIED', fixture)
