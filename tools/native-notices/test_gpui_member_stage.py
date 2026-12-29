import copy
from pathlib import Path
import unittest
import tomllib

class ReviewDiagnosticStage(unittest.TestCase):
    def baseline(self):
        original={'package':[{'name':'app','version':'1','dependencies':['gpui']},{'name':'gpui','version':'0.3.0','source':'registry+https://github.com/rust-lang/crates.io-index','checksum':'92c8921628e3982138048a3f759d156040a440ca299c99977a8472e4c311035c','dependencies':['other','seahash']},{'name':'other','version':'1'},{'name':'seahash','version':'4.1.0','source':'registry+https://github.com/rust-lang/crates.io-index','checksum':'1c107b6f4780854c8b126e228ea8869f4d7b71260f962fefb57b996b8959ba6b'}]}
        member=copy.deepcopy(original);member['package'].pop();gpui=member['package'][1];del gpui['source'],gpui['checksum'];gpui['dependencies']=['other']
        return original,member
    def test_whole_graph_equivalence_except_exact_single_consumer_and_provider(self):
        from gpui_member_stage_review import compare_lock
        base,member=self.baseline();compare_lock(base,member)
        for mutate in [lambda m:m['package'][0].update(version='2'),lambda m:m['package'][1].update(dependencies=[]),lambda m:m['package'][2].update(license='MIT'),lambda m:m['package'].append(base['package'][-1])]:
            v=copy.deepcopy(member);mutate(v)
            with self.assertRaises(ValueError):compare_lock(base,v)
    def test_duplicate_provider_wrong_pin_extra_runtime_consumer_or_wrong_staged_identity_refused(self):
        from gpui_member_stage_review import compare_lock
        base,member=self.baseline()
        for mutate in [lambda m:m['package'].append(copy.deepcopy(m['package'][-1])),lambda m:m['package'][-1].update(checksum='00'*32),lambda m:m['package'][0].update(dependencies=['seahash']),lambda m:m['package'][1].update(source='other')]:
            v=copy.deepcopy(base);mutate(v)
            with self.assertRaises(ValueError):compare_lock(v,member)
    def test_never_treats_the_producer_as_an_independent_source_reviewer(self):
        src=(Path(__file__).parent/'gpui_member_stage_review.py').read_text();self.assertNotIn('import prepare_gpui',src);self.assertNotIn('from prepare_',src)
        self.assertIn('staged_bridge.verify_stage',src)
