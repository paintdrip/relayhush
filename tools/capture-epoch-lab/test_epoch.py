from pathlib import Path
import os,shutil,tempfile,unittest
import prepare_epoch as p
from numbered import Numeric
class Epoch(unittest.TestCase):
    def test_numeric_only_even_when_private_lines_are_split(self):
        got=[]
        reader=Numeric('a',lambda x,**kw:got.append(x))
        for part in (b'private text RH_MIC_EPOCH 0050 1 1\nRH_',b'MIC_EPOCH 0000 0 1\nRH_MIC_EPOCH 0019 1 1\n',
                     b'RH_MIC_EPOCH 9385 1 ',b'1\nRH_MIC_EPOCH private\nRH_MIC_EPOCH 0100 1 1 raw\n'):reader.feed(part)
        self.assertEqual(got,['GPUI_EPOCH_COUNT role=a closed_callbacks=0 attempted=0 ok=1','GPUI_EPOCH_COUNT role=a closed_callbacks=9385 attempted=1 ok=1'])
        self.assertLessEqual(len(reader.fields),8)
        with self.assertRaises(ValueError):Numeric('host')
    def test_drain_keeps_old_verdict_and_records_no_private_fields(self):
        with tempfile.TemporaryDirectory() as work:
            root=Path(work);d=root/'scripts';d.mkdir()
            source=Path('scripts/run_native_gui_voice_lab.py')
            shutil.copyfile(source,d/source.name);p.add_count_only_parser(root)
            a=(d/source.name).read_text().replace('        from rh_owned_counts import Numeric\n        public_counts=Numeric(self.role)\n','').replace('                    public_counts.feed(data)\n','')
            self.assertEqual(a,source.read_text())
            with self.assertRaises(ValueError):p.add_count_only_parser(root)
    def test_two_exact_sources_differ_only_in_enabling_conditional_refresh(self):
        root=Path(os.environ['RH_PREFLIGHT_TEST_FACTORY']).parents[1]
        data={n:(root/n).read_bytes() for n in p.ORIG}
        data[p.FACTORY]=p.before.apply_cpp(data[p.FACTORY],'candidate')
        a=p.compose(data,'count-only');b=p.compose(data,'conditional')
        for mode,raw in [('count-only',a),('conditional',b)]:self.assertEqual({k:p.digest(v) for k,v in raw.items()},p.EXPECTED[mode])
        self.assertEqual(a[p.CTRL],b[p.CTRL]);self.assertEqual(a[p.H],b[p.H])
        self.assertEqual(b[p.FACTORY].replace(b'make_shared<rh_epoch::State>(true)',b'make_shared<rh_epoch::State>(false)'),a[p.FACTORY])
        for option in (b'audio_options.echo_cancellation = true;',b'audio_options.noise_suppression = true;',b'audio_options.auto_gain_control = false;'):
            self.assertIn(option,a[p.FACTORY])
        hdr=(p.HERE/'capture_epoch.h').read_bytes()
        for forbidden in (b'src[',b'dst[',b'getenv(',b'fopen(',b'ofstream',b'new std::thread'):self.assertNotIn(forbidden,hdr)
        self.assertEqual(hdr.count(b'rule.callback();return inner_->ProcessStream'),2)
        self.assertNotIn(b'rule.callback();return inner_->ProcessReverseStream',hdr)
        data[p.CTRL]+=b'\n'
        with self.assertRaises(ValueError):p.compose(data,'conditional')
