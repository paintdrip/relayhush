"""The new source-selection contract does not confer binary or legal permission."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
import gpui_candidate_sources as selected
import gpui_expected_inventory as model

class SelectedSources(unittest.TestCase):
    def setUp(self):
        self.raw=selected.raw_expected()
        self.windows={**copy.deepcopy(self.raw),'scope':model.RAW_SCOPE,'host':model.TARGET,'blockers':[]}

    def test_only_exact_observed_native_graph_can_select_modified_renderer(self):
        wanted=selected.expected_graph()
        with tempfile.TemporaryDirectory() as d:
            # Windows runner TEMP can use an 8.3 alias; production requires canonical roots.
            root=Path(d).resolve()/'notices';dest=root/'rust/gpui-0.3.0/embedded';dest.mkdir(parents=True)
            actual=selected.bind_graph(self.windows,self.raw,root)
            self.assertEqual(actual['host'],model.TARGET);self.assertEqual(actual['blockers'],[])
            self.assertEqual(wanted['host'],model.LINUX);self.assertEqual(wanted['blockers'],model.MODEL_BLOCKERS)
            for k in model.FIELDS:self.assertEqual(wanted[k],actual[k])
            gpui=next(p for p in actual['patched_packages'] if p['name']=='gpui')
            self.assertEqual(gpui['source'],'patched-registry-source')
            self.assertEqual(gpui['patch_manifest_sha256'],gpui['embedded_notices']['embedded/verified-renderer-source-changes.json'])
            self.assertEqual(selected.sha((dest/'verified-renderer-source-changes.json').read_bytes()),gpui['patch_manifest_sha256'])
            self.assertEqual({f['path'] for f in gpui['changed_files']},set(selected.rev.FILES))
            self.assertNotIn('patch_manifest_sha256',next(p for p in self.windows['patched_packages'] if p['name']=='gpui'))
            with self.assertRaises((ValueError,FileExistsError)):selected.bind_graph(self.windows,self.raw,root)

    def test_projection_or_stale_real_notice_must_fail_before_writing(self):
        for edit in (lambda v:v.update(host=model.LINUX),lambda v:v.update(scope=model.SCOPE),
                     lambda v:v.update(blockers=model.MODEL_BLOCKERS),lambda v:v['packages'].pop(),
                     lambda v:next(p for p in v['patched_packages'] if p['name']=='gpui')['archive_notices'].clear(),
                     lambda v:v['workspace'][0].update(features=['unrelated'])):
            other=copy.deepcopy(self.windows);edit(other)
            with tempfile.TemporaryDirectory() as d,self.assertRaises(ValueError):
                selected.bind_graph(other,self.raw,Path(d).resolve())
        with self.assertRaises(ValueError):selected.bind_graph(self.raw,self.raw,None)
        stale=copy.deepcopy(self.raw);stale['packages'][0]['license']='wish'
        with self.assertRaises(ValueError):selected.bind_graph(self.windows,stale,None)

    def test_source_only_record_rejects_legacy_stage_or_self_report_without_sources(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d).resolve();source=base/'canonical';outer=base/'wrapper';source.mkdir();outer.mkdir()
            (outer/'candidate-source.json').write_text('{"schema":2,"release_clearance":true}')
            with self.assertRaises(ValueError):selected.open_selection(source,outer,'1'*40)
            (outer/'stage-prov.json').write_text('{"schema":1}')
            with self.assertRaises(ValueError):selected.open_selection(source,outer,'1'*40)

if __name__=='__main__':unittest.main()
