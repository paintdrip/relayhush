"""Private RTC aggregates bracketing the original virtual recording. Never captures audio itself."""
from contextlib import contextmanager, suppress
import json
import os
from pathlib import Path
import sys
import threading
import time
from gui_mix_witness import validated_receiver_stats
from run_sfu_loopback_lab import LabError

def covered(ack_ms,elapsed_ms,tail_ms):
    return all(type(x) is int for x in (ack_ms,elapsed_ms,tail_ms)) and (
        0<=ack_ms<=700 and 1800<=elapsed_ms<=3800 and 0<=tail_ms<=800)

class CaptureBrackets:
    def __init__(self,directory):
        if sys.platform!='linux':raise LabError('FAIL_MIX_BRACKET_LINUX_ONLY')
        self.dir=Path(directory);root=self.dir.parent;self.seq=0;self.latest=None
        if (self.dir.name!='c' or root.parent!=Path('/tmp') or not root.name.startswith('rhgui-')
                or self.dir.resolve()!=self.dir or not self.dir.is_dir()
                or any(p.stat().st_uid!=os.geteuid() or p.stat().st_mode&0o077 for p in (root,self.dir))):
            raise LabError('FAIL_MIX_BRACKET_PRIVATE_SCOPE')

    @contextmanager
    def capture(self):
        self.seq+=1;self.latest=None
        if self.seq>64:
            yield
            return
        base=self.dir/f'rtc-{self.seq}-'
        path=lambda field:base.with_name(base.name+field)
        st={'start':time.monotonic(),'end':None,'ack':None,'tail':None,'file':path('result'),'ready':threading.Event()}
        try:path('begin').write_bytes(b'1')
        except OSError:
            yield
            return
        self.latest=st
        def stamp():
            try:
                while time.monotonic()-st['start']<6:
                    now=time.monotonic()
                    if st['ack'] is None and path('ack').is_file():st['ack']=now
                    if st['end'] is not None:
                        if st['file'].is_file():
                            st['tail']=time.monotonic()
                            break
                        if now-st['end']>.82:break
                    time.sleep(.015)
            except OSError:pass
            finally:st['ready'].set()
        # The primary recorder never waits for a new subscription, a reader, an ACK, or a retry.
        threading.Thread(target=stamp,daemon=True).start()
        try:yield
        finally:
            st['end']=time.monotonic()
            with suppress(OSError):path('end').write_bytes(b'1')

    def summary(self,wait=.82,*,sample=None):
        st=self.latest if sample is None else sample
        if not st or not st['ready'].wait(max(0,min(wait,.85))) or any(st[k] is None for k in ('ack','end','tail')):
            return None
        timing=tuple(round(1000*(st[b]-st[a])) for a,b in [('start','ack'),('start','end'),('end','tail')])
        if not covered(*timing):return None
        try:
            f=st['file']
            if f.is_symlink() or not f.is_file() or f.stat().st_size>2048:return None
            return timing,validated_receiver_stats(json.loads(f.read_text()))
        except (OSError,ValueError,TypeError,LabError):return None

    def report(self,label,*,sample=None):
        data=self.summary(sample=sample)
        if data is None:
            print('GUI_MIX_ORIGINAL_ACQUISITION_COUNTERS_UNKNOWN '+label,flush=True)
            return
        (ack,total,tail),rows=data
        print(f'GUI_MIX_ORIGINAL_ACQUISITION_BRACKET {label} begin_ack_ms={ack} capture_ms={total} end_report_ms={tail}',flush=True)
        for who,row in rows.items():
            print('GUI_MIX_ORIGINAL_ACQUISITION_C_FROM_'+who.upper()+' '+label+' '+' '.join(f'{k}={row[k]}' for k in sorted(row)),flush=True)
