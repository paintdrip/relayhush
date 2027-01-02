"""Protect the isolated lab trigger expansion, not a substitute for live media."""
import ast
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
SAME_REPO_PR="(github.event_name == 'pull_request' && github.repository == 'paintdrip/relayhush' && github.event.pull_request.head.repo.full_name == 'paintdrip/relayhush')"
DIRECT_PR="    if: github.event_name != 'pull_request' || "+SAME_REPO_PR+"\n"
AUTH_PR=" || "+SAME_REPO_PR
AUTH_HISTORICAL="github.ref == 'refs/heads/media-authorized-group-evidence-20261228' || (github.event_name == 'push' && github.ref == 'refs/heads/main')"

def fixture_allows(guard, payload):
    """Evaluate only the equality and boolean terms of these two fixed guards."""
    if guard is None:
        return True
    def value(match):
        left,op,right=match.groups()
        same=payload.get(left)==right
        return str(same if op=='==' else not same)
    expression=re.sub(r"(github[.a-z_]+) (==|!=) '([^']+)'",value,guard)
    expression=expression.replace('&&',' and ').replace('||',' or ')
    def evaluate(node):
        if isinstance(node,ast.Constant) and type(node.value) is bool:return node.value
        if isinstance(node,ast.BoolOp) and isinstance(node.op,(ast.And,ast.Or)):
            values=[evaluate(n) for n in node.values]
            return all(values) if isinstance(node.op,ast.And) else any(values)
        raise AssertionError('unexpected workflow guard expression')
    return evaluate(ast.parse(expression,mode='eval').body)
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
                else:
                    self.assertIn(DIRECT_PR,source)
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
                else:source=source.replace(DIRECT_PR,'',1)
                self.assertEqual(hashlib.sha256(source.encode()).hexdigest(),expected)
    def test_same_repository_pr_only_and_historical_blue_paths(self):
        for name in LABS:
            source=(WORKFLOWS/name).read_text(encoding='utf-8')
            guards=re.findall(r"^    if: (.+)$",source,re.M)
            self.assertLessEqual(len(guards),1)
            guard=guards[0] if guards else None
            expected_guard=AUTH_HISTORICAL+AUTH_PR if name.startswith('authorized-') else DIRECT_PR.removeprefix('    if: ').strip()
            with self.subTest(name=name):
                self.assertEqual(guard,expected_guard)
                base={'github.event_name':'pull_request','github.repository':'paintdrip/relayhush',
                    'github.event.pull_request.head.repo.full_name':'paintdrip/relayhush',
                    'github.ref':'refs/pull/42/merge'}
                self.assertTrue(fixture_allows(guard,base))
                self.assertFalse(fixture_allows(guard,base|{'github.event.pull_request.head.repo.full_name':'fork-owner/relayhush'}))
                self.assertFalse(fixture_allows(guard,base|{'github.event.pull_request.head.repo.full_name':None}))
                self.assertFalse(fixture_allows(guard,base|{'github.repository':'fork-owner/relayhush'}))
                main={'github.event_name':'push','github.ref':'refs/heads/main','github.repository':'paintdrip/relayhush'}
                self.assertTrue(fixture_allows(guard,main))
                old=main|{'github.ref':'refs/heads/media-authorized-group-evidence-20261228'}
                self.assertTrue(fixture_allows(guard,old))
                if not name.startswith('authorized-'):
                    self.assertTrue(fixture_allows(guard,{'github.event_name':'workflow_call'}))
    def test_existing_main_postmerge_callers_retained(self):
        ci=(WORKFLOWS/'ci.yml').read_text(encoding='utf-8')
        for job,lab in [('verify-real-media','two-peer-media-lab.yml'),('verify-authorized-group','authorized-two-peer-media-lab.yml')]:
            self.assertIn(f"  {job}:\n    if: github.event_name == 'push' && github.ref == 'refs/heads/main'\n    uses: ./.github/workflows/{lab}\n",ci)

if __name__=='__main__':unittest.main()
