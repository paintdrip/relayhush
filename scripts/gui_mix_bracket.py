"""Private RTC aggregates bracketing the original virtual recording. Never captures audio itself."""
from contextlib import contextmanager, suppress
import json
import os
from statistics import median_low
from pathlib import Path
import sys
import threading
import time
from gui_mix_witness import validated_receiver_stats
from run_sfu_loopback_lab import LabError

def covered(ack_ms,elapsed_ms,tail_ms):
    return all(type(x) is int for x in (ack_ms,elapsed_ms,tail_ms)) and (
        0<=ack_ms<=700 and 1800<=elapsed_ms<=3800 and 0<=tail_ms<=800)

def checked_tenths(values):
    if (not isinstance(values,list) or not 5<=len(values)<=16 or
        any(not isinstance(row,list) or len(row)!=2 or not all(type(v) is int for v in row) or
            not 0<=row[0]<=32768 or not 0<=row[1]<=65536 for row in values)):return None
    rms,tone=zip(*values)
    return (len(values),min(rms),median_low(rms),max(rms),min(tone),median_low(tone),max(tone))

class CaptureBrackets:
    def __init__(self,directory,senders=None,focused=False):
        if sys.platform!='linux':raise LabError('FAIL_MIX_BRACKET_LINUX_ONLY')
        self.dir=Path(directory);root=self.dir.parent;self.seq=0;self.latest=None;self.senders=senders;self.focused=focused
        if (self.dir.name!='c' or root.parent!=Path('/tmp') or not root.name.startswith('rhgui-')
                or self.dir.resolve()!=self.dir or not self.dir.is_dir()
                or any(p.stat().st_uid!=os.geteuid() or p.stat().st_mode&0o077 for p in (root,self.dir))):
            raise LabError('FAIL_MIX_BRACKET_PRIVATE_SCOPE')
        flag=self.dir/'enable-private-decoder-overlap'
        self.overlap=not flag.is_symlink() and flag.is_file() and flag.stat().st_size==1 and flag.read_bytes()==b'1'

    def primary_delivery(self,tag):
        st=self.latest
        if not self.overlap or not st or st['end'] is not None or tag not in ('core-start','core-stop'):return
        if tag=='core-stop' and 'core-start' not in st:return
        if tag not in st:
            try:st['file'].with_name(f'rtc-{self.seq}-'+tag).write_bytes(b'1');st[tag]=True
            except OSError:pass

    def decoded_report(self,label,sample):
        if not self.overlap:return
        if (sample and sample.get('core-start') and sample.get('core-stop') and sample.get('end') is not None):
            f=sample['file'].with_name(sample['file'].name.removesuffix('result')+'decoded-tenths')
            try:
                if not f.is_symlink() and f.is_file() and 0<f.stat().st_size<=1000:
                    obj=json.loads(f.read_text(encoding='ascii'))
                    if isinstance(obj,dict) and set(obj)=={'a','b'}:
                        for who in ('a','b'):
                            row=checked_tenths(obj[who])
                            fields=('n','rms_min','rms_med','rms_max','tone_min','tone_med','tone_max')
                            print('GPUI_OVERLAP_C_FROM_'+who.upper()+' '+label+' '+(' '.join(f'{k}={v}' for k,v in zip(fields,row)) if row else 'UNKNOWN'),flush=True)
                        return
            except (OSError,ValueError,TypeError):pass
        print('GPUI_OVERLAP_C_DECODED_INTERVAL_UNKNOWN '+label,flush=True)


    @contextmanager
    def capture(self):
        self.seq+=1;self.latest=None
        if self.seq>64:
            yield
            return
        base=self.dir/f'rtc-{self.seq}-'
        path=lambda field:base.with_name(base.name+field)
        st={'start':time.monotonic(),'end':None,'ack':None,'tail':None,'file':path('result'),'ready':threading.Event()}
        if self.senders is not None:st['sender_seq']=self.seq
        if self.focused:
            if self.senders is None:raise LabError('FAIL_FOCUSED_SCOPE')
            st['sender_ack']=None;st['sender_tail']=None
            sender_root=self.dir.parent/'a'
            sender_ack=sender_root/f'sender-{self.seq}-ack'
            sender_result=sender_root/f'sender-{self.seq}-result'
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
                    if self.focused and st['sender_ack'] is None and sender_ack.is_file():
                        st['sender_ack']=now
                    if st['end'] is not None:
                        if not self.focused:
                            if st['file'].is_file():
                                st['tail']=time.monotonic()
                                break
                        else:
                            if st['tail'] is None and st['file'].is_file():st['tail']=now
                            if st['sender_tail'] is None and sender_result.is_file():st['sender_tail']=now
                            if st['tail'] is not None and st['sender_tail'] is not None:break
                        if now-st['end']>.82:break
                    time.sleep(.015)
            except OSError:pass
            finally:st['ready'].set()
        # The primary recorder never waits for a new subscription, a reader, an ACK, or a retry.
        threading.Thread(target=stamp,daemon=True).start()
        if self.senders is not None:self.senders.marker(self.seq,'begin')
        try:yield
        finally:
            st['end']=time.monotonic()
            with suppress(OSError):path('end').write_bytes(b'1')
            if self.senders is not None:self.senders.marker(self.seq,'end')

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
        st=self.latest if sample is None else sample
        if self.senders is not None and st and 'sender_seq' in st:
            self.senders.report(label,st['sender_seq'])
        data=self.summary(sample=sample)
        self.decoded_report(label,self.latest if sample is None else sample)
        if data is None:
            print('GUI_MIX_ORIGINAL_ACQUISITION_COUNTERS_UNKNOWN '+label,flush=True)
            return
        (ack,total,tail),rows=data
        print(f'GUI_MIX_ORIGINAL_ACQUISITION_BRACKET {label} begin_ack_ms={ack} capture_ms={total} end_report_ms={tail}',flush=True)
        for who,row in rows.items():
            print('GUI_MIX_ORIGINAL_ACQUISITION_C_FROM_'+who.upper()+' '+label+' '+' '.join(f'{k}={row[k]}' for k in sorted(row)),flush=True)
