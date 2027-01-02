import array
import contextlib
import io
from pathlib import Path
import tempfile
from types import SimpleNamespace
import math
import unittest
from run_two_peer_media_lab import verify_audio, LabError, SAMPLE_RATE, report_screen_diagnostic, wait_markers


def samples(freq):
    return array.array('h', (int(8000*math.sin(2*math.pi*freq*i/SAMPLE_RATE))
                             for i in range(SAMPLE_RATE))).tobytes()


class AudioEvidence(unittest.TestCase):
    def test_requires_remote_not_local_signal(self):
        verify_audio(samples(700), 700, 400)
        with self.assertRaises(LabError):
            verify_audio(samples(400), 700, 400)
        with self.assertRaises(LabError):
            verify_audio(bytes(SAMPLE_RATE*2), 700, 400)

    def test_mute_does_not_accept_active_peer(self):
        verify_audio(bytes(SAMPLE_RATE*2), 700, 400, muted=True)
        with self.assertRaises(LabError):
            verify_audio(samples(700), 700, 400, muted=True)

    def test_short_or_truncated_capture_rejected(self):
        with self.assertRaises(LabError):
            verify_audio(b'\x00', 700, 400, muted=True)
        with self.assertRaises(LabError):
            verify_audio(bytes(100), 700, 400)


class ScreenFailureEvidence(unittest.TestCase):
    def test_side_workflow_is_same_real_isolated_run_and_read_only(self):
        root=Path(__file__).resolve().parents[1]
        ordinary=(root/'.github/workflows/authorized-two-peer-media-lab.yml').read_text(encoding='utf-8')
        diagnostic=(root/'.github/workflows/diagnostic-authorized-screen.yml').read_text(encoding='utf-8')
        self.assertIn('branches: [diagnostic/authorized-screen-20270102]',diagnostic)
        self.assertIn('contents: read',diagnostic)
        for guard in ("github.actor == 'paintdrip'", "github.run_attempt == '1'",
                      "toJSON(github.event.created) == 'true'", "github.event.before == '0000000000000000000000000000000000000000'",
                      "toJSON(github.event.forced) == 'false'", "toJSON(github.event.deleted) == 'false'",
                      "github.event.after == github.sha", "toJSON(github.event.repository.id) == '1511597455'",
                      "toJSON(github.event.repository.owner.id) == '108071652'"):
            self.assertIn(guard,diagnostic)
        self.assertNotIn('workflow_dispatch',diagnostic)
        self.assertNotIn('pull_request',diagnostic)
        self.assertNotIn('actions/upload-artifact@',diagnostic)
        self.assertEqual(ordinary[ordinary.index('    steps:'):],diagnostic[diagnostic.index('    steps:'):])
        source=(root/'crates/media/tests/two_peer_media.rs').read_text(encoding='utf-8')
        from run_two_peer_media_lab import SCREEN_CHECKPOINTS
        for checkpoints in SCREEN_CHECKPOINTS.values():
            for leaf,_ in checkpoints:self.assertIn('"'+leaf+'"',source)

    def test_only_fixed_last_screen_stage_and_exit_class_emitted(self):
        with tempfile.TemporaryDirectory() as name:
            root=Path(name)
            (root/'a-screen-started').write_bytes(b'ok')
            (root/'b-diag-replacement-selected').write_bytes(b'PRIVATE_VALUE_NOT_A_LOG')
            (root/'b-unrecognized-secret-name').write_bytes(b'ok')
            (root/'b-diag-replacement-frame').symlink_to(root/'a-screen-started')
            children=[SimpleNamespace(rh_lab_role='a',poll=lambda:None),SimpleNamespace(rh_lab_role='b',poll=lambda:101),SimpleNamespace(rh_lab_role='unknown',poll=lambda:1)]
            output=io.StringIO()
            with contextlib.redirect_stdout(output):report_screen_diagnostic(root,children)
            self.assertEqual(output.getvalue().splitlines(),[
                'TWO_PEER_SCREEN_DIAGNOSTIC role=A stage=PUBLISHED process=RUNNING',
                'TWO_PEER_SCREEN_DIAGNOSTIC role=B stage=REPLACEMENT_SELECTED process=EXIT_NONZERO'])
    def test_exit_receipt_does_not_weaken_original_screen_gate(self):
        with tempfile.TemporaryDirectory() as name:
            root=Path(name);(root/'b-diag-old-dropped').write_bytes(b'ok')
            private=root/'private-log';private.write_bytes(b'new explicit selection survives stale receiver drop: private value')
            child=SimpleNamespace(rh_lab_role='b',rh_private_log=private,poll=lambda:101)
            output=io.StringIO()
            with contextlib.redirect_stdout(output),self.assertRaisesRegex(LabError,'FAIL_PEER_SCREEN_REPLACEMENT_SELECT'):
                wait_markers(root,['b-screen-verified'],[child],'SCREEN')
            self.assertIn('role=B stage=OLD_DROPPED process=EXIT_NONZERO',output.getvalue())
            self.assertNotIn('private value',output.getvalue())
