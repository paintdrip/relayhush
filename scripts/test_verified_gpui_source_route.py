import copy
from pathlib import Path
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools/native-notices'))
import gpui_candidate_sources as selected
import final_native_review_rendezvous as public
import native_package_evidence as collector
import final_native_candidate as final

class ClosedSourceRoute(unittest.TestCase):
    def test_only_the_three_exact_modified_rows_and_pinned_long_windows_features_can_be_reported(self):
        actual=selected.expected_graph()
        rep=public.package_rows(actual)
        self.assertEqual(len(rep['packages']),433);self.assertEqual(len(rep['patched_packages']),3)
        p=next(x for x in rep['patched_packages'] if x['name']=='gpui')
        self.assertEqual(p['patch_manifest_sha256'],selected.sha(selected.changes()))
        for edit in (lambda d:d['patched_packages'][0].update(name='other'),
                     lambda d:d['patched_packages'].append(copy.deepcopy(d['patched_packages'][0])),
                     lambda d:next(c for c in d['patched_packages'] if c['name']=='gpui').update(checksum='f'*64),
                     lambda d:next(c for c in d['patched_packages'] if c['name']=='gpui')['changed_files'].clear(),
                     lambda d:next(c for c in d['packages'] if c['name']=='windows' and c['version']=='0.62.2').update(features=['A'*1779])):
            payload=copy.deepcopy(actual);edit(payload)
            with self.assertRaises((ValueError,public.RendezvousError)):public.package_rows(payload)
        with self.assertRaises(public.RendezvousError):public.feature('a'*501)

    def test_final_expected_is_distinct_from_the_old_renderer_and_a_native_observation(self):
        graph=collector.expected_scope_graph(collector.FINAL_FEATURES)
        self.assertEqual(graph,selected.expected_graph())
        self.assertEqual(graph['host'],selected.model.LINUX)
        self.assertEqual(graph['blockers'],selected.model.MODEL_BLOCKERS)
        self.assertNotEqual(graph['scope'],selected.ACTUAL_SCOPE)

    def test_the_real_trace_gate_rejects_an_extra_compiled_component_or_missing_renderer(self):
        from check_gpui_member_source_route import trace_scope
        one={'name':'pkg','version':'1','features':['x']};m={'packages':[one],'workspace':[],
            'patched_packages':[{'name':'gpui','version':'0.3.0'}]}
        p={'registry_ids':['pkg@1'],'workspace_ids':['gpui@0.3.0']}
        s={'registry_ids':[],'workspace_ids':[]}
        trace_scope(m,p,s)
        for bad in ({**p,'registry_ids':['pkg@1','extra@1']},{**p,'workspace_ids':[]},
                    {**p,'registry_ids':['gpui@0.3.0','pkg@1']}):
            with self.assertRaises(ValueError):trace_scope(m,bad,s)
    def test_expected_long_windows_activations_are_not_arbitrary_general_metadata(self):
        actual=selected.expected_graph()
        for row in actual['packages']:
            for flags in row['features']:
                if len(flags)>500:
                    self.assertEqual(public.public_source_features(row,flags),flags)
                    with self.assertRaises(public.RendezvousError):public.public_source_features({'name':'other','version':row['version']},flags)
    def test_final_entry_does_not_accept_intermediate_or_a_forged_hash(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d).resolve();original=base/'canonical';outer=base/'wrapper';src=outer/'source'
            original.mkdir();src.mkdir(parents=True);doc=outer/'stage-prov.json';doc.write_text('{"schema":1}')
            with self.assertRaises((ValueError,final.FinalError)):final.verify_staged_source(original,outer,{'commit':'1'*40})
            with self.assertRaises(ValueError):selected.collector_proof(original,src,doc)
            fake=outer/selected.RECORD;fake.write_text('{"schema":2,"release_clearance":true}')
            with self.assertRaises(ValueError):selected.collector_proof(original,src,fake)

if __name__=='__main__':unittest.main()
