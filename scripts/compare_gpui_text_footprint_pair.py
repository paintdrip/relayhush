#!/usr/bin/env python3
"""Validate actual same-runner ABBA owned text trial aggregates; no fabricated measurements."""
import argparse
import json
import math
from pathlib import Path
import re
import statistics

BASE_SHA='4c1219d5d2f324a13ef74bef2380bc83fcccbe47'
TRIALS=('1-baseline','2-candidate','3-candidate','4-baseline')
PHASES=('signed_out_idle','signed_in_text_idle')
SHA=re.compile(r'[a-f0-9]{64}')
COMMIT=re.compile(r'[a-f0-9]{40}')


def require(condition, reason):
    if not condition: raise ValueError(reason)


def numeric(value):
    return type(value) in (float,int) and math.isfinite(value)


def validate_trial(value):
    require(type(value) is dict and set(value)=={'schema','desktop_sha256','server_sha256','desktop_bytes','viewport','warmup_seconds','language','native_voice','software_graphics','clean_close','phases'},'unexpected trial schema')
    require(value['schema']==1 and value['viewport']==[1100,730] and value['warmup_seconds']==10 and value['language']=='ru','unmatched viewport/warmup/language')
    require(value['native_voice'] is False and value['software_graphics'] is True and value['clean_close'] is True,'not successful owned text fixture')
    for key in ('desktop_sha256','server_sha256'):
        require(isinstance(value[key],str) and SHA.fullmatch(value[key]),'invalid executable fingerprint')
    require(type(value['desktop_bytes']) is int and value['desktop_bytes']>0,'invalid executable size')
    require(type(value['phases']) is dict and set(value['phases'])==set(PHASES),'missing or extra phase')
    for phase in value['phases'].values():
        require(type(phase) is dict and set(phase)=={'samples','window_seconds','one_core_cpu_mean_percent','rss_p95_mib'},'unexpected sample schema')
        require(type(phase['samples']) is int and phase['samples']==21,'incomplete sample series')
        require(numeric(phase['window_seconds']) and 19.9<=phase['window_seconds']<=22.0,'unmatched sampling interval')
        require(numeric(phase['rss_p95_mib']) and phase['rss_p95_mib']>0,'invalid RSS')
        require(numeric(phase['one_core_cpu_mean_percent']) and phase['one_core_cpu_mean_percent']>=0,'invalid one-core CPU')
    return value


def compare(trials, baseline, candidate, baseline_lock, candidate_lock, baseline_desktop_sha, candidate_desktop_sha):
    require(baseline==BASE_SHA and isinstance(candidate,str) and COMMIT.fullmatch(candidate) and candidate!=baseline,'wrong source roots')
    require(all(isinstance(x,str) and SHA.fullmatch(x) for x in (baseline_lock,candidate_lock)),'invalid Cargo.lock hashes')
    require(all(isinstance(x,str) and SHA.fullmatch(x) for x in (baseline_desktop_sha,candidate_desktop_sha)) and baseline_desktop_sha!=candidate_desktop_sha,'distinct held desktop hashes required')
    require(type(trials) is dict and set(trials)==set(TRIALS),'missing/extra ABBA trial')
    observations={k:validate_trial(trials[k]) for k in TRIALS}
    held={'baseline':baseline_desktop_sha,'candidate':candidate_desktop_sha}
    for key,value in observations.items():
        require(value['desktop_sha256']==held[key.split('-',1)[1]],'trial differs from independently held pre-ABBA desktop hash')
    for first,second in ((TRIALS[0],TRIALS[3]),(TRIALS[1],TRIALS[2])):
        for field in ('desktop_sha256','server_sha256','desktop_bytes'):
            require(observations[first][field]==observations[second][field],'same-source executable changed between trials')
    require(observations[TRIALS[0]]['desktop_sha256']!=observations[TRIALS[1]]['desktop_sha256'],'source variants produced identical desktop bytes; no evidenced comparison')
    summary={}
    for phase in PHASES:
        summary[phase]={}
        for metric in ('rss_p95_mib','one_core_cpu_mean_percent'):
            baseline_values=[observations[TRIALS[i]]['phases'][phase][metric] for i in (0,3)]
            candidate_values=[observations[TRIALS[i]]['phases'][phase][metric] for i in (1,2)]
            summary[phase][metric]={'baseline':baseline_values,'candidate':candidate_values,
                  'paired_delta_candidate_minus_baseline':[round(b-a,3) for a,b in zip(baseline_values,candidate_values)],
                  'median_delta_candidate_minus_baseline':round(statistics.median(candidate_values)-statistics.median(baseline_values),3)}
    return {'schema':1,'baseline_commit':baseline,'candidate_commit':candidate,
            'baseline_lock_sha256':baseline_lock,'candidate_lock_sha256':candidate_lock,'held_desktop_sha256':held,'trials':observations,
            'measurement_scope':'owned desktop PID only, text-only virtual X11, software graphics, private synthetic account, ABBA; no voice, share, hardware GPU or physical PC estimate',
            'summary':summary}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('trial_root',type=Path);p.add_argument('baseline');p.add_argument('candidate');p.add_argument('output',type=Path)
    p.add_argument('--baseline-lock',required=True);p.add_argument('--candidate-lock',required=True)
    p.add_argument('--baseline-desktop-sha',required=True);p.add_argument('--candidate-desktop-sha',required=True)
    a=p.parse_args()
    require({x.name for x in a.trial_root.iterdir()}==set(TRIALS),'unexpected trial directory inventory')
    trials={}
    for trial in TRIALS:
        path=a.trial_root/trial/'footprint.json'
        require(path.is_file() and not path.is_symlink() and path.stat().st_size<=16384,'missing/untrusted aggregate')
        trials[trial]=json.loads(path.read_text(encoding='utf-8'))
    result=compare(trials,a.baseline,a.candidate,a.baseline_lock,a.candidate_lock,a.baseline_desktop_sha,a.candidate_desktop_sha)
    with a.output.open('x',encoding='utf-8') as f:json.dump(result,f,indent=2,sort_keys=True,allow_nan=False);f.write('\n')
    print('### Same-runner GPUI text-only diagnostic (two AB/BA pairs)')
    print('No call, stream, GPU/VRAM, physical gaming or installer-size measurement.')
    print('| Phase | Metric | Baseline trials | Candidate trials | Median Δ |')
    print('|---|---|---|---|---:|')
    for phase,metrics in result['summary'].items():
        for metric,v in metrics.items():
            print(f"| {phase} | {metric} | {v['baseline']} | {v['candidate']} | {v['median_delta_candidate_minus_baseline']:+.3f} |")


if __name__=='__main__':main()
