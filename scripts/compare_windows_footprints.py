#!/usr/bin/env python3
"""Compare already-consented paired local samples; does not launch or connect to either application."""
import argparse
import json
import math
from pathlib import Path

FIELDS={'schema','app','scenario','os_build','logical_processors','window_seconds','nominal_seconds','sample_count','members',
        'cpu_one_core_mean_pct','cpu_machine_mean_pct','private_resident_p95_bytes','summed_working_set_p95_bytes','private_committed_p95_bytes'}
def validate(r):
    if not isinstance(r,dict) or set(r)!=FIELDS:raise ValueError('unexpected or incomplete aggregate-only schema')
    if r['schema']!=1 or type(r['schema']) is not int or r['app'] not in ('Relayhush','Discord') or r['scenario'] not in ('Idle','Duplex','Share720p30'):
        raise ValueError('unknown report')
    def integer(key,lo,hi):
        if type(r[key]) is not int or not lo<=r[key]<=hi:raise ValueError('invalid integer measurement')
    integer('os_build',10000,999999);integer('logical_processors',1,2048);integer('members',1,64)
    integer('nominal_seconds',4,180);integer('sample_count',5,181)
    maximum=2**53-1
    for key in ('private_resident_p95_bytes','summed_working_set_p95_bytes','private_committed_p95_bytes'):
        integer(key,1,maximum)
    def real(key):
        if type(r[key]) not in (int,float) or not math.isfinite(r[key]):raise ValueError('invalid real measurement')
        return r[key]
    elapsed=real('window_seconds');nom=r['nominal_seconds']
    if (r['sample_count']!=nom+1 or abs(elapsed-nom)>max(1.5,.1*nom) or
        r['private_resident_p95_bytes']>r['summed_working_set_p95_bytes']):raise ValueError('incomplete or inconsistent sample')
    core=real('cpu_one_core_mean_pct');whole=real('cpu_machine_mean_pct')
    if not 0<=core<=r['logical_processors']*102 or not 0<=whole<=102 or abs(core/r['logical_processors']-whole)>.12:
        raise ValueError('CPU normalization does not match')
    return r


def compare(first,second,*,matched):
    rows=[validate(first),validate(second)]
    if not matched or {r['app'] for r in rows}!={'Relayhush','Discord'}:
        raise ValueError('confirm same physical host and workload, with one result from each application')
    if any(first[k]!=second[k] for k in ('scenario','logical_processors','os_build','nominal_seconds','sample_count')) or first['nominal_seconds']<30:
        raise ValueError('different or insufficient workloads')
    if abs(first['window_seconds']-second['window_seconds'])>.1*first['nominal_seconds']:raise ValueError('different elapsed windows')
    rows.sort(key=lambda r:r['app']!='Relayhush')
    lines=['Application | Processes | CPU (one core) | CPU (machine) | Private resident p95 | Summed working set p95* | Private committed p95',
           '--- | ---: | ---: | ---: | ---: | ---: | ---:']
    for r in rows:
        mem=[f'{r[k]/1048576:.2f} MiB' for k in ('private_resident_p95_bytes','summed_working_set_p95_bytes','private_committed_p95_bytes')]
        lines.append(' | '.join([r['app'],str(r['members']),f"{r['cpu_one_core_mean_pct']:.2f}%",f"{r['cpu_machine_mean_pct']:.2f}%",*mem]))
    return '\n'.join(lines)+'\n\n*Summed working sets may double-count shared pages. Private committed memory is not resident RAM.'

def read(path):
    if path.stat().st_size>8192:raise ValueError('oversized report')
    return json.loads(path.read_text(encoding='utf-8-sig'))

if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('first',type=Path);ap.add_argument('second',type=Path)
    ap.add_argument('--same-host-matched-workload',action='store_true',help='Confirm same physical Windows host, users, settings and scene; not inferred from JSON')
    args=ap.parse_args()
    try:print(compare(read(args.first),read(args.second),matched=args.same_host_matched_workload))
    except (OSError,ValueError) as err:ap.exit(2,f'Comparison refused: {err}\n')
