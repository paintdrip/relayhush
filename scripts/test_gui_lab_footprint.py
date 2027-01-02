import os
import sys
import unittest
from unittest import mock
from pathlib import Path
import gui_lab_footprint as f

class FootprintTests(unittest.TestCase):
    def test_cpu_uses_monotonic_deltas_and_rss_nearest_rank(self):
        times=[(0.,0,4000),(1.,25,5000),(2.,75,6000),(3.,150,7000)]
        result=f.reduce_samples(times,100)
        self.assertAlmostEqual(result['one_core_cpu_mean_percent'],50)
        self.assertEqual(result['rss_p95_mib'],round(7000/1024,2))
    def test_proc_parser_counts_only_own_ticks_and_rss_on_all_hosts(self):
        stat='42 (fixture with ) parentheses) S ' + ' '.join(['0']*10+['75','25','999','999'])
        smaps='Rss: 4096 kB\nPss: 512 kB\n'
        self.assertEqual(f.parse_proc_sample(stat,smaps),(100,4096))
        for bad in ['Rss: 0 kB','Rss: 4096 MB','Rss: 4096 kB\nRss: 1 kB']:
            with self.assertRaises(ValueError):f.parse_proc_sample(stat,bad)
    def test_owned_stable_pid_without_log_or_environment(self):
        if sys.platform != 'linux':
            with self.assertRaises(f.UnsupportedPlatform): f.point(os.getpid())
            return
        current=f.point(os.getpid());self.assertGreater(current[2],0)
        self.assertEqual(len(current),3)
    def test_refuses_bad_duration_and_decreasing_cpu(self):
        for rows in [[(1,0,1),(1,1,1)],[(1,2,1),(2,1,1)]]:
            with self.assertRaises(ValueError):f.reduce_samples(rows,100)

    def test_unsupported_platform_refuses_before_owned_process_sampling(self):
        child=mock.Mock()
        with mock.patch.object(f.sys,'platform','win32'), mock.patch.object(f,'point') as point, mock.patch.object(f.time,'sleep') as sleep:
            with self.assertRaises(f.UnsupportedPlatform):f.single_phase(child,seconds=1)
            with self.assertRaises(f.UnsupportedPlatform):f.phase({'a':child,'b':child},seconds=1)
            child.poll.assert_not_called();point.assert_not_called();sleep.assert_not_called()
    def test_single_phase_measures_only_live_owned_child(self):
        import subprocess
        if sys.platform != 'linux':
            child=mock.Mock()
            with self.assertRaises(f.UnsupportedPlatform):f.single_phase(child,seconds=1)
            child.poll.assert_not_called()
            return
        with subprocess.Popen([sys.executable,'-c','import time; time.sleep(10)']) as child:
            try:
                sample=f.single_phase(child,seconds=1)
                self.assertEqual(sample['samples'],2)
                self.assertGreater(sample['rss_p95_mib'],0)
                self.assertGreaterEqual(sample['one_core_cpu_mean_percent'],0)
                with self.assertRaises(ValueError): f.single_phase(child,seconds=0)
            finally:
                child.terminate(); child.wait()
        with self.assertRaises(RuntimeError): f.single_phase(child,seconds=1)

    @unittest.skipUnless(os.name=='posix' and Path('/proc').is_dir(), 'hosted Linux loopback semantics')
    def test_paired_port_refuses_active_listener_but_accepts_its_time_wait(self):
        import socket
        import threading
        # A fresh ephemeral loopback socket owns the only fixture port. Both real
        # test connections are ours and transfer only an inert sentinel byte.
        try:
            server=socket.socket(socket.AF_INET,socket.SOCK_STREAM)
            server.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
            server.bind(('127.0.0.1',0));server.listen(1)
        except OSError as exc:
            self.skipTest(f'owned loopback unavailable: errno {exc.errno}')
        with server:
            port=server.getsockname()[1]
            with self.assertRaises(OSError):f.require_free_fixture_port(port)
            def serve():
                peer,_=server.accept()
                with peer:
                    peer.settimeout(3);peer.sendall(b'x');peer.shutdown(socket.SHUT_WR)
                    while peer.recv(1):pass
            thread=threading.Thread(target=serve,daemon=True);thread.start()
            with socket.create_connection(('127.0.0.1',port),timeout=3) as client:
                self.assertEqual(client.recv(1),b'x')
                self.assertEqual(client.recv(1),b'')
                client.shutdown(socket.SHUT_WR)
            thread.join(3);self.assertFalse(thread.is_alive())
        # Server sends FIN first, owning TIME_WAIT. An ordinary bind would fail.
        with socket.socket() as probe:
            with self.assertRaises(OSError):probe.bind(('127.0.0.1',port))
        f.require_free_fixture_port(port)
        with socket.socket() as successor:
            successor.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
            successor.bind(('127.0.0.1',port));successor.listen(1)
            with self.assertRaises(OSError):f.require_free_fixture_port(port)
