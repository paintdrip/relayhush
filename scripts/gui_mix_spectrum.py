"""Transient numeric fingerprints of invented fixture tones. No PCM is written or returned."""
import array
import math
from statistics import median

RATE,N,COUNT=48000,4800,10
# Disjoint regions only. They are diagnostic, never substitutes for the original gates.
BANDS={400:(300,500),700:(590,790),900:(810,1030),1300:(1100,1500)}
WINDOW=tuple(.5-.5*math.cos(2*math.pi*i/N) for i in range(N))
NORM=N*sum(w*w for w in WINDOW)


def fingerprint(raw,targets):
    if any(f not in BANDS for f in targets):raise ValueError('unknown fixture band')
    pcm=array.array('h');pcm.frombytes(raw)
    if len(pcm)<N*COUNT:raise ValueError('incomplete fixture')
    valid=pcm[-N*COUNT:]
    bins={f:tuple(range(BANDS[f][0],BANDS[f][1]+1,10)) for f in targets}
    coeff={hz:2*math.cos(2*math.pi*hz/RATE) for freq in targets for hz in bins[freq]}
    levels={f:[] for f in targets}
    for ti in range(COUNT):
        cell=[v*w for v,w in zip(valid[ti*N:(ti+1)*N],WINDOW)]
        powers={}
        # 10 Hz bins are exactly orthogonal here. No resampling or aliasing
        # and no dependency on a numerical package/version in the hosted runner.
        for hz,k in coeff.items():
            a=b=0.
            for val in cell:
                a,b=val+k*a-b,a
            powers[hz]=max(0.,a*a+b*b-k*a*b)
        for freq in targets:
            keys=bins[freq];rows=[powers[hz] for hz in keys];total=sum(rows)
            rms=math.sqrt(2*total/NORM)
            at=max(range(len(rows)),key=rows.__getitem__);peak=float(keys[at])
            if 0<at<len(rows)-1:
                l,c,r=(math.log(max(v,1e-12)) for v in rows[at-1:at+2])
                den=l-2*c+r
                if den<-.00001:peak+=10*max(-.5,min(.5,.5*(l-r)/den))
            focus=(sum(rows[max(0,at-2):at+3])/total if total>0 else 0.)
            levels[freq].append((rms,peak,focus))
    result={}
    for freq,rows in levels.items():
        audible=[(hz,share) for level,hz,share in rows if level>=8]
        result[freq]={'rms':median(r[0] for r in rows),'hz':median(h for h,_ in audible) if audible else -1,
                      'min_hz':min((h for h,_ in audible),default=-1),'max_hz':max((h for h,_ in audible),default=-1),
                      'windows':len(audible),'tonal':median(h for _,h in audible) if audible else 0.}
    return result


TRACKS={'a_input':(400,),'b_input':(700,),'a':(700,900,1300),'b':(400,900,1300),'c':(400,700)}

def bundle(raw):
    return {role:fingerprint(raw[role],hz) for role,hz in TRACKS.items()}

def report(when,raw,reference):
    for role,rows in bundle(raw).items():
        for freq,row in rows.items():
            base=reference.get(role,{}).get(freq,{}).get('rms',0)
            ratio=row['rms']/base if base>=8 else -1
            print(f'GUI_MIX_FREQUENCY_WITNESS {when} {role}{freq} rms={row["rms"]:.0f} ref_rms={base:.0f} '
                  f'ratio={ratio:.2f} peak_hz={row["hz"]:.1f} range={row["min_hz"]:.0f}:{row["max_hz"]:.0f} '
                  f'tonal={row["tonal"]:.2f} windows={row["windows"]}',flush=True)
