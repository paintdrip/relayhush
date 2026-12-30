import hashlib
from pathlib import Path
import tempfile
import unittest
import final_evidence_preflight as preflight

class EvidencePrerequisiteTests(unittest.TestCase):
    def test_ordinary_pr_scope_is_separate_from_frozen_and_foreign_events(self):
        env={'GITHUB_ACTIONS':'true','GITHUB_REPOSITORY':'paintdrip/relayhush','GITHUB_ACTOR':'paintdrip','GITHUB_EVENT_NAME':'pull_request','GITHUB_HEAD_REF':preflight.ORDINARY_BRANCH,'GITHUB_BASE_REF':'main','GITHUB_RUN_ATTEMPT':'1','RUNNER_ENVIRONMENT':'github-hosted','RUNNER_OS':'Windows'}
        event={'repository':{'full_name':'paintdrip/relayhush'},'pull_request':{'head':{'repo':{'full_name':'paintdrip/relayhush'},'ref':preflight.ORDINARY_BRANCH,'sha':'a'*40},'base':{'ref':'main','sha':'b'*40}}}
        self.assertEqual(preflight.ordinary_scope(env,'win32',event),('a'*40,'b'*40))
        for k,v in [('GITHUB_EVENT_NAME','push'),('GITHUB_HEAD_REF','media-native-rights-final-20261230-r3'),('GITHUB_ACTOR','not-owner'),('GITHUB_RUN_ATTEMPT','2')]:
            with self.assertRaises(ValueError):preflight.ordinary_scope(dict(env,**{k:v}),'win32',event)
        with self.assertRaises(ValueError):preflight.ordinary_scope(env,'linux',event)
    def test_exact_pinned_rust_notice_files_require_both_originals(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d).resolve();docs=root/'share/doc/rust/html';docs.mkdir(parents=True)
            with self.assertRaises(ValueError):preflight.rust_notice_files(root)
            files={'COPYRIGHT-library.html':b'<html>fixture library copyright</html>','COPYRIGHT.html':b'<html>fixture Rust copyright</html>'}
            for name,raw in files.items():(docs/name).write_bytes(raw)
            expected={name:{'size':len(raw),'sha256':hashlib.sha256(raw).hexdigest()} for name,raw in files.items()}
            self.assertEqual(preflight.rust_notice_files(root),expected)
            (docs/'COPYRIGHT.html').unlink()
            with self.assertRaises(ValueError):preflight.rust_notice_files(root)
    def test_explicit_docs_component_does_not_change_pinned_toolchain_or_target(self):
        args=preflight.rust_install_args(with_docs=True)
        self.assertIn('--component',args);self.assertEqual(args[-2:],['--component','rust-docs'])
        self.assertEqual(args[:-2],preflight.rust_install_args(with_docs=False))
