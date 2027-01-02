import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from gui_sender_stats import checked_result

class SenderSummary(unittest.TestCase):
    def row(self):
        return dict(seq=1,status='known',elapsed_ms=2010,duration_ms=2000,rms_ppm=250000,packets=100,bytes=25000)
    def test_exact_typed_summary_only(self):
        self.assertEqual(checked_result(self.row(),1)['rms_ppm'],250000)
        for key,value in [('seq',True),('status','unknown'),('rms_ppm',-1),('packets',0),('bytes','25000'),
                          ('elapsed_ms',2010.0),('duration_ms',600),('identity','must not print')]:
            row=self.row();row[key]=value
            self.assertIsNone(checked_result(row,1))
        self.assertIsNone(checked_result(self.row(),2))
        self.assertIsNone(checked_result({'seq':1,'status':'unknown'},1))

    def test_once_wrapper_refuses_success_and_duplicate_without_starting_room(self):
        wrapper=Path(__file__).with_name('run_isolated_gpui_sender_diagnostic.sh').resolve()
        with tempfile.TemporaryDirectory() as root:
            env=os.environ.copy() | {'RUNNER_TEMP':root,'RELAYHUSH_ORIGINAL_NUMERIC_OUTCOME':'success'}
            r=subprocess.run(['bash',str(wrapper)],env=env,capture_output=True,timeout=3)
            self.assertEqual(r.returncode,2)
            self.assertIn(b'REFUSED_SENDER_DIAGNOSTIC_WITHOUT_ORIGINAL_FAILURE',r.stdout)
            lock=Path(root)/'rh-private-sender-diagnostic-once'
            self.assertFalse(lock.exists())
            lock.mkdir()
            env['RELAYHUSH_ORIGINAL_NUMERIC_OUTCOME']='failure'
            r=subprocess.run(['bash',str(wrapper)],env=env,capture_output=True,timeout=3)
            self.assertEqual(r.returncode,2)
            self.assertIn(b'REFUSED_DUPLICATE_SENDER_DIAGNOSTIC',r.stdout)
