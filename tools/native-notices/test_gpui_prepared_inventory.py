"""Diagnostic graph comparison is not allowed to waive an unrelated package, feature or notice."""
import copy
from pathlib import Path
import tempfile
import unittest

import gpui_prepared_inventory as inv

class PreparedInventory(unittest.TestCase):
    def pair(self):
        rendered={'name':'gpui','version':'0.3.0','source':inv.REG,'checksum':inv.rev.ARCHIVE,'license':'Apache-2.0',
                  'repository':inv.REPO,'archive_notices':{'LICENSE-APACHE':inv.rev.APACHE},'features':['default,windows-manifest'],
                  'vcs':{'git':{'sha1':inv.rev.UPSTREAM},'path_in_vcs':'crates/gpui'},'embedded_notices':{},'inherited_notices':[]}
        sea={'name':'seahash','version':'4.1.0','checksum':inv.rev.SEA,'source':inv.REG}
        other={'name':'future','version':'1','features':['x'],'inherited_notices':[{'sha256':'1'*64}]}
        media=[{'name':'libwebrtc','version':'0.5.2','checksum':'a'*64},{'name':'webrtc-sys','version':'0.4.2','checksum':'b'*64}]
        baseline={'target':inv.TARGET,'feature':inv.FEATURE,'host':inv.TARGET,'rust_commit':'4'*40,'cargo_lock_sha256':'5'*64,
                  'packages':[other,rendered,sea],'workspace':[{'name':'first-party','features':['a']}],'patched_packages':media,
                  'blockers':[inv.MISSING]}
        expanded=copy.deepcopy(baseline);expanded['packages']=[copy.deepcopy(other)]
        expanded['patched_packages'].append({**rendered,'source':'diagnostic-modified-upstream','original_source':inv.REG,
                    'original_files_sha256':'6'*64,'patched_files_sha256':'7'*64,'modification_notice':'test','embedded_notices':{'embedded/original-cargo-manifest.toml':'8'*64}})
        expanded['blockers']=[];expanded['cargo_lock_sha256']='9'*64
        return baseline,expanded
    def test_equal_complete_other_packages_and_blockers_only_remove_missing_selected_source(self):
        b,m=self.pair();inv.compare(b,m)
        for edit in (lambda x:x['packages'][0].update(features=['y']),
                     lambda x:x['packages'][0]['inherited_notices'][0].update(sha256='0'*64),
                     lambda x:x['workspace'][0].update(features=[]),
                     lambda x:x['patched_packages'][0].update(checksum='f'*64),
                     lambda x:x['patched_packages'][-1].update(features=[]),
                     lambda x:x['packages'].append(copy.deepcopy(x['packages'][0])),
                     lambda x:x['blockers'].append({'reason':'unknown registry terms'})):
            altered=copy.deepcopy(m);edit(altered)
            with self.subTest(edit=edit),self.assertRaises(ValueError):inv.compare(b,altered)
        b['host']=m['host']='x86_64-unknown-linux-gnu'
        with self.assertRaises(ValueError):inv.compare(b,m)
        b['blockers'].append(inv.HOST);m['blockers'].append(inv.HOST);inv.compare(b,m)
    def test_full_work_must_be_fresh_and_outside_both_source_trees(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td).resolve();project=root/'project';stage=root/'stage';project.mkdir();stage.mkdir()
            for work in (root,project/'audit',stage/'audit',stage):
                with self.assertRaises(ValueError):inv.fresh_work(project,stage,work)
            dest=root/'audit';inv.fresh_work(project,stage,dest);self.assertTrue(dest.is_dir())
            with self.assertRaises(ValueError):inv.fresh_work(project,stage,dest)
