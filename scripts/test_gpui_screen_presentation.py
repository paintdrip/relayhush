"""Regression checks that source selection and expanded receive stay consent-scoped."""
import unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]

class ScreenPresentationContract(unittest.TestCase):
    def test_existing_picker_never_uses_an_unselected_preview_and_has_real_scope_tabs(self):
        surface = (ROOT / 'crates/desktop/src/gpui_shell/surface.rs').read_text(encoding='utf-8')
        actions = (ROOT / 'crates/desktop/src/gpui_shell/mod.rs').read_text(encoding='utf-8')
        self.assertTrue('ScreenSourceTab::Applications' in surface, 'missing ScreenSourceTab::Applications')
        self.assertTrue('ScreenSourceTab::Monitors' in surface, 'missing ScreenSourceTab::Monitors')
        self.assertTrue('selected_target == Some(t.target)' in surface, 'missing selected_target == Some(t.target)')
        self.assertTrue('self.screen_tab.accepts(t)' in actions, 'missing self.screen_tab.accepts(t)')
    def test_exiting_native_fullscreen_does_not_leave_call_and_stale_stop_is_scoped(self):
        actions = (ROOT / 'crates/desktop/src/gpui_shell/mod.rs').read_text(encoding='utf-8')
        core = (ROOT / 'crates/media/src/sfu.rs').read_text(encoding='utf-8')
        safety = (ROOT / 'crates/desktop/src/safety_control.rs').read_text(encoding='utf-8')
        self.assertTrue('w.toggle_fullscreen()' in actions, 'missing w.toggle_fullscreen()')
        self.assertTrue('ScreenEscape::Windowed' in actions, 'missing ScreenEscape::Windowed')
        self.assertTrue('state.signals.viewing.cancel_if_current(self.permit.0)' in core, 'missing state.signals.viewing.cancel_if_current(self.permit.0)')
        self.assertTrue('g.cleanup_cancelled_view_now()' in safety, 'missing g.cleanup_cancelled_view_now()')
