import hashlib
import os
from pathlib import Path
import contextlib
import io
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import final_evidence_preflight as preflight


@unittest.skipUnless(sys.platform == 'win32' and sys.maxsize > 2**32, 'requires x64 Windows PowerShell')
class WindowsPowerShellChildTests(unittest.TestCase):
    project = Path(__file__).resolve().parents[1]

    def test_real_system_hash_and_runtime_commands_with_foreign_parent_path(self):
        base = dict(os.environ, PSModulePath=str(self.project / 'absent-modules'))
        ok, facts = preflight.powershell_probe(self.project, tempfile.gettempdir(), base, fixed=True)
        self.assertTrue(ok, facts)
        self.assertIn('RH_PS_CMD Get-FileHash', facts['phases'])
        self.assertIn('RH_PS_CMD Get-Command', facts['phases'])
        for name in ('Split-Path', 'Join-Path', 'Set-Content', 'Sort-Object', 'Compare-Object', 'Out-Null'):
            self.assertIn('RH_PS_CMD ' + name, facts['phases'])

    def run_child(self, command):
        child = preflight.contained.windows_powershell_env(os.environ)
        return subprocess.run(
            [preflight.contained.windows_powershell(child), '-NoProfile', '-NonInteractive',
             '-Command', "$ErrorActionPreference='Stop';" + command],
            env=child, cwd=self.project, capture_output=True, timeout=30)

    def test_wrong_digest_fails_at_comparison(self):
        result = self.run_child(
            "& ./scripts/verify_windows_powershell_child.ps1 -ProbeFile ./LICENSE -ExpectedSha256 ('0'*64)")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(b'Inert SHA-256 provider mismatch', result.stderr)
        self.assertNotIn(preflight.MARKER.encode(), result.stdout)

    def test_alias_is_refused_before_hash_invocation(self):
        result = self.run_child(
            "function Invoke-InertHash { throw 'unexpected alias invocation' };"
            "Set-Alias -Name Get-FileHash -Value Invoke-InertHash;"
            "& ./scripts/verify_windows_powershell_child.ps1 -ProbeFile ./LICENSE -ExpectedSha256 ('0'*64)")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(b'FileHash provenance mismatch', result.stderr)
        self.assertNotIn(b'unexpected alias invocation', result.stderr)

    def test_foreign_utility_function_is_refused_even_under_same_module_name(self):
        result = self.run_child(
            ". ./scripts/windows_ps51_system_modules.ps1;"
            "$other = New-Module -Name Microsoft.PowerShell.Utility -ScriptBlock {"
            "  function Get-FileHash { throw 'unexpected module invocation' } };"
            "Import-Module -ModuleInfo $other -Force;"
            "if ((Get-Command Get-FileHash).Module -ne $other) {exit 2};"
            "Assert-RelayhushSystemFileHash")
        self.assertEqual(result.returncode, 1)
        self.assertIn(b'FileHash provenance mismatch', result.stderr)


