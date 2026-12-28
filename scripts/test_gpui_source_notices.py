"""Integrity, completeness and scope only; this deliberately cannot approve a release."""
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import tarfile
import tempfile
import tomllib
import unittest

ROOT=Path(__file__).resolve().parents[1]
DIR=ROOT / 'tools' / 'native-notices'
REF=DIR/'gpui-referenced-notices'
spec=importlib.util.spec_from_file_location('gpui_source_delta',DIR/'gpui_source_delta.py')
source=importlib.util.module_from_spec(spec); spec.loader.exec_module(source)

class GpuiNotices(unittest.TestCase):
    def test_ci_colored_tree_cannot_change_reported_license(self):
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/'tree.txt'; f.write_text('toy v1.0.0|MIT\ntoy v1.0.0|MIT (*)\n')
            self.assertEqual(source.read_tree(f),{('toy','1.0.0'):'MIT'})
            f.write_text('toy v1.0.0|MIT \x1b[33m(*)\x1b[0m\n')
            with self.assertRaisesRegex(ValueError,'color never'):source.read_tree(f)
    def test_exact_immutable_sources_and_packaged_inputs(self):
        src=json.loads((DIR/'gpui-source-delta.json').read_text())
        all_locked={(x['name'],x['version']):x for x in tomllib.loads((ROOT/'Cargo.lock').read_text())['package']}
        added=src['new_registry_sources']; keys=[(x['name'],x['version']) for x in added]
        self.assertEqual(len(keys),len(set(keys)))
        self.assertIn('not a linked-binary',src['scope'])
        self.assertEqual(len(added)-len(src['removed_by_name_version']),src['gpui_packages']-src['legacy_packages'])
        for item,key in zip(added,keys):
            locked=all_locked[key];self.assertEqual(locked['checksum'],item['registry_sha256'])
            inputs=item['packaged_notice_inputs'];self.assertEqual(len(inputs),len({i['path'] for i in inputs}))
            for i in inputs:
                self.assertRegex(i['sha256'],r'^[0-9a-f]{64}$')
                self.assertFalse(Path(i['path']).is_absolute());self.assertNotIn('..',Path(i['path']).parts)
        gap={(r['name'],r['version']) for r in added if not r['packaged_notice_inputs']}
        ref=json.loads((REF/'reference.json').read_text()); self.assertIn('not a component',ref['scope'])
        self.assertEqual({(r['crate'],r['version']) for r in ref['crates']},gap)
        claimed=set()
        for r in ref['crates']:
            sha=r['archive_vcs_commit'];self.assertRegex(sha,r'^[0-9a-f]{40}$')
            for n in r['sources']:
                self.assertIn('/'+sha+'/',n['url'])
                self.assertTrue(n['url'].startswith('https://raw.githubusercontent.com/'))
                self.assertEqual(n['url'],r['repository'].replace('https://github.com/','https://raw.githubusercontent.com/')+'/'+sha+'/'+n['path'])
                h=n['sha256'];f=REF/(h+'.txt');self.assertFalse(f.is_symlink())
                self.assertEqual(h,hashlib.sha256(f.read_bytes()).hexdigest());claimed.add(f.name)
        self.assertEqual(claimed,{p.name for p in REF.glob('*.txt')})
    def test_archive_rejects_modified_and_unexpected_member(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'toy-1.0.0.crate'
            def pack(name):
                with tarfile.open(p,'w:gz') as f:
                    data=b'fixture notice';i=tarfile.TarInfo(name);i.size=len(data);f.addfile(i,io.BytesIO(data))
                return hashlib.sha256(p.read_bytes()).hexdigest()
            digest=pack('toy-1.0.0/LICENSE')
            self.assertEqual(source.archive_inventory(p.parent,'toy','1.0.0',digest)[0]['sha256'],hashlib.sha256(b'fixture notice').hexdigest())
            with self.assertRaisesRegex(ValueError,'hash mismatch'):source.archive_inventory(p.parent,'toy','1.0.0','0'*64)
            for name in ['toy-1.0.0/../LICENSE','not-this-crate/LICENSE','toy-1.0.0//LICENSE','toy-1.0.0/src//LICENSE','toy-1.0.0/src/./LICENSE','toy-1.0.0/C:/LICENSE',r'toy-1.0.0/src\LICENSE']:
                digest=pack(name)
                with self.assertRaisesRegex(ValueError,'member path'):source.archive_inventory(p.parent,'toy','1.0.0',digest)
