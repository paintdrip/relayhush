"""A separate model can constrain real Windows source evidence, never turn itself into that evidence."""
import copy
import unittest
from pathlib import Path
import gpui_expected_inventory as model

class WindowsExpectation(unittest.TestCase):
    def actual(self):
        return {'host':model.TARGET,'scope':'prepared GPUI source comparison only; not a final model, PE or release clearance','blockers':[],
                'target':model.TARGET,'feature':'stable-client,voice-vp8-only','rust_commit':'b'*40,'cargo_lock_sha256':'c'*64,
                'packages':[{'name':'one','version':'1','features':['x'],'inherited_notices':[{'sha256':'d'*64}]}],
                'patched_packages':[{'name':'gpui','version':'0.3.0','changed_files':['src/platform.rs']}],
                'workspace':[{'name':'relayhush-desktop','version':'0.2.0','features':['gpui-shell']}]}
    def test_comparison_requires_real_host_clean_original_notices_and_every_feature_row(self):
        actual=self.actual();expected={**copy.deepcopy(actual),'host':model.LINUX,'blockers':model.MODEL_BLOCKERS,'scope':model.SCOPE}
        model.compare_observed(actual,expected)
        for edit in (lambda d:d.update(host=model.LINUX),lambda d:d.update(blockers=model.MODEL_BLOCKERS),lambda d:d.update(scope=model.SCOPE),
                     lambda d:d['packages'][0]['inherited_notices'][0].update(sha256='0'*64),
                     lambda d:d['packages'][0].update(features=['y']),lambda d:d['workspace'][0].update(features=[]),
                     lambda d:d['patched_packages'][0].update(changed_files=[])):
            other=copy.deepcopy(actual);edit(other)
            with self.assertRaises(ValueError):model.compare_observed(other,expected)
        with self.assertRaises(ValueError):model.compare_observed(actual,actual)
    def test_disagreement_is_localized_without_printing_unknown_identifiers_paths_or_values(self):
        from gpui_expected_inventory import difference_rows
        actual=self.actual();expected=copy.deepcopy(actual)
        actual['workspace'][0]['features']=['secret path and private token']
        actual['packages'][0]['inherited_notices'][0]['sha256']='0'*64
        actual['packages'].append({'name':'UNTRUSTED_OUTPUT','version':'STOLEN'})
        rows=difference_rows(actual,expected)
        self.assertIn('section=workspace crate=relayhush-desktop field=features',rows)
        self.assertIn('section=packages crate=one field=inherited_notices',rows)
        self.assertIn('section=packages unrecognized_rows=1',rows)
        self.assertNotIn('UNTRUSTED_OUTPUT',' '.join(rows));self.assertNotIn('secret',' '.join(rows))
        changed=copy.deepcopy(expected);changed['workspace'][0]['first_party_source']={'manifest_path':'unknown'}
        self.assertIn('section=workspace crate=relayhush-desktop field=first_party_source',difference_rows(changed,expected))

    def test_checked_reference_is_not_a_final_candidate_or_platform_independent_permission(self):
        from derive_renderer_model import derive
        ref=Path(__file__).with_name('gpui-prepared-source-model.json')
        observed=derive(ref)
        self.assertEqual(observed['scope'],model.SCOPE);self.assertEqual(observed['host'],model.LINUX)
        self.assertEqual(observed['blockers'],model.MODEL_BLOCKERS)
        self.assertIn('gpui',{p['name'] for p in observed['patched_packages']})
        self.assertNotIn('seahash',{p['name'] for p in observed['packages']})
        with self.assertRaisesRegex(ValueError,'no independently calculated final'):derive(ref,require_final=True)
