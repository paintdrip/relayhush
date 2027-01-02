"""Static scope only. The side workflow's actual native proof is separate."""
from pathlib import Path
import unittest

ROOT=Path(__file__).resolve().parents[1]

class PinsSideContract(unittest.TestCase):
    def test_isolated_branch_and_single_raster_artifact(self):
        workflow=(ROOT/'.github/workflows/diagnostic-linux-pins.yml').read_text(encoding='utf-8')
        self.assertIn('diagnostic/linux-pins-20270102',workflow)
        self.assertIn('contents: read',workflow)
        self.assertIn('persist-credentials: false',workflow)
        self.assertIn('cargo build --locked -p relayhush-desktop -p relayhush-server',workflow)
        self.assertIn('RELAYHUSH_LINUX_PINS_ONLY=1',workflow)
        self.assertIn('-nolisten tcp -noreset',workflow)
        self.assertEqual(workflow.count('actions/upload-artifact@v4'),1)
        self.assertEqual(workflow.count('pinned-chat.png'),1)
        self.assertIn('if: success()',workflow)
        self.assertIn('retention-days: 1',workflow)
        ordinary=(ROOT/'.github/workflows/gpui-workbench.yml').read_text(encoding='utf-8')
        self.assertNotIn('RELAYHUSH_LINUX_PINS_ONLY',ordinary)

    def test_shared_real_pin_assertions_and_distinct_completion(self):
        smoke=(ROOT/'scripts/smoke_gpui_window.py').read_text(encoding='utf-8')
        self.assertIn("pins_only = os.environ.get('RELAYHUSH_LINUX_PINS_ONLY') == '1'",smoke)
        self.assertIn('if measure and pins_only:',smoke)
        self.assertIn('if pins_only and filename !=',smoke)
        self.assertIn('if not measure and not pins_only:',smoke)
        self.assertIn('if not pins_only:',smoke)
        pin_phase=smoke[smoke.index('pin_room = api'):]
        for statement in ('old_id not in current', "pin_messages+'?include_pins=true'",'abs(y_after-y_before)<=3',
                          "node.getRoleName() == 'paragraph'", "tab_to(pin_row,'Архив:')", 'error.code!=403',
                          'actual subsequent other-room history refresh', 'ordinary refresh removes final unpinned strip'):
            self.assertIn(statement,pin_phase)
        self.assertLess(pin_phase.index('GPUI_NATIVE_PIN_STRIP_OFFSCREEN_RECENT_OLD_CONTEXT_KEYBOARD_AND_SCOPE_VERIFIED'),
                        pin_phase.index('GPUI_NATIVE_PINS_ONLY_DIAGNOSTIC_PASS'))
        self.assertLess(pin_phase.index('GPUI_NATIVE_PINS_ONLY_DIAGNOSTIC_PASS'),pin_phase.index('GPUI_NATIVE_MEMBER_PASS'))
