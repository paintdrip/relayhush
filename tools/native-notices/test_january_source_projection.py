"""Source comparison only. No compiler output or release authorization."""
import copy
from pathlib import Path
import re
import tempfile
import unittest

import gpui_candidate_sources as selected


class JanuarySourceTest(unittest.TestCase):
    def test_exact_lock_pair_and_independent_version_witness(self):
        root=Path(__file__).resolve().parents[2]
        data=(root/'Cargo.lock').read_bytes()
        if selected.sha(data)!=selected.JAN_LOCK:
            self.skipTest('January 0.2.0 checkout only')
        # Independently remove the three path-source origins and seahash.
        for name in (b'libwebrtc',b'webrtc-sys',b'gpui'):
            pattern=rb'(name = "'+name+rb'"\nversion = "[^"]+"\n)source = "[^"]+"\nchecksum = "[^"]+"\n'
            data,n=re.subn(pattern,rb'\1',data)
            self.assertEqual(n,1)
        data=data.replace(b' "seahash",\n',b'')
        data=re.sub(rb'\[\[package\]\]\nname = "seahash"\n[^\[]+',b'',data)
        with tempfile.TemporaryDirectory() as tmp:
            stage=Path(tmp).resolve()
            lock=stage/'Cargo.lock'
            lock.write_bytes(data)
            expected=selected.source_expectation(root,stage)
            self.assertEqual(selected.canonical(expected),selected.JAN_MODEL)
            self.assertNotEqual(selected.JAN_MODEL,selected.EXPECTED)
            with self.assertRaises(ValueError):
                selected.bind_graph({},expected)
            changed=copy.deepcopy(expected)
            changed.update(host=selected.model.TARGET,scope=selected.model.RAW_SCOPE,blockers=[])
            selected.bind_graph(changed,expected,ordinary=True)
            with self.assertRaises(ValueError):
                selected.bind_graph(changed,expected)
            changed['packages'][0]['features']=['unexpected']
            with self.assertRaises(ValueError):
                selected.bind_graph(changed,expected,ordinary=True)
            with self.assertRaises(ValueError):
                selected.model.compare_observed(changed,expected)
            lock.write_bytes(data+b' ')
            with self.assertRaises(ValueError):
                selected.source_expectation(root,stage)
