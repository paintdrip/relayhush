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

    def test_pin_strip_uses_real_history_bounds_and_explicit_old_context(self):
        smoke=(ROOT/'scripts/smoke_gpui_window.py').read_text(encoding='utf-8')
        workflow=(ROOT/'.github/workflows/gpui-workbench.yml').read_text(encoding='utf-8')
        # Static contract only: actual UI success is emitted exclusively by the
        # hosted fixture after the real HTTP and AT-SPI geometry assertions.
        for statement in ('old_id not in current', "pin_messages+'?include_pins=true'",
                          'visible_message(second_text) is None', 'y_after-y_before',
                          "tab_to(pin_row,'Архив:')", 'full_message(latest_text) is None',
                          "until(visible(latest_text),'explicit return reaches actual latest tail')",
                          'ordinary refresh removes final unpinned strip',
                          'actual subsequent other-room history refresh',
                          'GPUI_NATIVE_PIN_STRIP_OFFSCREEN_RECENT_OLD_CONTEXT_KEYBOARD_AND_SCOPE_VERIFIED'):
            self.assertIn(statement,smoke)
        self.assertLess(smoke.index('GPUI_NATIVE_TEXT_FOOTPRINT_PAIR_TRIAL_PASS'),smoke.index('Я уже на месте, жду вас.'))
        self.assertLess(smoke.index('y_after-y_before'),smoke.index("snap('pinned-chat.png')"))
        self.assertIn('runner.temp }}/gpui-screens/pinned-chat.png',workflow)

    def test_pin_channel_is_reached_through_real_navigation_after_collapsed_resize(self):
        smoke=(ROOT/'scripts/smoke_gpui_window.py').read_text(encoding='utf-8')
        pin_phase=smoke[smoke.index('pin_room = api'):]
        # The previous narrow/wide case intentionally leaves the sidebar closed.
        # The owner creates this channel after the member cached the group list.
        self.assertIn("if named('Night shift','push button') is None:",pin_phase)
        self.assertIn("click('Каналы','push button')",pin_phase)
        self.assertLess(pin_phase.index("click('Каналы','push button')"),pin_phase.index("click('Night shift','push button')"))
        self.assertLess(pin_phase.index("click('Night shift','push button')"),pin_phase.index("click('Вечер пятницы','push button')"))
        self.assertIn("api(path+'/channels',token=owner)",pin_phase)
        self.assertIn("node.getRoleName() == 'paragraph'",pin_phase)
        self.assertIn("abs(y_after-y_before)<=3",pin_phase)

    def test_resize_hides_only_real_chat_surface(self):
        smoke=(ROOT/'scripts/smoke_gpui_window.py').read_text(encoding='utf-8')
        self.assertIn('GPUI_NATIVE_NARROW_HIDDEN_DRAFT_AND_MENU_REVOKED_WIDE_PRESERVED',smoke)
        self.assertIn('resize to navigation-only invalidates hidden image and message actions',smoke)
        source=(ROOT/'crates/desktop/src/gpui_shell/surface.rs').read_text(encoding='utf-8')
        self.assertIn('self.window_layout(w).shows_chat()',source)
        self.assertIn('if !signed || layout.shows_chat()',source)
