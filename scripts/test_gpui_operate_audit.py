"""The native Operate audit's key controls and real high-DPI fixture stay wired."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


class OperateAudit(unittest.TestCase):
    def test_native_field_uses_permanent_control_outline(self):
        source = (ROOT / 'crates/desktop/src/gpui_shell/input.rs').read_text(encoding='utf-8')
        render = source[source.index('impl Render for TextInput'):]
        self.assertIn('.border_color(rgb(self.colors.control))', render)
        self.assertIn('.focus_visible', render)

    def test_pointer_styles_do_not_hide_keyboard_focus(self):
        source = (ROOT / 'crates/desktop/src/gpui_shell/surface.rs').read_text(encoding='utf-8')
        controls = source[source.index('Look::Plain | Look::Symbol => b'):source.index('Look::Flat | Look::Option', source.index('Look::Plain | Look::Symbol => b'))]
        for line in controls.splitlines():
            if '.hover(' in line or '.active(' in line:
                self.assertNotIn('.border_color(', line, 'a pointer rule must not erase the focus-visible ring')
        self.assertIn('.focus_visible', source[:source.index('Look::Plain | Look::Symbol => b')])

    def test_account_footer_has_a_stable_discoverable_action(self):
        source = (ROOT / 'crates/desktop/src/gpui_shell/surface.rs').read_text(encoding='utf-8')
        footer = source[source.index('"open-own-profile"'):source.index('fn content(')]
        self.assertIn('icon("next"', footer)
        self.assertIn('.border_1()', footer)
        self.assertIn('Role::Button', footer)

    def test_real_native_fixture_has_200_percent_and_keyboard_activation(self):
        fixture = (ROOT / 'scripts/smoke_gpui_window.py').read_text(encoding='utf-8')
        self.assertIn('for scale in (1.25,1.50,2.00):', fixture)
        self.assertIn('GPUI_NATIVE_KEYBOARD_TAB_AND_SPACE_VERIFIED', fixture)
        # The CI X11 display must accommodate a real 1100x730 logical window at 2x.
        workflow = (ROOT / '.github/workflows/gpui-workbench.yml').read_text(encoding='utf-8')
        self.assertIn('2600x1800x24', workflow)
