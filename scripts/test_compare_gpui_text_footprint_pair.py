"""Synthetic parser fixtures only; these numbers are NOT performance evidence."""
import unittest
import compare_gpui_text_footprint_pair as f

class PairReportTests(unittest.TestCase):
    def fixture(self):
        def record(key,rss,cpu):
            return {'schema':1,'desktop_sha256':key*64,'server_sha256':'f'*64,'desktop_bytes':1000,
                    'viewport':[1100,730],'warmup_seconds':10,'language':'ru','native_voice':False,
                    'software_graphics':True,'clean_close':True,'phases':{
                    phase:{'samples':21,'window_seconds':20.0,'rss_p95_mib':rss,'one_core_cpu_mean_percent':cpu}
                    for phase in f.PHASES}}
        return dict(zip(f.TRIALS,[record('a',100,1),record('b',102,2),record('b',104,2),record('a',101,3)]))
    def test_pair_order_and_absolute_delta_not_cpu_ratio(self):
        report=f.compare(self.fixture(),f.BASE_SHA,'1'*40,'c'*64,'d'*64)
        rss=report['summary']['signed_in_text_idle']['rss_p95_mib']
        self.assertEqual(rss['paired_delta_candidate_minus_baseline'],[2,3])
        self.assertEqual(rss['median_delta_candidate_minus_baseline'],2.5)
    def test_rejects_missing_trial_or_partial_measurement(self):
        trials=self.fixture(); trials.pop(f.TRIALS[3]);
        with self.assertRaises(ValueError):f.compare(trials,f.BASE_SHA,'1'*40,'c'*64,'d'*64)
        trials=self.fixture();trials[f.TRIALS[1]]['phases'][f.PHASES[0]]['samples']=20
        with self.assertRaises(ValueError):f.compare(trials,f.BASE_SHA,'1'*40,'c'*64,'d'*64)
    def test_rejects_changed_binary_or_voice_claim(self):
        trials=self.fixture();trials[f.TRIALS[2]]['desktop_sha256']='a'*64
        with self.assertRaises(ValueError):f.compare(trials,f.BASE_SHA,'1'*40,'c'*64,'d'*64)
        trials=self.fixture();trials[f.TRIALS[0]]['native_voice']=True
        with self.assertRaises(ValueError):f.compare(trials,f.BASE_SHA,'1'*40,'c'*64,'d'*64)
