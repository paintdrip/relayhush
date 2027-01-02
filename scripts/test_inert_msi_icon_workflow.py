"""Normal Windows Installer readback only: no release or installer execution."""
import unittest
from pathlib import Path
import inert_msi_icon_fixture as fixture

class InertIconWorkflow(unittest.TestCase):
    def test_windows_job_runs_full_readback_and_requires_all_cases(self):
        path=Path(__file__).resolve().parents[1]/'.github/workflows/inert-msi-icon.yml'
        contents=path.read_text(encoding='utf-8')
        for guard in ('runs-on: windows-2022','timeout-minutes: 5','contents: read',
                      'persist-credentials: false','--actual-windows-inert-db --verify-v021-inspector',
                      'INERT_MSI_ICON_READBACK_ONLY_PASS_NO_PACKAGE_OR_INSTALL','INERT_MSI_ICON_V021_INSPECTOR_MATCH_PASS'):
            self.assertIn(guard,contents)
        for name in ('EXACT','SAME_SIZE_SWAP','WRONG_PROPERTY','SECOND_STREAM'):
            self.assertIn('INERT_MSI_ICON_FIXTURE_'+name+'_PASS',contents)
        for forbidden in ('id-token:', 'packages: write','contents: write','upload-artifact',
                          'actions/cache','msiexec','workflow_dispatch','reserved/','gh release'):
            self.assertNotIn(forbidden,contents.lower())
    def test_failure_messages_expose_only_fixed_case_phase_and_numeric_native_code(self):
        self.assertEqual(fixture.bounded_failure('wrong_property','readback',ValueError('MSI database API error 1627')),
                         'INERT_MSI_ICON_FIXTURE_FAILED case=wrong_property phase=readback api=1627')
        self.assertEqual(fixture.bounded_failure('/private','untrusted',ValueError('/private/path: secret')),
                         'INERT_MSI_ICON_FIXTURE_FAILED case=setup phase=setup api=none')

if __name__=='__main__':unittest.main()
