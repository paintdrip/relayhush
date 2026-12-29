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
