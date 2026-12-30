import os,tempfile,unittest
from pathlib import Path
from compare import checked,derive,once,safe_work,build_speex,pinned_sources
class ReproducibleInputs(unittest.TestCase):
    def test_derivation_has_fixed_native_and_independent_cases(self):
        cpp,driver=derive()
        self.assertIn('cfg.echo_canceller.enabled=(policy<=5||policy==10);',cpp)
        self.assertIn('ec.delay.use_external_delay_estimator=true',cpp)
        self.assertIn('alt.capture(in.data(),far.data())',cpp)
        self.assertIn('(0,5,6,7,8,9,10)',driver)
        self.assertIn('env.field_trials().IsEnabled',cpp)
    def test_primary_sources_and_wrong_archive_rejected(self):
        self.assertEqual(len(pinned_sources()),5)
        with tempfile.TemporaryDirectory() as td:
            a=Path(td)/'not-source';a.write_bytes(b'wrong')
            with self.assertRaises(ValueError):build_speex(a,Path(td))
            self.assertFalse((Path(td)/'speexdsp-1.2.1').exists())
    def test_unavailable_existing_or_duplicate_not_accepted(self):
        with self.assertRaises(ValueError):once('aa','a','new')
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises((ValueError,FileExistsError)):safe_work(Path(td))
            n=Path(td)/'child';safe_work(n);self.assertEqual(n.stat().st_mode&0o777,0o700)
if __name__=='__main__':unittest.main()
