"""Private X-server readiness is retried, never redirected to another display."""
import subprocess, unittest
from unittest.mock import Mock
import run_native_gui_voice_lab as gui
class Display(unittest.TestCase):
    def test_slow_initial_display_can_become_ready_without_changing_auth_or_endpoint(self):
        env={'DISPLAY':':91','XAUTHORITY':'own-only'}
        probe=Mock(side_effect=[subprocess.TimeoutExpired('xdpyinfo',3),subprocess.CompletedProcess(['xdpyinfo'],1),subprocess.CompletedProcess(['xdpyinfo'],0)])
        gui.wait_private_x11(Mock(poll=Mock(return_value=None)),env,'.',probe,Mock(side_effect=[0,1,3,7]),lambda _:None)
        self.assertEqual(len(probe.call_args_list),3)
        for args,kwargs in probe.call_args_list:
            self.assertEqual(args[0],['xdpyinfo']);self.assertIs(kwargs['env'],env);self.assertLessEqual(kwargs['timeout'],3)
    def test_abandoned_or_expired_display_fails_closed(self):
        p=Mock(poll=Mock(return_value=4))
        with self.assertRaisesRegex(gui.LabError,'STARTUP'):gui.wait_private_x11(p,{},'.',Mock(),Mock(side_effect=[0,1]),lambda _:None)
        with self.assertRaisesRegex(gui.LabError,'READY'):gui.wait_private_x11(Mock(poll=Mock(return_value=None)),{},'.',Mock(),Mock(side_effect=[0,31]),lambda _:None)