class EvidencePrerequisiteTests(unittest.TestCase):
    def test_only_the_original_hash_failure_counts_as_legacy_reproduction(self):
        import probe_final_evidence_prerequisites as probe
        facts = dict(exit=1, command_not_found=True, known_missing_command='Get-FileHash',
                     phases=['RH_PS_STAGE inert-Get-FileHash'])
        self.assertTrue(probe.legacy_hash_failure(facts))
        for invalid in (dict(exit=0), dict(command_not_found=False), dict(known_missing_command=None),
                        dict(known_missing_command='Select-Object'),
                        dict(phases=facts['phases'] + ['RH_PS_CMD Get-FileHash'])):
            self.assertFalse(probe.legacy_hash_failure({**facts, **invalid}))

    def test_ordinary_command_failures_do_not_publish_paths_or_private_text(self):
        def malformed():
            raise TypeError('C:/private/fixture-candidate.txt')
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertEqual(preflight.run_ordinary_probe(malformed, 'RH_TEST'), 1)
        self.assertIn('RH_TEST_BLOCKED', output.getvalue())
        self.assertIn(hashlib.sha256(b'C:/private/fixture-candidate.txt').hexdigest(), output.getvalue())
        self.assertNotIn('fixture-candidate', output.getvalue())

    def test_public_projection_diagnostics_only_expose_known_codes(self):
        import final_native_review_rendezvous as public
        for reason in ('PUBLIC_GN_INPUT_CHANGED', 'PUBLIC_PRIVATE_FIXTURE_DATA'):
            def blocked():
                raise public.RendezvousError(reason)
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                self.assertEqual(preflight.run_ordinary_probe(blocked, 'RH_TEST'), 1)
            self.assertEqual(reason in output.getvalue(), reason=='PUBLIC_GN_INPUT_CHANGED')

    def test_ordinary_pr_scope_is_separate_from_frozen_and_foreign_events(self):
        env={'GITHUB_ACTIONS':'true','GITHUB_REPOSITORY':'paintdrip/relayhush','GITHUB_ACTOR':'paintdrip','GITHUB_EVENT_NAME':'pull_request','GITHUB_HEAD_REF':preflight.ORDINARY_BRANCH,'GITHUB_BASE_REF':'main','GITHUB_RUN_ATTEMPT':'1','RUNNER_ENVIRONMENT':'github-hosted','RUNNER_OS':'Windows'}
        event={'repository':{'full_name':'paintdrip/relayhush'},'pull_request':{'head':{'repo':{'full_name':'paintdrip/relayhush'},'ref':preflight.ORDINARY_BRANCH,'sha':'a'*40},'base':{'ref':'main','sha':'b'*40}}}
        self.assertEqual(preflight.ordinary_scope(env,'win32',event),('a'*40,'b'*40))
        for k,v in [('GITHUB_EVENT_NAME','push'),('GITHUB_HEAD_REF','media-native-rights-final-20261231-r4'),('GITHUB_ACTOR','not-owner'),('GITHUB_RUN_ATTEMPT','2')]:
            with self.assertRaises(ValueError):preflight.ordinary_scope(dict(env,**{k:v}),'win32',event)
        with self.assertRaises(ValueError):preflight.ordinary_scope(env,'linux',event)
    def test_exact_pinned_rust_notice_files_require_both_originals(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d).resolve();docs=root/'share/doc/rust';(docs/'html').mkdir(parents=True)
            with self.assertRaises(ValueError):preflight.rust_notice_files(root)
            files={'COPYRIGHT-library.html':b'<html>fixture library copyright</html>','COPYRIGHT.html':b'<html>fixture Rust copyright</html>'}
            expected={name:{'size':len(raw),'sha256':hashlib.sha256(raw).hexdigest()} for name,raw in files.items()}
            for name,raw in files.items():(docs/'html'/name).write_bytes(raw)
            with self.assertRaises(ValueError):preflight.rust_notice_files(root)
            for name,raw in files.items():(docs/name).write_bytes(raw)
            with self.assertRaises(ValueError):preflight.rust_notice_files(root)
            with patch.object(preflight.rust_notices, 'ORIGINALS', expected):
                self.assertEqual(preflight.rust_notice_files(root),expected)
                for name, raw in files.items():
                    (docs/name).write_bytes(raw[:-1]+b'!')
                    with self.assertRaises(ValueError):preflight.rust_notice_files(root)
                    (docs/name).unlink()
                    with self.assertRaises(ValueError):preflight.rust_notice_files(root)
                    (docs/name).write_bytes(raw)
    def test_explicit_docs_component_does_not_change_pinned_toolchain_or_target(self):
        args=preflight.rust_install_args(with_docs=True)
        self.assertIn('--component',args);self.assertEqual(args[-2:],['--component','rust-docs'])
        self.assertEqual(args[:-2],preflight.rust_install_args(with_docs=False))
