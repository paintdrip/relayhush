"""Private synthetic 48 kHz mono diagnostic only; no sample or reference is exported."""
import array
from functools import lru_cache
import math
from statistics import median

RATE, BLOCK, COUNT = 48000, 4800, 10

@lru_cache(maxsize=4)
def basis(freq):
    if freq not in (400, 700, 900, 1300):
        raise ValueError('unexpected diagnostic frequency')
    angles=[2*math.pi*freq*i/RATE for i in range(BLOCK)]
    return [math.cos(x) for x in angles], [math.sin(x) for x in angles]

def trace(data, freq):
    """Ten separate quadrature magnitudes, never one phase-coherent second."""
    samples=array.array('h');samples.frombytes(data)
    if len(samples)<BLOCK*COUNT:
        raise ValueError('expected one complete second of diagnostic PCM')
    c,s=basis(freq)
    result=[]
    for start in range(len(samples)-BLOCK*COUNT,len(samples),BLOCK):
        chunk=samples[start:start+BLOCK]
        a=sum(v*x for v,x in zip(chunk,c));b=sum(v*x for v,x in zip(chunk,s))
        result.append(2*math.hypot(a,b)/BLOCK)
    return tuple(result)

def ratios(current, reference):
    if len(current)!=COUNT or len(reference)!=COUNT or min(reference)<40:
        return ()
    denom=median(reference)
    return tuple(v/denom for v in current)

def check(current, reference, lo, hi):
    samples=ratios(current,reference)
    if not samples or not 0<=lo<=hi:
        return False
    # Draw a stronger boundary for privacy than a bulk RMS/median:
    # even a single 100 ms interval above the silence ceiling is a failure.
    if lo==0:
        return all(0<=v<=hi for v in samples)
    # A true lost interval cannot pass. A single mixed phase boundary may
    # attenuate one 100 ms estimate, but must retain measurable target audio.
    return (lo<=median(samples)<=hi and min(samples)>=.20*lo
            and sum(lo<=v<=hi for v in samples)>=COUNT-1)

def capture_summary(sources, outputs, pid):
    """Only booleans/counts for the known synthetic 'mic' and launched app PID."""
    ids={s.get('index') for s in sources if s.get('name')=='mic'}
    rows=[r for r in outputs if r.get('source') in ids and
          str((r.get('properties') or {}).get('application.process.id',''))==str(pid)]
    return len(rows),sum(r.get('mute') in (True,'yes') for r in rows),sum(r.get('corked') in (True,'yes') for r in rows)
