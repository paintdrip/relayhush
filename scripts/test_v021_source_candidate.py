"""The version-only source preflight must not accept changed registry or old approval bytes."""
from pathlib import Path
import unittest
from check_v021_source_candidate import project_lock,normalize_graph,exact_replacement,PRODUCTS

PACKAGE=b'[[package]]\nname = "relayhush-desktop"\nversion = "0.2.1"\ndependencies = [\n "serde",\n]\n'

class CandidateVersion(unittest.TestCase):
    def test_exact_package_version_projection_is_not_a_global_rewrite(self):
        rows=b''.join(PACKAGE.replace(b'relayhush-desktop',name.encode()) for name in sorted(PRODUCTS))
        registry=b'[[package]]\nname = "registry-fixture"\nversion = "0.2.1"\nsource = "registry+https://github.com/rust-lang/crates.io-index"\n'
        self.assertEqual(project_lock(rows+registry),rows.replace(b'0.2.1',b'0.2.0')+registry)

    def test_lock_rejects_duplicate_wrong_or_external_product_row(self):
        rows=b''.join(PACKAGE.replace(b'relayhush-desktop',name.encode()) for name in sorted(PRODUCTS))
        for bad in (rows+PACKAGE,rows.replace(b'version = "0.2.1"',b'version = "0.2.0"',1),rows.replace(b'dependencies = [',b'source = "registry+https://github.com/rust-lang/crates.io-index"\ndependencies = [',1)):
            with self.assertRaises(ValueError):project_lock(bad)

    def test_graph_maps_only_the_local_first_party_version_and_preserves_feature_rows(self):
        a='relayhush-desktop v0.2.0 (/old/path)|MIT|gpui-shell,stable-client\narboard v3.7.0|MIT OR Apache-2.0|image-data\nfixture v0.2.1|MIT|clock\n'
        b=a.replace('relayhush-desktop v0.2.0 (/old/path)','relayhush-desktop v0.2.1 (/new/path)')
        self.assertEqual(normalize_graph(a,'0.2.0'),normalize_graph(b,'0.2.1'))
        self.assertNotEqual(normalize_graph(a,'0.2.0'),normalize_graph(b.replace('image-data','image-data,other'),'0.2.1'))
        for bad in (b.replace('(/new/path)',''),b.replace('relayhush-desktop v0.2.1','relayhush-desktop v0.2.0')):
            with self.assertRaises(ValueError):normalize_graph(bad,'0.2.1')

    def test_nonversion_delta_must_not_be_rebound(self):
        exact_replacement(b'version=old\nlicense=MIT',b'version=new\nlicense=MIT',b'version=old',b'version=new')
        with self.assertRaises(ValueError):exact_replacement(b'version=old\nlicense=MIT',b'version=new\nlicense=other',b'version=old',b'version=new')
