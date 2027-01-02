import copy
import unittest
from hosted_sender_diagnostic import (REPO,REPO_ID,WORKFLOW_ID,SHA,RUN,JOB,WORKFLOW,STEP,BRANCH,SIDE_WORKFLOW,first_created_run,original_failed,allowed)

class HistoricalFailure(unittest.TestCase):
    def setUp(self):
        self.run=dict(id=RUN,head_sha=SHA,path=WORKFLOW,run_attempt=1,status='completed',conclusion='failure',repository={'full_name':REPO,'id':REPO_ID},workflow_id=WORKFLOW_ID,event='pull_request',head_branch='feature/ux-2027-01-02')
        self.job=dict(id=JOB,run_id=RUN,head_sha=SHA,run_attempt=1,name='isolated-native-participant-mix',status='completed',conclusion='failure',
            steps=[dict(number=i,name='step-'+str(i),status='completed',conclusion='success') for i in range(1,13)]+[dict(number=13,name=STEP,status='completed',conclusion='failure')])
    def test_exact_completed_failure_only(self):
        self.assertTrue(original_failed(self.run,self.job))
        for field,value in [('id',0),('head_sha','other'),('path','other'),('run_attempt',2),('status','in_progress'),('conclusion','success'),('repository',{'full_name':'other'})]:
            with self.subTest(field=field):
                self.assertFalse(original_failed(self.run|{field:value},self.job))
        for field,value in [('id',0),('run_id',0),('head_sha','other'),('run_attempt',2),('name','other'),('status','in_progress'),('conclusion','success')]:
            with self.subTest(field=field):
                self.assertFalse(original_failed(self.run,self.job|{field:value}))
        for index,field,value in [(12,'number',14),(12,'name','other'),(12,'conclusion','success'),(10,'conclusion','failure'),(12,'status','in_progress')]:
            edited=copy.deepcopy(self.job)
            edited['steps'][index][field]=value
            self.assertFalse(original_failed(self.run,edited))
        self.assertFalse(original_failed(self.run,self.job|{'steps':self.job['steps']+[self.job['steps'][-1]]}))
    def test_branch_recreation_or_unindexed_run_refused(self):
        row=dict(id=42,head_branch=BRANCH,path=SIDE_WORKFLOW,event='push',run_attempt=1)
        self.assertTrue(first_created_run(dict(total_count=1,workflow_runs=[row]),42))
        for history in (dict(total_count=0,workflow_runs=[]),dict(total_count=2,workflow_runs=[row,row]),dict(total_count=1,workflow_runs=[row|{'run_attempt':2}]),dict(total_count=1,workflow_runs=[row|{'id':41}])):
            self.assertFalse(first_created_run(history,42))
    def test_aggregate_allowlist(self):
        known='GPUI_PRIVATE_SENDER_SOURCE_A BASELINE elapsed_ms=2010 duration_ms=2000 rms_ppm=250000 packets=100 bytes=25000'
        receiver='GUI_MIX_ORIGINAL_ACQUISITION_C_FROM_A BASELINE bytes=25000 concealed=0 duration_ms=2000 emitted=1 enabled=1 inserted=0 muted=0 packets=100 pub=1 removed=0 rms_ppm=100000 same=1 sub=1'
        for line in (known,receiver,'GPUI_PRIVATE_SENDER_SOURCE_B REPEAT_1_A_EXPLICIT_MIC UNKNOWN','GUI_MIX_TWO_RECEIVERS BASELINE c400 min=0.90 median=1.25 max=1.82','FAIL_GUI_MIX_SPECTRAL_B_400 min=0.98 median=1.33 max=1.69'):
            self.assertTrue(allowed(line),line)
        for line in (known+' identity=user-1',known.replace('BASELINE','PRIVATE_NAME'),known.replace('250000','1000001'),known.replace('duration_ms=2000','duration_ms=501'),receiver+' handle=9',receiver.replace('rms_ppm=100000','rms_ppm=999999999'),'arbitrary /path token=secret','::warning::not printable'):
            self.assertFalse(allowed(line),line)

if __name__=='__main__':unittest.main()
