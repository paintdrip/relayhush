"""Authenticated read-only historical outcome gate; typed-only diagnostic output."""
import json
import os
import re
import sys
import urllib.request
from urllib.error import URLError

from gui_sender_stats import FIELDS
from gui_mix_witness import validated_receiver_stats
from run_sfu_loopback_lab import LabError

REPO = 'paintdrip/relayhush'
REPO_ID = 1511597455
WORKFLOW_ID = 472221226
SHA = '9596b50fc3810e854314d857f7185078bd6744f6'
RUN = 53238911048
JOB = 164869342993
WORKFLOW = '.github/workflows/gpui-participant-mix.yml'
STEP = 'Run unchanged consent, numeric mix and screen gates on two real member clients'
BRANCH = 'diagnostic/group-sender-counters-20270102'
SIDE_WORKFLOW = '.github/workflows/diagnostic-sender-counters.yml'

def original_failed(run, job):
    if not isinstance(run, dict) or not isinstance(job, dict):
        return False
    if (run.get('id'),run.get('head_sha'),run.get('path'),run.get('run_attempt'),
            run.get('status'),run.get('conclusion')) != (RUN,SHA,WORKFLOW,1,'completed','failure'):
        return False
    if (job.get('id'),job.get('run_id'),job.get('head_sha'),job.get('run_attempt'),
            job.get('name'),job.get('status'),job.get('conclusion')) != (
                JOB,RUN,SHA,1,'isolated-native-participant-mix','completed','failure'):
        return False
    if ((run.get('repository') or {}).get('full_name'),(run.get('repository') or {}).get('id'),
            run.get('workflow_id'),run.get('event'),run.get('head_branch')) != (REPO,REPO_ID,WORKFLOW_ID,'pull_request','feature/ux-2027-01-02'):
        return False
    steps = job.get('steps')
    if not isinstance(steps,list) or not all(isinstance(s,dict) for s in steps):
        return False
    selected=[s for s in steps if s.get('number')==13 or s.get('name')==STEP]
    if len(selected)!=1 or tuple(selected[0].get(k) for k in ('number','name','status','conclusion'))!=(13,STEP,'completed','failure'):
        return False
    return all(len([s for s in steps if s.get('number')==i and s.get('status')=='completed' and s.get('conclusion')=='success'])==1
               and len([s for s in steps if s.get('number')==i])==1 for i in range(1,13))

def first_created_run(history,current):
    # Reject branch recreation even if its new push advertises created=true.
    # An unindexed, ambiguous or paginated result never authorizes a room.
    if not isinstance(history,dict) or history.get('total_count')!=1:
        return False
    rows=history.get('workflow_runs')
    if not isinstance(rows,list) or len(rows)!=1 or not isinstance(rows[0],dict):
        return False
    row=rows[0]
    return (row.get('id'),row.get('head_branch'),row.get('path'),row.get('event'),row.get('run_attempt'))==(
        current,BRANCH,SIDE_WORKFLOW,'push',1)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None

def authenticate_original():
    token=os.environ.get('GH_TOKEN')
    if not token:
        return False
    # Fixed origin/method and paths; no credentials in output, no redirects.
    opener=urllib.request.build_opener(NoRedirect())
    def get(path):
        req=urllib.request.Request('https://api.github.com/repos/'+REPO+'/actions/'+path,
            headers={'Accept':'application/vnd.github+json','Authorization':'Bearer '+token,
                     'X-GitHub-Api-Version':'2022-11-28','User-Agent':'relayhush-private-diagnostic'},method='GET')
        with opener.open(req,timeout=20) as res:
            raw=res.read(1024*1024+1)
            if res.status!=200 or len(raw)>1024*1024:
                raise ValueError('invalid response')
        return json.loads(raw)
    try:
        # Exactly one read of each, never poll or fetch raw logs/secret material.
        ok=original_failed(get(f'runs/{RUN}'),get(f'jobs/{JOB}'))
        if not ok:return False
        current=int(os.environ.get('GITHUB_RUN_ID','0'))
        if current<=0:return False
        return first_created_run(get('runs?branch=diagnostic%2Fgroup-sender-counters-20270102&event=push&per_page=100'),current)
    except (OSError,URLError,ValueError,TypeError,AttributeError):
        return False

