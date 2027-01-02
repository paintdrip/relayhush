"""Independent version-only scope checks: synthetic inputs, never Windows evidence."""
import hashlib
from pathlib import Path
import sys
import tempfile
from unittest import mock
import unittest
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools/native-notices'))
import gpui_v021_ordinary as v
from test_gpui_source_notices import historical_fixture, version_only_model

class VersionedOrdinary(unittest.TestCase):
    def test_exact_v021_lock_rekeys_seven_only(self):
        raw=version_only_model(historical_fixture('Cargo.lock'))
        self.assertEqual(hashlib.sha256(raw).hexdigest(),'382b321c8c2a58e34e2ad30ba921d98b918049b530563de88516c02e89d239f0')
        self.assertEqual(v.project_v021_lock(raw),historical_fixture('Cargo.lock'))
        for bad in (historical_fixture('Cargo.lock'),raw+b'\n',raw.replace(b'version = "0.2.1"',b'version = "0.2.0"',1),raw.replace(b'"chrono",',b'"chrono 0.4.47",',1)):
            with self.assertRaises(ValueError):v.project_v021_lock(bad)
    def test_archive_version_refuses_unknown_and_does_not_change_old(self):
        old=historical_fixture('workspace.toml')
        new=old.replace(b'[workspace.package]\nversion = "0.2.0"',b'[workspace.package]\nversion = "0.2.1"',1)
        self.assertEqual(v.source_prefix(old),'relayhush-0.2.0')
        self.assertEqual(v.source_prefix(new),'relayhush-0.2.1')
        with self.assertRaises(ValueError):v.source_prefix(new.replace(b'0.2.1',b'0.2.2'))
    def test_actual_rows_still_version_specific(self):
        rows=[{'name':'relayhush-desktop','version':'0.2.1','declared_license':'MIT','registry_sha256':None}, {'name':'chrono','version':'0.4.46','declared_license':'MIT OR Apache-2.0','registry_sha256':'a'*64}]
        got=v.project_v021_rows(rows)
        self.assertEqual(got[0]['version'],'0.2.0')
        self.assertEqual(rows[0]['version'],'0.2.1')
        self.assertEqual(got[1],rows[1])
        for bad in ([{**rows[0],'version':'0.2.0'}],[{**rows[0],'declared_license':'Apache-2.0'}],[{**rows[0],'registry_sha256':'a'*64}],[{**rows[0],'name':'relayhush-fake'}]):
            with self.assertRaises(ValueError):v.project_v021_rows(bad)
    def test_non_windows_refuses_before_subprocess_or_output(self):
        with tempfile.TemporaryDirectory() as d:
            out=Path(d)/'facts.json'
            with mock.patch.object(v.sys,'platform','linux'), mock.patch.object(v.subprocess,'check_output') as command:
                with self.assertRaisesRegex(ValueError,'Windows x64 only'):v.record(ROOT,out)
                command.assert_not_called()
            self.assertFalse(out.exists())
    def test_only_exact_same_repo_preparatory_pr_can_exercise_public_v021(self):
        doc=(ROOT/'.github/workflows/gpui-workbench.yml').read_text(encoding='utf-8')
        check=doc.split('      - name: Exercise .1 collector against frozen public source on this preparatory PR\n',1)[1].split('      - name:',1)[0]
        for required in ("runner.os == 'Windows'", "github.event_name == 'pull_request'", "github.repository == 'paintdrip/relayhush'", "github.event.pull_request.head.repo.full_name == 'paintdrip/relayhush'", "github.event.pull_request.head.ref == 'ci/gpui-source-version-selector-20270102'", "github.event.pull_request.base.ref == 'main'", "github.run_attempt == 1", "github.actor == 'paintdrip'", "steps.source_version.outputs.prefix == 'relayhush-0.2.0'", 'timeout-minutes: 15', 'fcde0dd876de8e903a91bff33a4ef3dd608128fb', '846c0bb5846abd16cb7798d005db50f0ba755a09', '$env:RUNNER_TEMP', 'fetch --depth 1 --no-tags', 'checkout --detach', 'gpui_v021_ordinary.py record --root', '431', 'Get-FileHash', 'release_clearance'):
            self.assertIn(required,check)
        for forbidden in ('actions/upload-artifact','actions/cache','git push','git merge','cargo build','--self-check','GITHUB_TOKEN'):
            self.assertNotIn(forbidden,check)
    def test_historical_and_current_workflow_domains(self):
        doc=(ROOT/'.github/workflows/gpui-workbench.yml').read_text(encoding='utf-8')
        self.assertIn('gpui_host_evidence.py --root . --output',doc)
        self.assertIn('gpui_v021_ordinary.py record --root . --output',doc)
        self.assertIn('name: gpui-v021-windows-source-graph',doc)
        self.assertIn('name: gpui-windows-source-graph',doc)
        self.assertIn('smoke_gpui_windows.ps1',doc)
        for f in ('gpui-workbench.yml','media-assisted-build.yml'):
            self.assertIn('gpui_v021_ordinary.py prefix',(ROOT/'.github/workflows'/f).read_text(encoding='utf-8'))
if __name__=='__main__':unittest.main()
