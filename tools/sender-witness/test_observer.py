import os,sys,stat,tempfile,unittest
from pathlib import Path
from report import get_result,reduced
from prepare import single,arm

class StrictReduction(unittest.TestCase):
    def test_exact_private_values_no_arbitrary_text_or_fields(self):
        val=b'1000 1000 150000 50 13500 19'
        self.assertIn('rms_ppm=150000',reduced(val));self.assertEqual(reduced(b'INACTIVE'),'UNKNOWN_INACTIVE')
        for bad in (b'/secret',b'INACTIVE\n',b'1000 1000 140000 5000 2000 0',b'1000 500 1 1 1 0',b'600 601 2 0 311 1',b'1000 1000 150000 50 13500 221'):
            self.assertIsNone(reduced(bad))
    @unittest.skipUnless(sys.platform=='linux','private Linux fixture')
    def test_real_private_scope_refuses_symlink_and_other_readers(self):
        with tempfile.TemporaryDirectory(dir='/tmp',prefix='rhgui-') as name:
            r=Path(name);d=r/'a';d.mkdir(mode=0o700);p=d/'publisher-1-result';p.write_bytes(b'NO_STATS');p.chmod(0o600)
            self.assertEqual(get_result(d,1,os.geteuid()),'UNKNOWN_NO_STATS')
            p.chmod(0o644);self.assertIsNone(get_result(d,1,os.geteuid()))
            p.chmod(0o600);link=d/'publisher-2-result';link.symlink_to(p)
            with self.assertRaises(OSError):get_result(d,2,os.geteuid())
            self.assertIsNone(get_result(d,65,os.geteuid()))
    def test_overlay_fails_if_upstream_insertion_changed_or_duplicated(self):
        with self.assertRaises(ValueError):arm('not the original')
        with self.assertRaises(ValueError):single('fixed fixed','fixed','changed')
if __name__=='__main__':unittest.main()
