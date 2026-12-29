"""One private source-differential experiment. Product source must remain unchanged."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch,Mock
class Differential(unittest.TestCase):
    def test_only_exact_three_settings_differ_for_allowlisted_sender(self):
        from apm_device_experiment import transform,OLD,ANNOTATION
        src=b'#include <memory>\n'+OLD
        out=transform(src)
        self.assertIn(ANNOTATION,out);self.assertEqual(out.count(b'RH_OWNED_DEVICE_PROCESSING'),1)
        self.assertIn(b'no-aec',out);self.assertIn(b'no-ns',out);self.assertIn(b'no-agc',out)
        for bad in (b'',src+b'\n'+OLD,b'#include <memory>\n'+out,src.replace(b'= true;',b'= false;',1)):
            with self.assertRaises(ValueError):transform(bad)
    def test_external_environment_cannot_enable_mode_or_change_another_role(self):
        from apm_device_experiment import selected_environment,LABEL
        valid=b'native voice compiled: true\n'+LABEL
        a={'PULSE_SERVER':'unix:private'}; b=dict(a)
        with patch.dict('os.environ',{'RH_OWNED_DEVICE_PROCESSING':'no-aec'}):
            self.assertEqual(selected_environment(a,'b','no-aec',valid),a)
            self.assertEqual(selected_environment(a,'c','no-aec',valid),a)
            self.assertEqual(selected_environment(a,'a','stock',valid),a)
            self.assertEqual(selected_environment(a,'a','no-ns',valid)['RH_OWNED_DEVICE_PROCESSING'],'no-ns')
            self.assertEqual(b,a)
        for who,mode,capability in [('a','whatever',valid),('a','no-aec',b'ordinary product')]:
            with self.assertRaises(ValueError):selected_environment(a,who,mode,capability)
    def test_never_patches_a_checkout_or_unprovenance_source(self):
        from apm_device_experiment import stage
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/'rh-gain-gui-stage';root.mkdir()
            for item in (root,root.parent,Path(d)/'absent'):
                with self.assertRaises((ValueError,FileNotFoundError)):stage(item,Path(d),'1'*40)
