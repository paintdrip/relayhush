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

if __name__=='__main__':unittest.main()
