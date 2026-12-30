import hashlib
import io
import json
from pathlib import Path
import tempfile
import tarfile
import unittest

import inventory
import review_evidence

class InventoryTests(unittest.TestCase):
    def test_graph_error(self):
        with self.assertRaises(ValueError):
            inventory.graph_keys('relayhush-desktop v0.1.0-alpha.2\nunexpected output')
    def test_ansi_duplication_marker_and_non_manifest_flags_are_not_cargo_features(self):
        colored='demo v1.0.0| \x1b[33m\x1b[2m(*)\x1b[39m\x1b[22m'
        with self.assertRaisesRegex(ValueError,'plain'):inventory.graph_keys(colored)
        with self.assertRaises(ValueError):inventory.graph_keys('demo v1.0.0|not a feature')
        self.assertEqual(inventory.graph_keys('demo v1.0.0| (*)'),{('demo','1.0.0'):['']})
        inventory.declared_activations(['','a','a,b'],{'features':{'a':[],'b':['a']}})
        with self.assertRaises(ValueError):inventory.declared_activations(['a,bogus'],{'features':{'a':[]}})
        with self.assertRaises(ValueError):inventory.declared_activations(['a,'],{'features':{'a':[]}})
    def test_graph_selects_package_feature_instances(self):
        self.assertEqual(inventory.graph_keys('abc v1.0.0|foo,bar\nabc v1.0.0|baz (*)\n'), {('abc','1.0.0'): ['bar,foo','baz']})
    def test_gated_licenses(self):
        for expression in ['MIT OR LGPL-2.1-only', 'GPL-3.0-only', 'MIT AND LicenseRef-X', 'MIT AND', 'MIT Apache-2.0', '(MIT OR Apache-2.0', '']:
            with self.assertRaises(ValueError):
                inventory.license_terms(expression)
        inventory.license_terms('MIT OR Apache-2.0')
        inventory.license_terms('(Apache-2.0 OR MIT) AND BSD-3-Clause')
    def test_missing_independent_lock(self):
        with self.assertRaises(ValueError):review_evidence.check(Path('.'), {}, {})
        with self.assertRaises(ValueError):review_evidence.check(Path('.'), {'status':'independently-reviewed-technical-evidence'}, {})
    def test_archive_validation(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory=Path(tmp)/'registry/src/source/demo-1.0.0'
            directory.mkdir(parents=True)
            data=b'license text'
            (directory/'LICENSE').write_bytes(data)
            archive=Path(tmp)/'registry/cache/source/demo-1.0.0.crate'
            archive.parent.mkdir(parents=True)
            with tarfile.open(archive, 'w:gz') as f:
                info=tarfile.TarInfo('demo-1.0.0/LICENSE')
                info.size=len(data)
                f.addfile(info,io.BytesIO(data))
            package={'name':'demo','version':'1.0.0','manifest_path':str(directory/'Cargo.toml')}
            checksum=hashlib.sha256(archive.read_bytes()).hexdigest()
            files, _=inventory.archive_notices(package, checksum)
            self.assertEqual(files, {'LICENSE':data})
            (directory/'LICENSE').write_bytes(b'tampered')
            with self.assertRaises(ValueError):inventory.archive_notices(package,checksum)
            (directory/'LICENSE').write_bytes(data)
            with self.assertRaises(ValueError):inventory.archive_notices(package,'0'*64)

if __name__=='__main__':unittest.main()
