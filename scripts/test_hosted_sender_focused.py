import copy
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from hosted_sender_focused import (REPO,REPO_ID,PREVIOUS_SHA,PREVIOUS_WORKFLOW,PREVIOUS_WORKFLOW_ID,PREVIOUS_BRANCH,RUN,JOB,STEP,BRANCH,WORKFLOW,prior_failed,first_created,allowed)
class FocusedGate(unittest.TestCase):
    def test_exact_prior_failure_first_attempt(self):
        run=dict(id=RUN,head_sha=PREVIOUS_SHA,path=PREVIOUS_WORKFLOW,workflow_id=PREVIOUS_WORKFLOW_ID,event='push',head_branch=PREVIOUS_BRANCH,run_attempt=1,status='completed',conclusion='failure',repository={'full_name':REPO,'id':REPO_ID})
        job=dict(id=JOB,run_id=RUN,head_sha=PREVIOUS_SHA,run_attempt=1,name='sender-source-diagnostic-only',status='completed',conclusion='failure',steps=[dict(number=i,name=f'step{i}',status='completed',conclusion='success') for i in range(1,16)]+[dict(number=16,name=STEP,status='completed',conclusion='failure')])
        self.assertTrue(prior_failed(run,job))
        for key,value in [('id',0),('head_sha','other'),('run_attempt',2),('conclusion','success'),('status','in_progress'),('path','other'),('workflow_id',0)]:
            self.assertFalse(prior_failed(run|{key:value},job))
        for key,value in [('id',0),('run_id',0),('head_sha','other'),('run_attempt',2),('conclusion','success')]:
            self.assertFalse(prior_failed(run,job|{key:value}))
        for index,key,value in [(15,'name','other'),(15,'conclusion','success'),(14,'conclusion','failure')]:
            edited=copy.deepcopy(job);edited['steps'][index][key]=value
            self.assertFalse(prior_failed(run,edited))
        row=dict(id=42,head_branch=BRANCH,path=WORKFLOW,event='push',run_attempt=1)
        self.assertTrue(first_created({'total_count':1,'workflow_runs':[row]},42))
        for rows in ([],[row,row],[row|{'run_attempt':2}],[row|{'id':41}]):
            self.assertFalse(first_created({'total_count':len(rows),'workflow_runs':rows},42))
    def test_typed_only_and_once_wrapper(self):
        good='FOCUSED_WINDOW AFTER_B_DEAFEN KNOWN capture_ms=2010 sender_ack_ms=30 sender_tail_ms=40 receiver_ack_ms=25 receiver_tail_ms=35 sender_ms=2000 receiver_ms=2020 sender_rms_ppm=38298 receiver_rms_ppm=37997 concealed=0 inserted=0 removed=0'
        self.assertTrue(allowed(good))
        self.assertTrue(allowed('FOCUSED_PCM AFTER_A_REPUBLISH A_REMAP rms_ppm=130000 hz400_min=5000 hz400_med=6000 hz400_max=7000'))
        self.assertFalse(allowed(good+' identity=user-42'))
        self.assertFalse(allowed(good.replace('2010','3399')))
        self.assertFalse(allowed('FOCUSED_PCM PRIVATE_NAME A_REMAP rms_ppm=1 hz400_min=2 hz400_med=3 hz400_max=4'))
        wrapper=Path(__file__).with_name('run_isolated_gpui_sender_focused.sh')
        with tempfile.TemporaryDirectory() as temp:
            env=os.environ.copy()|{'RUNNER_TEMP':temp,'RELAYHUSH_PRIOR_SENDER_DIAGNOSTIC_OUTCOME':'success'}
            self.assertEqual(subprocess.run(['bash',str(wrapper)],env=env,capture_output=True,timeout=3).returncode,2)
            Path(temp,'rh-private-sender-focused-once').mkdir()
            env['RELAYHUSH_PRIOR_SENDER_DIAGNOSTIC_OUTCOME']='failure'
            self.assertEqual(subprocess.run(['bash',str(wrapper)],env=env,capture_output=True,timeout=3).returncode,2)
