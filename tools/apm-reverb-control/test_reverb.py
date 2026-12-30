"""Reject unknown code/policy/missing acoustic paths in the fixed comparison."""
import importlib.util
from pathlib import Path
import tempfile
import unittest

HERE=Path(__file__).resolve().parent
def script():
    spec=importlib.util.spec_from_file_location('rv', HERE/'compare.py')
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module

class ReverbControl(unittest.TestCase):
    def test_derivation_is_anchored_and_additive(self):
        m=script()
        with self.assertRaises(ValueError): m.once('ab ab','ab','x')
        with self.assertRaises(ValueError): m.once('','ab','x')
        c,py=m.derive()
        for value in ('policy!=0&&(policy<11||policy>14)','shape>10','long_echo','k>=at-150&&k<at','use_conservative_tail_frequency_response=false','default_len=-std::abs(ec.ep_strength.default_len)'):
            self.assertIn(value,c)
        self.assertIn('if(shape==7||shape==10)',c.replace('if((shape==7||shape==10)&&','if(shape==7||shape==10)'))
        self.assertIn('ECHO = {4,7,8,9,10}',py)
        self.assertIn('(0,11,12,13,14)',py)
        self.assertIn('(1,2,3,4,7,8,9,10)',py)
        self.assertIn('echo_safe(values[2],stock[2]) and echo_safe(values[3],stock[3])',py)
        self.assertIn('ok = retained(b,a)',py)
    def test_causal_ablation_keeps_direct_echo_and_all_controls(self):
        c,py=script().derive()
        self.assertIn('if(policy==14){ec.ep_strength.default_len=0.f;ec.ep_strength.nearend_len=0.f;}',c)
        self.assertIn('(0,11,12,13,14)',py)
    def test_late_addition_is_only_one_product_of_actual_reverb_state(self):
        m=script()
        inp="tA\n      AddReverb(R2);\n      AddReverb(R2_unbounded);\nA\n        AddReverb(R2);\n        AddReverb(R2_unbounded);\nB\n"
        o=m.skip_late_addition(inp)
        self.assertNotIn('AddReverb(',o)
        self.assertEqual(o, "tA\n      /* fixed offline comparison: omit late power addition */\nA\n        /* fixed offline comparison: omit late power addition */\nB\n")
        with self.assertRaises(ValueError):m.skip_late_addition(inp+inp)
    def test_unrecognized_material_refused(self):
        m=script()
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'fake';p.write_bytes(b'wrong')
            with self.assertRaises(ValueError):m.checked(p,'0'*64)

if __name__=='__main__':unittest.main()
