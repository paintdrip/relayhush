import unittest
from pathlib import Path
import collect_portable_provenance_notices as p

class ScopeTests(unittest.TestCase):
    def test_exact_delta(self):
        base={(name,'0.1.0-alpha.3') for name in p.base.TEXT_WORKSPACE}|{('serde','1.0.230')}
        p.check_delta(base,base|{p.SNAP})
        for altered in (base,base|{p.SNAP,('other','1')},(base-{('serde','1.0.230')})|{p.SNAP},base|{p.SNAP,('webrtc-sys','0.4.2')}):
            with self.assertRaises(ValueError):p.check_delta(base,altered)
    def test_derived_audit(self):
        audit=p.derived_audit(Path(p.__file__).parent)
        keys={(x['name'],x['version']) for x in audit['packages']}
        self.assertIn(p.SNAP,keys)
        self.assertEqual(len(keys),len(audit['packages']))
        self.assertEqual(len(keys),226)

    def test_production_and_adoption_share_exact_derived_gate(self):
        root=Path(__file__).resolve().parents[1]
        flow=(root/'.github/workflows/ci.yml').read_text(encoding='utf-8')
        verify=(root/'scripts/verify_final_text_release.sh').read_text(encoding='utf-8')
        self.assertIn('collect_portable_provenance_notices.py "$package/third-party"',flow)
        self.assertEqual(flow.count('bash scripts/verify_final_text_release.sh publish'),2)
        self.assertIn('--evidence BUILD-PE-EVIDENCE.json --portable-provenance',verify)
        self.assertNotIn('--audit ',verify)
        self.assertIn('verify-portable-publisher]',flow.split('  publish-alpha:')[1])
        self.assertIn("github.ref == 'refs/heads/main'",flow.split('  publish-alpha:')[1].split('needs:')[0])
        build=(root/'scripts/build_and_verify_text_pe.ps1').read_text(encoding='utf-8')
        self.assertIn("if ($pkg -eq 'relayhush-desktop') { $feature = @('--features','portable-provenance') }",build)
        self.assertIn('Portable publisher verification compiled: true',build)

if __name__=='__main__':unittest.main()
