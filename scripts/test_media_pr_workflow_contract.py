"""Protect the isolated lab trigger expansion, not a substitute for live media."""
import hashlib
from pathlib import Path
import re
import unittest

ROOT=Path(__file__).resolve().parents[1]
WORKFLOWS=ROOT/'.github/workflows'
LABS={
    'two-peer-media-lab.yml':'b45680174685c57e0f6949a75019c5c4a1a0dda60e50fd5de963bf4532e68306',
    'authorized-two-peer-media-lab.yml':'c52289211906c8d9deda8f602f121bec57f44833c0643c9ffcfa7a01a1edbfcd',
}
SHARED={
    'crates/media/**',
    'crates/desktop/src/voice_ui.rs',
    'scripts/run_sfu_loopback_lab.py',
    'scripts/test_run_sfu_loopback_lab.py',
    'scripts/run_two_peer_media_lab.py',
    'scripts/test_run_two_peer_media_lab.py',
    'scripts/test_media_pr_workflow_contract.py',
}
AUTH_EXTRA={
    'crates/server/**',
    'scripts/run_authorized_two_peer_media_lab.py',
    'scripts/test_run_authorized_two_peer_media_lab.py',
}
AUTH_PR=" || (github.event_name == 'pull_request' && github.repository == 'paintdrip/relayhush')"
PR=r"^  pull_request:\n    paths:\n(?:      - '[^'\n]+'\n)+"

class MediaPRContract(unittest.TestCase):
    def test_exact_premerge_path_trigger(self):
        for name in LABS:
            with self.subTest(name=name):
                source=(WORKFLOWS/name).read_text(encoding='utf-8')
                matches=re.findall(PR,source,re.M)
                self.assertEqual(len(matches),1)
                paths=set(re.findall(r"^      - '([^']+)'$",matches[0],re.M))
                expected=SHARED|{'.github/workflows/'+name}
                if name.startswith('authorized-'):expected|=AUTH_EXTRA
                self.assertEqual(paths,expected)
                self.assertNotIn('pull_request_target:',source)
                self.assertIn('permissions:\n  contents: read\njobs:',source)
                self.assertNotIn('secrets.',source)
                if name.startswith('authorized-'):
                    self.assertIn(AUTH_PR,source)
    def test_untouched_historical_trigger_and_lab_implementation(self):
        # Remove only the reviewed new PR event and authorization clause.
        # All original workflow_call, push, permission, jobs, pins, binary
        # test runner, negative checks, namespace and no-upload bytes match
        # the historical merged 8bae82b source. A future intentional lab
        # change must separately review and update this baseline.
        for name,expected in LABS.items():
            with self.subTest(name=name):
                source=(WORKFLOWS/name).read_text(encoding='utf-8')
                source=re.sub(PR,'',source,count=1,flags=re.M)
                if name.startswith('authorized-'):source=source.replace(AUTH_PR,'',1)
                self.assertEqual(hashlib.sha256(source.encode()).hexdigest(),expected)
    def test_existing_main_postmerge_callers_retained(self):
        ci=(WORKFLOWS/'ci.yml').read_text(encoding='utf-8')
        for job,lab in [('verify-real-media','two-peer-media-lab.yml'),('verify-authorized-group','authorized-two-peer-media-lab.yml')]:
            self.assertIn(f"  {job}:\n    if: github.event_name == 'push' && github.ref == 'refs/heads/main'\n    uses: ./.github/workflows/{lab}\n",ci)

if __name__=='__main__':unittest.main()
