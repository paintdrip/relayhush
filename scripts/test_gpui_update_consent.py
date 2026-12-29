"""Integration boundaries: prepared native controls share the controller's validation, never launch implicitly."""
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
def source(path):
    return (ROOT / path).read_text(encoding="utf-8")

class NativeUpdateConsent(unittest.TestCase):
    def test_corner_never_downloads_and_generic_button_does_not_run_a_helper(self):
        main = source("crates/desktop/src/gpui_shell/mod.rs")
        pane = source("crates/desktop/src/gpui_shell/surface/updates.rs")
        self.assertIn("Intent::DownloadUpdate(DownloadChoice::Integrity)", pane)
        self.assertIn("Intent::DownloadUpdate(DownloadChoice::PublisherWithHelperConsent)", pane)
        self.assertIn("self.session.update.download(choice)", main)
        self.assertNotIn(".download(true)", main)
        surface = source("crates/desktop/src/gpui_shell/surface.rs")
        corner = surface.split('"update-corner"', 1)[1].split('Look::Plain', 1)[0]
        self.assertIn("Intent::Pane(Pane::Updates)", corner)
        self.assertNotIn("DownloadUpdate", corner)
        self.assertIn("corner_label()", surface)

    def test_markerless_actual_windows_user_path_will_be_exercised(self):
        script = source("scripts/smoke_gpui_windows.ps1")
        self.assertIn("WINDOWS_GPUI_MARKERLESS_UPDATE_NO_OFFER_OR_HELPER_RU_EN", script)
        self.assertIn("Test-UnavailableUpdates", script)
        self.assertIn("WINDOWS_GPUI_REAL_STABLE_PORTABLE_AND_MSI_CHANNELS", script)
        self.assertIn("(check_updates_on_startup:false)", script)
        self.assertNotIn("Invoke-OwnedButton 'Проверить обновления'", script)
        self.assertIn("VerifyUnavailableUpdates=$true", source(".github/workflows/gpui-windows-prepared.yml"))

    def test_existing_download_has_a_separate_explicit_no_redownload_choice(self):
        ui = source('crates/desktop/src/gpui_shell/surface/updates.rs')
        controller = source('crates/desktop/src/update_ui.rs')
        present = source('crates/desktop/src/member_update_view.rs')
        self.assertIn('Intent::VerifyStagedPublisher',ui)
        self.assertIn('Verify this downloaded file',ui)
        self.assertIn('Проверить этот файл',ui)
        self.assertIn('Пакет повторно не скачивается',ui)
        self.assertIn('download.flavor()',present)
        self.assertIn('publisher_next_step(',present)
        self.assertIn('verify_staged_with_helper_consent',controller)
        crate = source('crates/updater/src/provenance.rs')
        verify = crate.split('pub fn verify_staged_publisher(',1)[1].split('// Keep the integrity-only',1)[0]
        self.assertNotIn('crate::download_verified(',verify)
        self.assertIn('windows::verify_download',verify)
        self.assertIn('if !staged_offer_agrees',verify)

    def test_normal_windows_app_never_exposes_staged_helper_in_idle_or_unmarked_states(self):
        smoke=source('scripts/smoke_gpui_windows.ps1')
        self.assertEqual(smoke.count('Assert-NoStagedPublisherAction'),3)
        self.assertIn('Publisher action available without an owned staged receipt',smoke)
