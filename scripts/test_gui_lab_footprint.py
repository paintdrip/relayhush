import os
import unittest
from pathlib import Path
import gui_lab_footprint as f

class FootprintTests(unittest.TestCase):
    def test_cpu_uses_monotonic_deltas_and_rss_nearest_rank(self):
        times=[(0.,0,4000),(1.,25,5000),(2.,75,6000),(3.,150,7000)]
        result=f.reduce_samples(times,100)
        self.assertAlmostEqual(result['one_core_cpu_mean_percent'],50)
        self.assertEqual(result['rss_p95_mib'],round(7000/1024,2))
    @unittest.skipUnless(Path('/proc/self/smaps_rollup').is_file(), 'actual Linux procfs fixture')
    def test_owned_stable_pid_without_log_or_environment(self):
        current=f.point(os.getpid());self.assertGreater(current[2],0)
        self.assertEqual(len(current),3)
    def test_refuses_bad_duration_and_decreasing_cpu(self):
        for rows in [[(1,0,1),(1,1,1)],[(1,2,1),(2,1,1)]]:
            with self.assertRaises(ValueError):f.reduce_samples(rows,100)

    def test_single_phase_measures_only_live_owned_child(self):
        import subprocess
        import sys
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
