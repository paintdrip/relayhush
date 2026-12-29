"""One private source-differential experiment. Product source must remain unchanged."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch,Mock
class Differential(unittest.TestCase):
    def test_only_exact_gain_setting_differs_for_allowlisted_sender(self):
        from apm_device_experiment import transform,OLD,ANNOTATION
        src=b'#include <memory>\n'+OLD
        out=transform(src)
        self.assertIn(ANNOTATION,out);self.assertEqual(out.count(b'RH_OWNED_DEVICE_PROCESSING'),1)
        self.assertIn(b'no-agc',out);self.assertNotIn(b'no-aec',out);self.assertNotIn(b'no-ns',out);self.assertNotIn(b'all-off',out);self.assertIn(b'audio_options.echo_cancellation = true;',out);self.assertIn(b'audio_options.noise_suppression = true;',out)
        for bad in (b'',src+b'\n'+OLD,b'#include <memory>\n'+out,src.replace(b'= true;',b'= false;',1)):
            with self.assertRaises(ValueError):transform(bad)
    def test_only_b_can_vary_and_ordinary_products_or_foreign_environments_are_refused(self):
        from apm_device_experiment import selected_environment,LABEL,META
        fixture={'PULSE_SERVER':'unix:private'}
        checked=b'native voice compiled: true\n'+LABEL
        for mode in ('stock','no-agc'):
            for who in 'abc':
                got=selected_environment(fixture,who,mode,checked)
                self.assertEqual(got.get(META),mode if who=='b' and mode!='stock' else None)
                self.assertNotIn(META,fixture)
        for who,mode,env,cap in [('b','no-aec',fixture,checked),('b','no-ns',fixture,checked),('b','all-off',fixture,checked),
                                 ('a','no-agc',{META:'stock'},checked),('b','no-agc',fixture,b'ordinary product')]:
            with self.assertRaises(ValueError):selected_environment(env,who,mode,cap)
    def test_never_patches_a_checkout_or_unprovenance_source(self):
        from apm_device_experiment import stage
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/'rh-gain-gui-stage';root.mkdir()
            for item in (root,root.parent,Path(d)/'absent'):
                with self.assertRaises((ValueError,FileNotFoundError)):stage(item,Path(d),'1'*40)
