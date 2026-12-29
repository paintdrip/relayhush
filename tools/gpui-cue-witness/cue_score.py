"""Bounded in-memory comparison to the four exact first-party notification pulses."""
from pathlib import Path
import numpy as np
NAMES=('mute','unmute','deafen','undeafen')
class FitFailure(ValueError):
    def __init__(self,reason,stats):
        super().__init__(reason)
        self.stats=tuple(max(-3000,min(3000,round(float(x)*1000))) for x in stats)

def load_refs(root):
    if root.name!='known-cues' or set(x.name for x in root.iterdir())!={x+'.pcm' for x in NAMES}:raise ValueError('bad originals')
    refs={}
    for n in NAMES:
        p=root/(n+'.pcm')
        if not p.is_file() or p.is_symlink() or not 900<=p.stat().st_size<=12000:raise ValueError('bad original bounds')
        refs[n]=np.frombuffer(p.read_bytes(),dtype='<i2').astype('float64')
    return refs

def grade(signal,refs,wanted):
    if not isinstance(signal,np.ndarray) or signal.ndim!=1 or not 3200<=len(signal)<=24000*15 or set(refs)!=set(NAMES) or wanted not in (*NAMES,None):
        raise ValueError('capture bounds')
    signal=np.asarray(signal,dtype='float64')
    if not np.all(np.isfinite(signal)):raise ValueError('non-finite sample')
    energy=np.r_[0.,np.cumsum(signal*signal)];table={}
    for name in NAMES:
        ref=refs[name];n=len(ref);full=1<<(len(signal)+n-1).bit_length()
        if len(signal)<n or ref@ref<1.:raise ValueError('capture too short')
        corr=np.fft.irfft(np.fft.rfft(signal,full)*np.conj(np.fft.rfft(ref,full)),full)[:len(signal)-n+1]
        scores=corr/np.sqrt(np.maximum(1.,(energy[n:]-energy[:-n])*(ref@ref)))
        i=int(np.argmax(scores));score=float(scores[i]);whole=float(corr[i]/np.sqrt(max(1.,energy[-1]*(ref@ref))));gain=float(corr[i]/(ref@ref))
        # An additional complete, nonoverlapping copy at another time would be a false extra cue.
        scores[max(0,i-n+1):min(len(scores),i+n)]=0.
        repeat=float(np.max(scores));table[name]=(score,gain,repeat,whole)
    if wanted is None:
        if max(x[0] for x in table.values())>.45 or np.sqrt(np.mean(signal*signal))>150 or np.quantile(np.abs(signal),.999)>650:
            raise FitFailure('unexpected signal',(max(x[0] for x in table.values()),0,0,0,0))
        return (0.,0.)
    score,gain,repeat,whole=table[wanted]
    # Same deterministic excitation makes mute/unmute ~0.90 correlated even for exact originals.
    # Require >=0.93 whole-record fit (penalizes extra/omitted bursts), >=0.045 margin over every
    # competing complete original, and high local gain/correlation. Set before any device run.
    if score<.93 or whole<.93 or not .30<=gain<=2.0 or repeat>.50 or any(v[3]>whole-.045 for k,v in table.items() if k!=wanted):
        raise FitFailure('wrong, missing, weak or duplicate original',(score,whole,gain,repeat,max(v[3] for k,v in table.items() if k!=wanted)))
    return score,gain
