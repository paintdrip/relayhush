import unittest
from pathlib import Path
from run_native_gui_voice_lab import showcase_sensitive


class ShowcaseTests(unittest.TestCase):
    def test_only_synthetic_visible_content(self):
        self.assertFalse(showcase_sensitive('Relayhush NightCrew Lobby Morgan Jules Голос'))
        for value in ['https://example.test/invite#abc','127.0.0.1:8080','Bearer ' + 'x'*32,
                      'eyJ'+'a'*32,'a'*44]:
            self.assertTrue(showcase_sensitive(value))

    def test_only_exact_path_and_after_positive_duplex(self):
        lab=(Path(__file__).parent/'run_native_gui_voice_lab.py').read_text(encoding='utf-8')
        after=lab.index("print('GUI_FOOTPRINT_DUPLEX_CONFIRMED")
        capture=lab.index('capture_connected_showcase(a,showcase_dir,desktop_json,')
        later=lab.index('a.mute()',capture)
        self.assertLess(after,capture)
        self.assertLess(capture,later)
        root=Path(__file__).resolve().parents[1]
        wf=(root/'.github/workflows/gpui-voice-lab.yml').read_text(encoding='utf-8')
        self.assertEqual(wf.count('uses: actions/upload-artifact@'),1)
        self.assertIn('gpui-voice-showcase/voice-connected.png',wf)
        self.assertIn("steps.default_voice.outcome == 'success'",wf)
        self.assertIn("github.event_name != 'push'",wf)
        self.assertIn("workflow_call:",wf)
        ci=(root/'.github/workflows/ci.yml').read_text(encoding='utf-8')
        self.assertIn("uses: ./.github/workflows/gpui-voice-lab.yml",ci)

        self.assertIn("gui.node('На связи с голосовым каналом',role_type='heading')",lab)
        self.assertIn("gui.press('Участники и громкость')",lab)
        self.assertIn("a.press('Назад')",lab)
        self.assertIn("gui.node('Настроить громкость: Jules (#'",lab)
        controls=(Path(__file__).parent/'gpui_fixture_controls.py').read_text(encoding='utf-8')
        devices=controls.split('    def select_input_output(self):',1)[1].split('    def unmute',1)[0]
        self.assertEqual(devices.count("self.press('Назад')"),2)
        self.assertIn("self.node('На связи с голосовым каналом',role_type='heading')",devices)



if __name__=='__main__':unittest.main()