PHASE = r'(?:BASELINE|STEADY_NO_MIXER_INTERACTION|VOICE_40_STREAM_100|VOICE_40_STREAM_35|VOICE_ZERO_STREAM_35|VOICE_RESTORE_40|STREAM_ZERO_VOICE_40|STREAM_RESTORE_35|VOICE_MUTE_PRESERVES_40|VOICE_UNMUTE_RESTORES_40|STREAM_MUTE_PRESERVES_35|GLOBAL_DEAFEN|GLOBAL_LISTEN_LOCAL_SELECTIONS|EXPLICIT_MIC_RESUME_BEFORE_ANY_MIXER_ACTION|STREAM_UNMUTE_RESTORES_35|RECEIVER_ONLY_STOP|RECEIVER_ONLY_EXPLICIT_RESELECT|PUBLISHER_STOP_BOTH_RECEIVERS|NEW_TRACK_NO_AUTO_LISTEN|NEW_TRACK_EXPLICIT_[AB]_RESELECT|REPEAT_[1-6]_[AB]_(?:DEAFEN|LISTEN_NO_MIC|EXPLICIT_MIC)|FINAL_RESTORE_DEFAULTS)'
RATIO=r'[0-9]{1,6}\.[0-9]{2}'
FIXED={
    'PRIVATE_SENDER_DIAGNOSTIC_ONLY_ORIGINAL_FAILURE_RETAINED',
    'GPUI_PRIVATE_SENDER_STATS_DIAGNOSTIC_ONLY_ORIGINAL_GATE_SEPARATE',
    'GUI_MIX_ORIGINAL_FREQUENCY_WITNESS_UNAVAILABLE_FAILURE_RETAINED',
    'GUI_MIX_ADDITIONAL_WITNESS_UNAVAILABLE_ORIGINAL_FAILURE_RETAINED',
    'FAIL_GUI_MIX_BASELINE_BOTH_TRACKS',
    'FAIL_PRIVATE_SENDER_DIAGNOSTIC_BUILD_SCOPE',
    'NATIVE_GUI_PARTICIPANT_MIX_PASS (real two receivers, real separately authorized synthetic stream source)',
}
RECEIVER_FIELDS=('bytes','concealed','duration_ms','emitted','enabled','inserted','muted','packets','pub','removed','rms_ppm','same','sub')

def allowed(line):
    if len(line)>1024 or not line.isascii():
        return False
    if line in FIXED:
        return True
    if re.fullmatch(r'GUI_MIX_GENERATED_INPUTS_PRESENT '+PHASE,line):
        return True
    m=re.fullmatch(r'GPUI_PRIVATE_SENDER_SOURCE_[AB] '+PHASE+r' (UNKNOWN|(?:[a-z_]+=[0-9]{1,8} ?)+)',line)
    if m:
        if m[1]=='UNKNOWN':return True
        pairs=m[1].split()
        if len(pairs)!=len(FIELDS):return False
        row={k:int(v) for k,v in (p.split('=') for p in pairs)}
        return set(row)==set(FIELDS) and all(lo<=row[k]<=hi for k,(lo,hi) in FIELDS.items()) and abs(row['duration_ms']-row['elapsed_ms'])<=500
    m=re.fullmatch(r'GUI_MIX_ORIGINAL_ACQUISITION_C_FROM_[AB] '+PHASE+r' ((?:[a-z_]+=-?[0-9]{1,9} ?)+)',line)
    if m:
        pairs=m[1].split()
        row={k:int(v) for k,v in (p.split('=') for p in pairs)}
        if len(pairs)!=len(RECEIVER_FIELDS) or set(row)!=set(RECEIVER_FIELDS):return False
        try:validated_receiver_stats({'a':row,'b':row})
        except (LabError,ValueError,TypeError,RuntimeError):return False
        return True
    return bool(
        re.fullmatch(r'GUI_MIX_ORIGINAL_ACQUISITION_(?:COUNTERS_UNKNOWN '+PHASE+r'|BRACKET '+PHASE+r' begin_ack_ms=[0-9]{1,3} capture_ms=[0-9]{1,4} end_report_ms=[0-9]{1,3})',line)
        or re.fullmatch(r'GUI_MIX_TWO_RECEIVERS '+PHASE+r' (?:a_input400|b400|c400|b_input700|a700|c700) min='+RATIO+r' median='+RATIO+r' max='+RATIO,line)
        or re.fullmatch(r'GUI_MIX_PHASE_VERIFIED '+PHASE+r' '+r' '.join(f'{r}={RATIO}' for r in ('a900','a1300','a700','b900','b1300','b400')),line)
        or re.fullmatch(r'GPUI_OVERLAP_C_FROM_[AB] '+PHASE+r' (?:UNKNOWN|n=[0-9]{1,2} '+r' '.join(k+r'=[0-9]{1,5}' for k in ('rms_min','rms_med','rms_max','tone_min','tone_med','tone_max'))+')',line)
        or re.fullmatch(r'GPUI_OVERLAP_C_DECODED_INTERVAL_UNKNOWN '+PHASE,line)
        or re.fullmatch(r'FAIL_GUI_MIX_SPECTRAL_(?:A|B|C|A_INPUT|B_INPUT)_(?:400|700|900|1300) (?:invalid-baseline|min='+RATIO+r' median='+RATIO+r' max='+RATIO+r')',line)
        )

if __name__=='__main__':
    if sys.argv[1:]==['verify-original']:
        ok=authenticate_original()
        print('HOSTED_EXACT_ORIGINAL_NUMERIC_FAILURE_VERIFIED' if ok else 'REFUSED_UNVERIFIED_ORIGINAL_NUMERIC_FAILURE',flush=True)
        sys.exit(0 if ok else 2)
    if sys.argv[1:]==['filter']:
        # No raw log export or file retention. In particular discard OCR, paths,
        # names/identities/handles, exceptions, arbitrary stats, and stderr.
        for raw in sys.stdin.buffer:
            if len(raw)<=1025:
                try:line=raw.rstrip(b'\n').decode('ascii')
                except UnicodeError:continue
                try:ok=allowed(line)
                except (LabError,ValueError,TypeError,RuntimeError):ok=False
                if ok:print(line,flush=True)
        sys.exit(0)
    sys.exit(2)
