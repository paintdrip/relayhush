"""Native focus and the exact authenticated member, never actual device content."""
from pathlib import Path
import unittest
BASE=Path(__file__).resolve().parents[1]
class MemberSlider(unittest.TestCase):
    def test_receipt_keeps_native_controls_in_the_tree(self):
        src=(BASE/'crates/desktop/src/gpui_shell/surface/native_media.rs').read_text(encoding="utf-8")
        member=src.split('for (t, pending) in roster {',1)[1].split('let mix = self.session.participant_mixer.get',1)[0]
        self.assertIn('.when(pending && self.mix_open', member)
        self.assertEqual(member.count('continue;'),1) # Only a genuinely collapsed member omits lanes.
        self.assertIn('AccessibleAction::Increment',src)
        self.assertIn('AccessibleAction::Decrement',src)
        self.assertIn('AccessibleAction::SetValue',src)
    def test_required_foreground_and_native_focus_for_member_keys(self):
        src=(BASE/'scripts/gpui_mix_fixture.py').read_text(encoding="utf-8")
        self.assertIn('getwindowfocus',src)
        self.assertIn('pyatspi.STATE_FOCUSED',src)
        self.assertNotIn('self.press(name)',src)
