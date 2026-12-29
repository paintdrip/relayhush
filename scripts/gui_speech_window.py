"""Finite six-lane virtual-observer ring; no PCM file, network I/O, default sink or microphone."""
from collections import deque
from array import array
from statistics import median_low
import os, selectors, subprocess, threading, time
from pathlib import Path
HZ=48000;BPS=2*HZ;NS=1_000_000_000
# An observation is at most 8 seconds. Keep 4 additional seconds, never exceed
# the prior 30,000 original fragments, and never merge distinct arrival times.
HISTORY_SECS=12
FRAGMENT_LIMIT=30000
class Lane:
    def __init__(self,*,compare_previous=False):
        self.rows=deque();self.end=0;self.recent_starts=None
        self.arrivals=0;self.previous_ceiling_span=None
        if compare_previous:
            # Numeric byte offsets only (240008 bytes/lane on this Linux API), not
            # another PCM recording. Release at the first positive counterfactual.
            self.recent_starts=array('Q',[0])*(FRAGMENT_LIMIT+1)
    def _compare_previous(self,begin):
        if self.recent_starts is None:return
        slots=len(self.recent_starts)
        self.recent_starts[self.arrivals%slots]=begin;self.arrivals+=1
        if self.arrivals>=slots:
            span=self.end-self.recent_starts[self.arrivals%slots]
            if span<=15*BPS:
                self.previous_ceiling_span=span
                self.recent_starts=None
    def add(self,stamp,block):
        if (type(stamp)!=int or not isinstance(block,bytes) or not 0<len(block)<=4096 or len(block)%2 or
            (self.rows and self.rows[-1][0]>stamp)):raise ValueError('bad fixed stream')
        begin=self.end;self.rows.append((stamp,begin,block));self.end+=len(block)
        while self.rows and self.end-self.rows[0][1]>HISTORY_SECS*BPS:self.rows.popleft()
        if len(self.rows)>FRAGMENT_LIMIT:raise ValueError('excessive private fragment count')
        self._compare_previous(begin)
    def take(self,start,secs):
        if type(start)!=int or type(secs)!=int or not 4<=secs<=8:raise ValueError('fixed-duration witness')
        stop=start+secs*NS;rows=list(self.rows)
        if not rows or rows[0][0]>start-60_000_000 or rows[-1][0]<stop:raise ValueError('interval not observed')
        checks=[(stamp,idx,len(block)) for stamp,idx,block in rows if start-60_000_000<=stamp<=stop+60_000_000]
        if len(checks)<100 or checks[0][0]>start or checks[-1][0]<stop:raise ValueError('missing boundary')
        gaps=[v[0]-u[0] for u,v in zip(checks,checks[1:])]
        zero=[stamp-((idx+n)*NS//BPS) for stamp,idx,n in checks]
        spread=max(zero)-min(zero);gap=max(gaps)
        if spread>45_000_000 or gap>50_000_000:raise ValueError('discontinuous clock')
        # Map one predeclared wall time to the nearest actual frame. Never select by matching an utterance.
        first=((start-median_low(zero))*HZ+NS//2)//NS*2;end=first+secs*BPS
        if rows[0][1]>first or rows[-1][1]+len(rows[-1][2])<end:raise ValueError('no source samples')
        out=bytearray()
        for _,lo,b in rows:
            a,z=max(first,lo),min(end,lo+len(b))
            if a<z:out.extend(b[a-lo:z-lo])
        if len(out)!=secs*BPS:raise ValueError('missing exact bytes')
        return bytes(out),(gap+999999)//1000000,(spread+999999)//1000000
class PrivateWindow:
    def __init__(self,root,envs):
        from gui_speech_witness import check_scope
        import run_two_peer_media_lab as lab
        check_scope(root,envs)
        if set(envs)!=set('abc') or os.getuid()==0 or os.getuid()!=os.geteuid():raise ValueError('owned Linux fixture required')
        self.procs=[];self.sel=selectors.DefaultSelector();self.lanes={};self.lock=threading.Lock()
        self.stop=threading.Event();self.error=threading.Event();self.worker=None
        self.refusal=None;self.reported=set()
        try:
            for role in sorted(envs):
                for key,src in ((role,'out.monitor'),(role+'_input','micfeed.monitor')):
                    sock=str(root/role/'pulse.sock')
                    if envs[role]['PULSE_SERVER']!='unix:'+sock:raise ValueError('private null sink required')
                    proc=lab.spawn(self.procs,['/usr/bin/pacat','--record','--server=unix:'+sock,'--device='+src,
                                      '--raw','--rate=48000','--channels=1','--format=s16le','--latency-msec=12'],
                                   envs[role],root/role,stdout=subprocess.PIPE)
                    self.sel.register(proc.stdout,selectors.EVENT_READ,key);self.lanes[key]=Lane(compare_previous=True)
            self.worker=threading.Thread(target=self._read,daemon=True);self.worker.start()
            deadline=time.monotonic()+6
            while time.monotonic()<deadline and not self.error.is_set():
                with self.lock:
                    if all(v.end>=BPS//3 for v in self.lanes.values()):return
                time.sleep(.01)
            raise ValueError('six private readers never ready')
        except BaseException:
            self.close();raise
    def _read(self):
        lane='unknown'
        try:
            while not self.stop.is_set():
                for key,_ in self.sel.select(.10):
                    lane=key.data;block=os.read(key.fd,4096);stamp=time.monotonic_ns()
                    with self.lock:self.lanes[lane].add(stamp,block)
        except (ValueError,OSError) as exc:
            kind={'bad fixed stream':'bad_fragment','excessive private fragment count':'fragment_limit'}.get(str(exc),'read_error')
            self.refusal=(lane,kind);self.error.set()
    def observe(self,started,secs):
        # The player and original recorders have already finished. This bounded drain changes no timing of that turn.
        target=started+secs*NS;deadline=time.monotonic()+.20
        while not self.error.is_set() and time.monotonic()<deadline:
            with self.lock:
                if all(v.rows and v.rows[-1][0]>=target+15_000_000 for v in self.lanes.values()):
                    result={k:v.take(started,secs) for k,v in self.lanes.items()};break
            time.sleep(.004)
        else:
            if self.error.is_set() and self.refusal:
                print('GPUI_RESIDENT_READER_REFUSED lane=%s reason=%s'%self.refusal,flush=True)
            raise ValueError('passive observation not covered')
        # Report only a bounded count and byte span after the strict window already passed.
        # This does not rescue the original verdict or any refused window.
        with self.lock:
            density={k:v.previous_ceiling_span for k,v in self.lanes.items() if v.previous_ceiling_span is not None and k not in self.reported}
            self.reported.update(density)
        for k,span in sorted(density.items()):
            print(f'GPUI_PREVIOUS_15S_FRAGMENT_CEILING lane={k} fragments={FRAGMENT_LIMIT+1} pcm_span_ms={span*1000//BPS} retained_seconds={HISTORY_SECS} unchanged_ceiling={FRAGMENT_LIMIT}',flush=True)
        return {k:x[0] for k,x in result.items()},max(x[1] for x in result.values()),max(x[2] for x in result.values())
    def close(self):
        from run_sfu_loopback_lab import terminate_group
        self.stop.set()
        if self.worker:self.worker.join(.6)
        for p in reversed(self.procs):terminate_group(p)
        if self.worker:self.worker.join(.6)
        self.sel.close()
        for p in self.procs:
            if p.stdout:p.stdout.close()
        if self.worker and self.worker.is_alive():raise ValueError('passive reader not stopped')
        self.procs.clear();self.lanes.clear()
    def __enter__(self):return self
    def __exit__(self,*_):self.close()
def judge(ref,ordinary,timer,sender,heard,observer):
    import math
    from gui_speech_witness import match,section_matches
    from gui_speech_call import judge_turn,quiet
    from run_sfu_loopback_lab import LabError
    secs=math.ceil(1.25+len(ref)/BPS+1.2)
    try:original=judge_turn(sender,ref,ordinary,heard,report=False)
    except LabError:original=None
    print(f'GPUI_RESIDENT_ORIGINAL_{sender.upper()} pass={int(original is not None)}',flush=True)
    try:sample,gap,spread=observer.observe(round(timer.origin*NS),secs)
    except (ValueError,TypeError):raise LabError('FAIL_RESIDENT_SAME_TIME_COVERAGE') from None
    print(f'GPUI_RESIDENT_BOUND duration_ms={secs*1000} worst_gap_ms={gap} worst_landmark_spread_ms={spread}',flush=True)
    now=judge_turn(sender,ref,sample,heard);src=sender+'_input';offset=match(ref,sample[src])['offset_ms']
    if not all(v['hit'] for v in section_matches(ref,sample[src])):raise LabError('FAIL_RESIDENT_SOURCE_THIRDS')
    if not all(quiet(sample[k+'_input']) for k in 'abc' if k!=sender):raise LabError('FAIL_RESIDENT_OTHER_GENERATOR')
    for role,enabled in sorted(heard.items()):
        if not enabled:continue  # judge_turn already requires the entire passive window to be quiet.
        outcome=section_matches(ref,sample[role]);delta=match(ref,sample[role])['offset_ms']-offset
        print(f'GPUI_RESIDENT_HEARD {sender}_to_{role} relative_lag_ms={delta} parts='+','.join(str(int(v['hit'])) for v in outcome),flush=True)
        if not all(v['hit'] for v in outcome) or not -80<=delta<=400:raise LabError('FAIL_RESIDENT_RECEIVER_PATH')
    if original is None:
        judge_turn(sender,ref,ordinary,heard)  # Keep the canonical verdict, even if the bounded independent observer passed.
        raise LabError('FAIL_RESIDENT_UNEXPECTED_ORIGINAL_VERDICT')
    return Measurements(now,original)

class Measurements(dict):
    def __init__(self,current,original):
        super().__init__(current);self.original=original
