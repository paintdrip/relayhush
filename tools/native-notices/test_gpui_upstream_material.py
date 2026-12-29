"""Registry/author material integration, neither a license decision nor a PE check."""
import hashlib
from pathlib import Path
import tempfile
import unittest

import gpui_upstream_material as subject

HERE=Path(__file__).resolve().parent
REG='registry+https://github.com/rust-lang/crates.io-index'

class UpstreamMaterial(unittest.TestCase):
    def setUp(self):
        self.ref=subject.load_reference(HERE)
        self.key=('svg_fmt','0.4.5')
        self.p={'name':'svg_fmt','version':'0.4.5','source':REG,'repository':'https://github.com/nical/rust_debug','license':'MIT/Apache-2.0'}
        self.vcs={'git':{'sha1':'93f414cd572b5c2781df93dbdc068ed13443d05a'},'path_in_vcs':'svg_fmt'}
        self.checksum='0193cc4331cfd2f3d2011ef287590868599a2f33c3e69bc22c1a3d3acf9e02fb'
    def collect(self,**other):
        vals={'package':self.p,'checksum':self.checksum,'vcs':self.vcs,'packaged':{},'directory':HERE,'reference':self.ref}
        return subject.material(**{**vals,**other})
    def test_exact_upstream_mit_bytes_no_invented_apache(self):
        rows=self.collect();self.assertEqual(len(rows),1)
        rec,raw=rows[0];self.assertEqual((rec['upstream_path'],rec['revision'],rec['repository']),('LICENSE',self.vcs['git']['sha1'],self.p['repository']))
        self.assertIn(b'Permission is hereby granted',raw);self.assertEqual(hashlib.sha256(raw).hexdigest(),rec['sha256'])
        self.assertEqual(rec['url'],self.p['repository'].replace('github.com','raw.githubusercontent.com')+'/'+rec['revision']+'/LICENSE')
    def test_every_registered_with_files_and_unresolved_source(self):
        self.assertEqual(len(self.ref),9)
        self.assertEqual(sum(bool(x['sources']) for x in self.ref.values()),8)
        row=self.ref['seahash','4.1.0'];self.assertEqual(row['sources'],[])
        p={'name':'seahash','version':'4.1.0','source':REG,'license':'MIT','repository':row['repository']}
        self.assertEqual(self.collect(package=p,checksum=row['registry_sha256'],vcs={'git':{'sha1':row['archive_vcs_commit']}}),[])
        self.assertEqual(self.collect(package={**self.p,'name':'different'}),[])
    def test_changed_evidence_is_never_an_override(self):
        for kws in ({'checksum':'0'*64},{'package':{**self.p,'repository':'https://github.com/elsewhere/elsewhere'}},
                    {'package':{**self.p,'source':None}},{'package':{**self.p,'license':'Other'}},
                    {'vcs':{'git':{'sha1':'0'*40}}},{'packaged':{'LICENSE':b'new upstream scope'}}):
            with self.subTest(kws=kws),self.assertRaises(ValueError):self.collect(**kws)
        with tempfile.TemporaryDirectory() as d:
            base=Path(d);path=base/'gpui-referenced-notices';path.mkdir()
            path.joinpath(self.ref[self.key]['sources'][0]['sha256']+'.txt').write_bytes(b'changed original')
            with self.assertRaises(ValueError):self.collect(directory=base)
    def test_actual_inventory_requests_the_verified_author_files(self):
        import inventory
        from unittest.mock import patch
        with patch.object(inventory,'archive_notices',return_value=({},self.vcs)) as checked:
            files,vcs,rows=inventory.registry_author_sources(self.p,self.checksum,HERE,self.ref)
            checked.assert_called_once_with(self.p,self.checksum);self.assertEqual(rows,self.collect())
            self.assertEqual((files,vcs),({},self.vcs))
        with patch.object(inventory,'archive_notices',side_effect=ValueError('bad installed archive')):
            with self.assertRaisesRegex(ValueError,'bad installed archive'):
                inventory.registry_author_sources(self.p,self.checksum,HERE,self.ref)
