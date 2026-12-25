import unittest
from unittest.mock import patch
from pathlib import Path
from collect_managed_notices import managed_graph, check_delta, SNAP_KEY, MANAGED_WORKSPACE

class ManagedNoticePolicy(unittest.TestCase):
    def test_exact_delta(self):
        base={('relayhush-desktop','0.1.0-alpha.2'),('zip','9.10.1')}
        workspace={(p,'0.1.0-alpha.2') for p in MANAGED_WORKSPACE}
        valid=workspace|{('zip','9.10.1'),SNAP_KEY}
        check_delta(base,valid)
        for invalid in [valid-{SNAP_KEY},valid|{('novel','1')},valid|{('livekit','1')},valid-{('zip','9.10.1')},valid|{('relayhush-media','0.1.0-alpha.2')}]:
            with self.assertRaises(ValueError):check_delta(base,invalid)
    def test_graph_asks_explicit_managed_feature(self):
        with patch('collect_managed_notices.subprocess.check_output',return_value='snap v1.1.1\nrelayhush-manager v0.1.0-alpha.2\n') as cmd:
            self.assertIn(SNAP_KEY,managed_graph(Path('.')))
            args=cmd.call_args.args[0]
            self.assertIn('relayhush-desktop/managed',args)
            self.assertIn('relayhush-manager',args)
            self.assertIn('--locked',args)
            self.assertIn('--offline',args)
