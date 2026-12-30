import unittest,tempfile
from pathlib import Path
import msvc_license_identity as terms

class Identity(unittest.TestCase):
    def test_exact_edition_and_local_redist_identity(self):
        with tempfile.TemporaryDirectory() as name:
            vs=Path(name).resolve();vc=vs/'VC/Tools/MSVC/14.44.35207';vc.mkdir(parents=True)
            data={'installationPath':str(vs),'productId':'Microsoft.VisualStudio.Product.Enterprise','installationVersion':'17.14.123.4','isComplete':True,'catalog':{'productDisplayVersion':'17.14.1'}}
            p=vs/'Redist.txt';p.write_text('See https://learn.microsoft.com/en-us/visualstudio/releases/2022/redistribution\nlibcmt.lib\n')
            actual=terms.project([data],vs,vc)
            self.assertEqual(actual['edition'],'Enterprise')
            self.assertEqual(actual['compiler_default_version'],'14.44.35207')
            self.assertEqual(actual['installed_lists'][0]['relative_path'],'Redist.txt')
            self.assertEqual(actual['installed_lists'][0]['mentioned_static_libraries'],['libcmt.lib'])
            self.assertNotIn(str(vs),str(actual))
            with self.assertRaises(ValueError):terms.project([dict(data,productId='unexpected')],vs,vc)
            with self.assertRaises(ValueError):terms.project([dict(data,installationPath=str(vs/'other'))],vs,vc)
