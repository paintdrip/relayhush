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

def own_speaker_band(levels, role):
    """Same acquisition, no new reader: is the known mic frequency also on its own OS playout?
    Independent monitors do not share a sample origin. Report aggregate band magnitudes,
    not waveform correlation, acoustic echo, AEC's internal reference or a verdict.
    """
    if role not in ('a','b'):return None
    hz=400 if role=='a' else 700
    try:
        source=levels[role+'_input'][hz];output=levels[role][hz]
        if any(len(v)!=COUNT or any(type(n) not in (int,float) or not math.isfinite(n)
                                      or not 0<=n<=65536 for n in v) for v in (source,output)):
            return None
        if min(source)<40:return None
        ref=round(median(source));own=round(median(output))
        # Derive the ratio from those displayed integers; a printed zero can be below one unit.
        return ref,own,round(max(output)),round(1_000_000*own/ref)
    except (KeyError,TypeError):
        return None


def capture_summary(sources, outputs, pid):
    """Only booleans/counts for the known synthetic 'mic' and launched app PID."""
    ids={s.get('index') for s in sources if s.get('name')=='mic'}
    rows=[r for r in outputs if r.get('source') in ids and
          str((r.get('properties') or {}).get('application.process.id',''))==str(pid)]
    return len(rows),sum(r.get('mute') in (True,'yes') for r in rows),sum(r.get('corked') in (True,'yes') for r in rows)


def expected_tracks(voice,stream,*,a_deaf=False,a_mic_off=False,b_deaf=False,b_mic_off=False,b_stream_withdrawn=False):
    """Fixed fixture map: A/B use 400/700; C sends 900 mic and 1300 stream separately."""
    a_mic_off=a_mic_off or a_deaf
    b_mic_off=b_mic_off or b_deaf
    return {('a',900):0 if a_deaf else voice,('a',1300):0 if a_deaf else stream,
            ('a',700):0 if a_deaf or b_mic_off else 100,
            ('b',900):0 if b_deaf else 100,('b',1300):0 if b_deaf or b_stream_withdrawn else 100,
            ('b',400):0 if b_deaf or a_mic_off else 100,
            ('c',400):0 if a_mic_off else 100,('c',700):0 if b_mic_off else 100}
