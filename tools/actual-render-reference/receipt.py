"""Preserve the original runner outcome (caller uses pipefail); qualify the distinct telemetry baseline."""
import re,sys
FIELDS=('n','flags','capture_channels','reverse_channels','max_skew_ms','input_own','input_other','render_own','render_other','output_own','output_other','own_ppm','phase_ppm')
def baseline(line):
    parts=line.split()
    if len(parts)!=3+len(FIELDS) or parts[:2]!=['GPUI_NATIVE_RENDER_REF','BASELINE'] or parts[2] not in ('a','b'):return None
    d={}
    for k,i in zip(FIELDS,parts[3:]):
        if not re.fullmatch(k+r'=-?[0-9]{1,14}',i):return None
        d[k]=int(i.split('=')[1])
    if not (6<=d['n']<=16 and d['flags']==7 and d['capture_channels'] in (1,2) and d['reverse_channels'] in (1,2) and 0<=d['max_skew_ms']<=45 and 40<=d['input_own']<=65536 and
            all(0<=d[k]<=93500 for k in FIELDS[6:-2]) and -1<=d['phase_ppm']<=1000000 and 0<=d['own_ppm']<=2400000000):return None
    return parts[2]
def main(lines):
    members=set()
    for line in lines:
        # All original messages here already went to Actions stdout in the unchanged baseline run.
        # The added native channel is always a fixed numerical schema. Do not create a log file.
        print(line,end='',flush=True);role=baseline(line)
        if role:members.add(role)
    print('GPUI_RENDER_REF_REAL_BASELINE_MEMBERS '+str(len(members))+'/2 missing_not_zero',flush=True)
    return 0 if members=={'a','b'} else 3
if __name__=='__main__':sys.exit(main(sys.stdin))
