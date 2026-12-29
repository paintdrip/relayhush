import os,struct,tempfile,unittest
from pathlib import Path
from route_stats import reduce_events
R=struct.Struct('<BBHI')
class Route(unittest.TestCase):
    def pack(self,rows):return b''.join(R.pack(k,f,n,i+1) for i,(k,f,n) in enumerate(rows))
    def test_only_a_proven_lower_stop_and_reopen_can_report_actually_closed_callbacks(self):
        # 1=factory, 2=processor, 3/4=explicit API requests; 5/6=common native start/stop.
        # Platform present + call successful + before/after device facts; bit 16=paired.
        data=self.pack([(1,0,0),(2,0,0),(3,0,0),(5,11,0),(6,7,0),(3,0,0),(5,27,23),
                       (4,0,0),(6,7,0),(3,0,0),(5,27,0)])
        r=reduce_events(data)
        self.assertEqual((r['api_start'],r['api_stop'],r['native_closed'],r['reopened'],r['eligible'],r['max_closed']),(3,1,2,2,1,23))
        for bad in (b'',data[:-1],self.pack([(1,0,0),(5,27,0)]),self.pack([(1,0,0),(5,9,16)]),self.pack([(1,0,0),(5,30,9)]),self.pack([(1,0,0),(7,11,0),(8,7,0),(5,27,0),(5,27,0)])):
            with self.assertRaises(ValueError):reduce_events(bad)
    def test_missing_platform_noop_does_not_count_as_a_real_closed_interval(self):
        r=reduce_events(self.pack([(1,0,0),(3,0,0),(5,2,0),(4,0,0),(6,2,0)]))
        self.assertEqual((r['api_start'],r['api_stop'],r['native_closed'],r['reopened']),(1,1,0,0))
    def test_numeric_leaf_rejects_symlink_hardlink_wrong_mode_and_outside_name(self):
        from route_stats import read_leaf
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d);p=folder/'device-route-0.bin';p.write_bytes(self.pack([(1,0,0)]));p.chmod(0o600)
            fd=os.open(folder,os.O_DIRECTORY|os.O_RDONLY)
            try:
                self.assertEqual(read_leaf(fd,p.name)['factories'],1)
                with self.assertRaises(ValueError):read_leaf(fd,'../outside')
                (folder/'device-route-1.bin').symlink_to(p)
                with self.assertRaises(OSError):read_leaf(fd,'device-route-1.bin')
                p.chmod(0o644)
                with self.assertRaises(ValueError):read_leaf(fd,p.name)
                p.chmod(0o600);os.link(p,folder/'alias')
                with self.assertRaises(ValueError):read_leaf(fd,p.name)
            finally:os.close(fd)
    def test_impossible_sequence_and_overflow_have_no_receipt(self):
        for bad in (R.pack(1,0,0,0),self.pack([(1,0,0),(2,0,0),(2,0,0)]),self.pack([(1,0,0)]*2),self.pack([(2,0,0)]),self.pack([(1,0,0)]+[(3,0,0)]*191)):
            with self.assertRaises(ValueError):reduce_events(bad)
    def test_native_counter_uses_private_file_and_preopen_snapshot_not_fresh_callbacks(self):
        import socket,subprocess
        from route_stats import enable,summarize
        binary=os.environ.get('RH_ROUTE_SMOKE')
        if not binary:self.skipTest('compile the bounded native counter first')
        with tempfile.TemporaryDirectory(prefix='rhgui-',dir='/tmp') as td:
            root=Path(td);a=root/'a';a.mkdir(mode=0o700)
            with socket.socket(socket.AF_UNIX) as sock:
                sock.bind(str(a/'pulse.sock'));env={'XDG_RUNTIME_DIR':str(a),'PULSE_SERVER':'unix:'+str(a/'pulse.sock')}
                subprocess.run([binary],env=env,check=True)
                self.assertFalse(any(a.glob('device-route*')))
                enable(root,'a',env)
                subprocess.run([binary],env=env,check=True)
                r=reduce_events((a/'device-route-0.bin').read_bytes())
                self.assertEqual((r['processors'],r['reopened'],r['eligible'],r['max_closed']),(1,2,1,23))
                self.assertTrue(summarize(root,'a',lambda *args,**kw:None))
                for _ in range(4):subprocess.run([binary],env=env,check=True)
                self.assertFalse(summarize(root,'a',lambda *args,**kw:None))
    def test_exact_pinned_four_file_build_preserves_audio_and_all_original_operations(self):
        import prepare_route as p
        d=os.environ.get('RH_ROUTE_ORIGINAL')
        if not d:self.skipTest('exact staged native bridge needed')
        root=Path(d);raw={k:(root/k).read_bytes() for k in p.ORIG}
        raw[p.FACTORY]=p.before.apply_cpp(raw[p.FACTORY],'candidate')
        out=p.compose(raw)
        self.assertEqual({k:p.digest(v) for k,v in out.items()},p.EXPECTED)
        self.assertIn(b'audio_options.echo_cancellation = true;',out[p.FACTORY])
        self.assertIn(b'audio_options.noise_suppression = true;',out[p.FACTORY])
        self.assertIn(b'audio_options.auto_gain_control = false;',out[p.FACTORY])
        self.assertNotIn(b'Initialize()==0',out[p.FACTORY])
        self.assertIn(b'auto before=rh_count_();',out[p.PROXY])
        self.assertNotIn(b'->InitRecording();\n    adm->InitRecording()',out[p.PROXY])
        self.assertEqual(out[p.FACTORY].count(b'rule.callback();return inner_->ProcessStream'),2)
        for frag in (b'src[',b'dst[',b'ProcessReverseStream(src,i,o,dst);state_'):self.assertNotIn(frag,out[p.FACTORY])
        raw[p.PROXY]+=b'\n'
        with self.assertRaises(ValueError):p.compose(raw)
