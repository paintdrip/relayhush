"""The Linux hosted fixture keeps actual clipboard/process assertions intact."""
from pathlib import Path
import unittest

ROOT=Path(__file__).resolve().parents[1]


class LinuxFixtureContract(unittest.TestCase):
    def test_linux_fixture_waits_for_real_selection_transfer_and_keeps_private_xserver(self):
        workflow=(ROOT/'.github/workflows/gpui-workbench.yml').read_text(encoding='utf-8')
        smoke=(ROOT/'scripts/smoke_gpui_window.py').read_text(encoding='utf-8')
        self.assertIn('-nolisten tcp -noreset',workflow)
        self.assertIn("'-loops','1','-quiet'",smoke)
        self.assertIn('paste-owner content transfer',smoke)
        self.assertIn('Waiting for one selection request.',smoke)
        self.assertLess(smoke.index("cp.wait(timeout=5)"),smoke.index("sentinel=b'relayhush-independent-copy-check'"))
        self.assertIn('actual input copied back from named field:',smoke)
        self.assertIn("assert p.wait(timeout=8)==0",smoke)

    def test_native_entry_exercises_compact_menu_and_png_paste(self):
        smoke=(ROOT/'scripts/smoke_gpui_window.py').read_text(encoding='utf-8')
        for marker in ('GPUI_NATIVE_COMPACT_ACTIONS_AND_CTRL_V_PNG_CANCEL_SEND_VERIFIED','Действия сообщения · Finch','Прикрепить изображение','private PNG content transfer','cancel PNG preview'):
            self.assertIn(marker,smoke)
        source=(ROOT/'crates/desktop/src/gpui_shell/surface.rs').read_text(encoding='utf-8')
        self.assertNotIn('REACTION_EMOJI',source)
        self.assertNotIn('paste-chat-image',source)
        self.assertIn('Some("paperclip")',source)

    def test_resize_hides_only_real_chat_surface(self):
        smoke=(ROOT/'scripts/smoke_gpui_window.py').read_text(encoding='utf-8')
        self.assertIn('GPUI_NATIVE_NARROW_HIDDEN_DRAFT_AND_MENU_REVOKED_WIDE_PRESERVED',smoke)
        self.assertIn('resize to navigation-only invalidates hidden image and message actions',smoke)
        source=(ROOT/'crates/desktop/src/gpui_shell/surface.rs').read_text(encoding='utf-8')
        self.assertIn('self.window_layout(w).shows_chat()',source)
        self.assertIn('if !signed || layout.shows_chat()',source)
