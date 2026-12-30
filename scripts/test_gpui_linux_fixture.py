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
