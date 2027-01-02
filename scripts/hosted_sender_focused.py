"""One authenticated read-only focused comparison after the exact prior red job."""
import json
import os
import re
import sys
import urllib.request
from urllib.error import URLError

from hosted_sender_diagnostic import NoRedirect,REPO,REPO_ID
from gui_sender_focused import PHASES

PREVIOUS_SHA='fdabdbf83070322a88ded77f7d3423e095f23a45'
PREVIOUS_WORKFLOW='.github/workflows/diagnostic-sender-counters.yml'
PREVIOUS_BRANCH='diagnostic/group-sender-counters-20270102'
PREVIOUS_WORKFLOW_ID=477396717
RUN=53242044606
JOB=164879383924
STEP='One isolated synthetic sender counter room; original failure remains authoritative'
BRANCH='diagnostic/group-sender-fixed-window-20270102'
WORKFLOW='.github/workflows/diagnostic-sender-fixed-window.yml'

def prior_failed(run,job):
    if not isinstance(run,dict) or not isinstance(job,dict):return False
    if tuple(run.get(k) for k in ('id','head_sha','path','workflow_id','event','head_branch','run_attempt','status','conclusion')) != (
        RUN,PREVIOUS_SHA,PREVIOUS_WORKFLOW,PREVIOUS_WORKFLOW_ID,'push',PREVIOUS_BRANCH,1,'completed','failure'):return False
    repo=run.get('repository')
    if not isinstance(repo,dict) or (repo.get('full_name'),repo.get('id'))!=(REPO,REPO_ID):return False
    if tuple(job.get(k) for k in ('id','run_id','head_sha','run_attempt','name','status','conclusion'))!=(
        JOB,RUN,PREVIOUS_SHA,1,'sender-source-diagnostic-only','completed','failure'):return False
    steps=job.get('steps')
    if not isinstance(steps,list) or not all(isinstance(s,dict) for s in steps):return False
    selected=[s for s in steps if s.get('number')==16 or s.get('name')==STEP]
    if len(selected)!=1 or tuple(selected[0].get(k) for k in ('number','name','status','conclusion'))!=(16,STEP,'completed','failure'):return False
    return all(len([s for s in steps if s.get('number')==i])==1 and
               any(s.get('number')==i and s.get('status')=='completed' and s.get('conclusion')=='success' for s in steps) for i in range(1,16))

def first_created(history,current):
    if not isinstance(history,dict) or history.get('total_count')!=1:return False
    rows=history.get('workflow_runs')
    if not isinstance(rows,list) or len(rows)!=1 or not isinstance(rows[0],dict):return False
    return tuple(rows[0].get(k) for k in ('id','head_branch','path','event','run_attempt'))==(current,BRANCH,WORKFLOW,'push',1)

def verify():
    token=os.environ.get('GH_TOKEN')
    if not token:return False
    opener=urllib.request.build_opener(NoRedirect())
    def get(path):
        req=urllib.request.Request('https://api.github.com/repos/'+REPO+'/actions/'+path,
            headers={'Accept':'application/vnd.github+json','Authorization':'Bearer '+token,
                     'X-GitHub-Api-Version':'2022-11-28','User-Agent':'relayhush-focused-diagnostic'},method='GET')
        with opener.open(req,timeout=20) as res:
            raw=res.read(1024*1024+1)
            if res.status!=200 or len(raw)>1024*1024:raise ValueError('invalid response')
        return json.loads(raw)
    try:
        if not prior_failed(get(f'runs/{RUN}'),get(f'jobs/{JOB}')):return False
        current=int(os.environ.get('GITHUB_RUN_ID','0'))
        return current>0 and first_created(get('runs?branch=diagnostic%2Fgroup-sender-fixed-window-20270102&event=push&per_page=100'),current)
    except (OSError,URLError,ValueError,TypeError,AttributeError):return False

LABEL=r'(?:'+ '|'.join(PHASES)+r')'
FIXED={'FAIL_FOCUSED_SCOPE','FAIL_FOCUSED_COMPARISON_UNKNOWN','FAIL_FOCUSED_CLEANUP',
       'FAIL_PRIVATE_SENDER_DIAGNOSTIC_BUILD_SCOPE','FOCUSED_COMPARISON_COMPLETE_ORIGINAL_RED_RETAINED',
       'FOCUSED_TEARDOWN_COMPLETE_ORIGINAL_RED_RETAINED','REFUSED_FOCUSED_WITHOUT_PRIOR_FAILURE','REFUSED_DUPLICATE_FOCUSED_DIAGNOSTIC'}
def allowed(line):
    if not line.isascii() or len(line)>512:return False
    if line in FIXED:return True
    if re.fullmatch(r'FOCUSED_SCOPE '+LABEL+r' (?:UNKNOWN|BASELINE|SAME|REPUBLISHED)',line):return True
    if re.fullmatch(r'FOCUSED_WINDOW '+LABEL+r' UNKNOWN',line):return True
    prefixes=[
      (r'FOCUSED_WINDOW '+LABEL+r' KNOWN ',{'capture_ms':2300,'sender_ack_ms':200,'sender_tail_ms':250,'receiver_ack_ms':200,'receiver_tail_ms':250,'sender_ms':2300,'receiver_ms':2300,'sender_rms_ppm':1_000_000,'receiver_rms_ppm':1_000_000,'concealed':100_000_000,'inserted':100_000_000,'removed':100_000_000}),
      (r'FOCUSED_PCM '+LABEL+r' (?:A_INPUT|A_REMAP|A|C) ',{'rms_ppm':1_000_000,'hz400_min':65536,'hz400_med':65536,'hz400_max':65536}),
      (r'FOCUSED_DECODER '+LABEL+r' ',{'n':10,'rms_min':32768,'rms_med':32768,'rms_max':32768,'tone_min':65536,'tone_med':65536,'tone_max':65536}),
    ]
    for prefix,fields in prefixes:
        m=re.fullmatch(prefix+' '.join(k+r'=([0-9]{1,9})' for k in fields),line)
        if m:return all(0<=int(v)<=hi for v,hi in zip(m.groups(),fields.values()))
    return False

if __name__=='__main__':
    if sys.argv[1:]==['verify-prior']:
        ok=verify()
        print('HOSTED_EXACT_PRIOR_SENDER_FAILURE_VERIFIED' if ok else 'REFUSED_UNVERIFIED_PRIOR_SENDER_FAILURE',flush=True)
        sys.exit(0 if ok else 2)
    if sys.argv[1:]==['filter']:
        for raw in sys.stdin.buffer:
            if len(raw)<=513:
                try:line=raw.rstrip(b'\n').decode('ascii')
                except UnicodeError:continue
                if allowed(line):print(line,flush=True)
        sys.exit(0)
    sys.exit(2)
