"""Read only existing block timestamps and sizes *after* the unmodified measurement refused. Never export PCM."""
from statistics import median_low
NS=1_000_000_000;BPS=96000
LABELS={'bad fixed stream':'bad_fragment','fixed-duration witness':'duration','interval not observed':'outside_ring',
        'missing boundary':'boundary','discontinuous clock':'unstable_clock','no source samples':'no_coverage',
        'missing exact bytes':'missing_bytes','passive observation not covered':'incomplete','excessive private fragment count':'fragments'}
def scope(rows,start,secs):
    if not rows:return 'empty'
    stop=start+secs*NS
    # Block timestamps are userspace delivery, never acoustic latency.
    q=[(t,i,n) for t,i,n in rows if start-60_000_000<=t<=stop+60_000_000]
    if len(q)<2:return 'too_few_observed_blocks'
    zeros=[t-(i+n)*NS//BPS for t,i,n in q];gap=max(y[0]-x[0] for x,y in zip(q,q[1:]))
    first=((start-median_low(zeros))*48000+NS//2)//NS*2
    bound=lambda x:max(-99999,min(99999,round(x)))
    return (f'n={len(q)} gap_ms={bound(gap/1000000)} spread_ms={bound((max(zeros)-min(zeros))/1000000)} '
            f'oldest_lead_ms={bound((start-rows[0][0])/1000000)} newest_tail_ms={bound((rows[-1][0]-stop)/1000000)} '
            f'first_block_ms={bound((q[0][0]-start)/1000000)} last_block_ms={bound((q[-1][0]-stop)/1000000)} '
            f'left_samples={bound((first-rows[0][1])/2)} right_samples={bound((rows[-1][1]+rows[-1][2]-first-secs*BPS)/2)}')
def report(observer,start,secs,err):
    if type(start)!=int or type(secs)!=int or not 4<=secs<=8:raise ValueError('bad interval')
    names={r+s for r in 'abc' for s in ('','_input')}
    if set(observer.lanes)!=names:raise ValueError('bad owned set')
    with observer.lock:
        data={k:[(stamp,idx,len(block)) for stamp,idx,block in v.rows] for k,v in observer.lanes.items()}
    for role in sorted(data):
        print('GPUI_WINDOW_COVERAGE_REFUSED '+LABELS.get(str(err),'other')+' '+role+' '+scope(data[role],start,secs),flush=True)
