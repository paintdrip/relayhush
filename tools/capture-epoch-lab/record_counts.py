"""Forward existing fixture stdout, while saving only checked numeric counts locally. Never store raw logs."""
import json,re,sys
from pathlib import Path
ROW=re.compile(r'GPUI_EPOCH_COUNT role=([abc]) closed_callbacks=(0|[1-9][0-9]{0,3}) attempted=([01]) ok=([01])\Z')
def main(mode,name,dest):
    if mode not in ('count-only','conditional') or name not in ('carrier_one','carrier_two','normal','quiet'):raise ValueError('fixed scenario required')
    results={r:[0,0,0,0] for r in 'abc'}
    for line in sys.stdin:
        print(line,end='',flush=True)
        s=line.rstrip('\r\n')
        if not s.startswith('GPUI_EPOCH_COUNT '):continue
        row=ROW.fullmatch(s)
        if not row:raise ValueError('malformed already sanitized control receipt')
        r,n,a,ok=row.groups();n,a,ok=int(n),int(a),int(ok)
        if a!=int(n>=20 and mode=='conditional') or not ok:raise ValueError('conditional decision was not confirmed')
        out=results[r];out[0]+=1;out[1]+=int(n>=20);out[2]+=a;out[3]=max(out[3],n)
        if out[0]>48:raise ValueError('unexpected receipt count')
    # No receipts must not masquerade as an observed 0-callback interval.
    if not any(v[0] for v in results.values()):raise ValueError('no closed-interval evidence recorded')
    with (dest/(name+'.json')).open('x') as out:json.dump(results,out,sort_keys=True)
    print('GPUI_EPOCH_SUMMARY '+name+' '+json.dumps(results,sort_keys=True),flush=True)
if __name__=='__main__':main(sys.argv[1],sys.argv[2],Path(sys.argv[3]))
