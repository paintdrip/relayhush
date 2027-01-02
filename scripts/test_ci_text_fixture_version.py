"""Your CI's local text fixture name reflects the exact manifest, not a release."""
from pathlib import Path
import unittest

ROOT=Path(__file__).resolve().parents[1]
CI=ROOT/'.github/workflows/ci.yml'

class TextFixtureVersion(unittest.TestCase):
    def test_current_fixture_uses_allowlisted_manifest_version_and_frozen_upload(self):
        flow=CI.read_text(encoding='utf-8')
        job=flow.split('  windows-text-preview:\n',1)[1].split('  verify-real-media:\n',1)[0]
        self.assertIn('id: text_fixture_version',job)
        self.assertIn("tomllib.load(open('Cargo.toml','rb'))['workspace']['package']['version']",job)
        self.assertIn("$version -notin @('0.2.0','0.2.1')",job)
        self.assertIn('"namespace=relayhush-$version-ci-text-fixture"',job)
        self.assertIn('RH_TEXT_FIXTURE_NAMESPACE: ${{ steps.text_fixture_version.outputs.namespace }}',job)
        self.assertIn('$namespace = $env:RH_TEXT_FIXTURE_NAMESPACE',job)
        self.assertIn("$namespace -notin @('relayhush-0.2.0-ci-text-fixture','relayhush-0.2.1-ci-text-fixture')",job)
        self.assertNotIn("$namespace = 'relayhush-0.2.0-ci-text-fixture'",job)
        # Exact historical upload path and branch remain; new version is excluded.
        self.assertIn("github.repository == 'paintdrip/relayhush' && github.ref == 'refs/heads/portable-publisher-adoption-20261228' && steps.text_fixture_version.outputs.version == '0.2.0'",job)
        self.assertIn('dist/relayhush-0.2.0-ci-text-fixture.zip',job)
        for marker in ('./scripts/build_and_verify_text_pe.ps1','scripts/smoke_text_package.py',
                       'scripts/verify_pe_imports.py','scripts/collect_portable_provenance_notices.py',
                       'scripts/release_archive_guard.py text'):
            self.assertIn(marker,job)

if __name__=='__main__':unittest.main()
