"""One ordinary Cargo member binary; legacy evidence must positively opt out of GPUI."""
from pathlib import Path
import unittest
import tomllib
ROOT=Path(__file__).resolve().parents[1]
class MemberShell(unittest.TestCase):
    def test_normal_cargo_member_is_gpui_but_does_not_download_voice_or_enable_devices(self):
        features=tomllib.loads((ROOT/'crates/desktop/Cargo.toml').read_text(encoding='utf-8'))['features']
        self.assertEqual(features['default'],['gpui-shell']);self.assertIn('gpui-shell',features['stable-client']);self.assertNotIn('voice',features['gpui-shell'])
        code=(ROOT/'crates/desktop/src/main.rs').read_text(encoding='utf-8');self.assertIn('#[cfg(not(feature = "gpui-shell"))]\nfn run_legacy',code)
    def test_hosted_native_member_journeys_really_build_the_unadorned_default_and_voice_feature(self):
        gui=(ROOT/'.github/workflows/gpui-workbench.yml').read_text(encoding='utf-8');voice=(ROOT/'.github/workflows/gpui-voice-lab.yml').read_text(encoding='utf-8')
        build=next(l for l in gui.splitlines() if 'cargo build --locked -p relayhush-desktop' in l)
        self.assertNotIn('--features',build);self.assertNotIn('--no-default-features',build)
        self.assertIn('smoke_gpui_window.py',gui);self.assertIn('smoke_gpui_windows.ps1',gui)
        self.assertIn('cargo build -p relayhush-desktop --features voice --locked',voice)
    def test_historical_renderers_and_manual_source_flavors_are_selected_explicitly(self):
        for f in ('native-gui-voice-lab.yml','native-participant-mix-gui-lab.yml','gruvbox-ux-lab.yml','gruvbox-polish-v2-lab.yml','desktop-ux-lab.yml','desktop-outline-ux-lab.yml','private-avatars-lab.yml'):
            source=(ROOT/'.github/workflows'/f).read_text(encoding='utf-8')
            rows=[l for l in source.splitlines() if 'cargo build' in l and ('--workspace' in l or '-p relayhush-desktop' in l)]
            self.assertTrue(rows,f)
            for row in rows:self.assertIn('--no-default-features',row,f)
        src=(ROOT/'tools/voice-setup/voice-setup.ps1').read_text(encoding='utf-8');command=next(l for l in src.splitlines() if 'cargo build --frozen' in l)
        self.assertIn('--no-default-features',command)
        self.assertIn('--no-default-features',(ROOT/'scripts/build_and_verify_text_pe.ps1').read_text(encoding='utf-8'))
