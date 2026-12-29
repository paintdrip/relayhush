import unittest
from copy import deepcopy
from compare_windows_footprints import compare, validate

def fixture(app):
    return {'schema':1,'app':app,'scenario':'Duplex','os_build':26100,'logical_processors':16,
            'window_seconds':60.1,'nominal_seconds':60,'sample_count':61,'members':1 if app=='Relayhush' else 6,
            'cpu_one_core_mean_pct':8.0,'cpu_machine_mean_pct':.5,
            'private_resident_p95_bytes':90*1048576,'summed_working_set_p95_bytes':130*1048576,
            'private_committed_p95_bytes':210*1048576}

class PairedFootprint(unittest.TestCase):
    def test_discovery_avoids_cpu_on_unproven_children_and_refuses_reused_parent_pid(self):
        from pathlib import Path
        script=Path(__file__).with_name('measure_windows_member.ps1').read_text(encoding='utf-8')
        discovery,verified=script.split('    # Only basic identity was requested',1)
        self.assertNotIn("'KernelModeTime'",discovery)
        self.assertIn('[datetime]$child.CreationDate -lt [datetime]$seen[$parentKey].CreationDate',discovery)
        self.assertIn('$p.CreationDate -ne $seen[$key].CreationDate',verified)
    def test_requires_human_match_not_inferred_from_machine_shape(self):
        a,b=fixture('Relayhush'),fixture('Discord')
        with self.assertRaises(ValueError):compare(a,b,matched=False)
        out=compare(b,a,matched=True)
        self.assertIn('90.00',out);self.assertIn('210.00',out)
        self.assertLess(out.index('Relayhush'),out.index('Discord'))
    def test_duplicate_mismatched_and_low_quality_are_rejected(self):
        a,b=fixture('Relayhush'),fixture('Discord')
        for change in ({'scenario':'Idle'},{'os_build':20348},{'logical_processors':8},
                       {'app':'Relayhush'},{'sample_count':7},{'window_seconds':99},
                       {'private_resident_p95_bytes':222*1048576},
                       {'cpu_machine_mean_pct':8.0},{'cpu_one_core_mean_pct':float('nan')},
                       {'members':True},{'user_directory':'do not accept other metadata'}):
            other=deepcopy(b);other.update(change)
            with self.assertRaises(ValueError):compare(a,other,matched=True)
        smoke=dict(a,nominal_seconds=4,window_seconds=4.1,sample_count=5)
        validate(smoke)
        with self.assertRaises(ValueError):compare(a,smoke,matched=True)
