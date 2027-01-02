"""Private fixture delivery clock. Only byte counts and monotonic wall-time landmarks; never PCM.
This cannot infer when a headset sounded or how long a network packet travelled."""
import math
import time

ROLES=frozenset(('a','b','c','a_input','b_input','c_input','a_remap'))
BYTES_PER_SECOND=96000

class DeliveryClock:
    def __init__(self,started=None,*,on_delivery=None):
        self.origin=None;self.rows={};self.on_delivery=on_delivery
        if started is not None:self.begin(started)
    def begin(self,now=None):
        stamp=time.monotonic() if now is None else now
        if self.origin is not None or not isinstance(stamp,(int,float)) or not math.isfinite(stamp):
            self.origin=float('nan');return
        self.origin=stamp
    def _time(self,stamp):
        if self.origin is None or type(stamp) not in (int,float) or not math.isfinite(stamp):return None
        delay=stamp-self.origin
        return round(1000*delay) if 0<=delay<=20 else None
    def started(self,role,stamp):
        if role not in ROLES:return
        value=self._time(stamp)
        if role in self.rows or value is None:self.rows[role]=None;return
        self.rows[role]=[value,None,None,None,None,0,0]
    def read(self,role,count,stamp):
        row=self.rows.get(role)
        if row is None:return
        now=self._time(stamp);previous=row[4] if row[4] is not None else row[0]
        if (now is None or now<previous or type(count) is not int or
                not row[6]<count<=BYTES_PER_SECOND*12):
            self.rows[role]=None;return
        if row[1] is None:row[1]=now
        else:row[5]=max(row[5],now-previous)
        if row[2] is None and count>=BYTES_PER_SECOND//10:row[2]=now
        if row[3] is None and count>=BYTES_PER_SECOND:row[3]=now
        previous_count=row[6]
        row[4],row[6]=now,count
        if self.on_delivery is not None and role=='c':
            for n,tag in ((BYTES_PER_SECOND,'core-start'),(2*BYTES_PER_SECOND,'core-stop')):
                if previous_count<n<=count:self.on_delivery(tag)
    def summary(self,role,expected):
        row=self.rows.get(role)
        if not row or type(expected) is not int or expected<BYTES_PER_SECOND or row[6]!=expected or None in row[:5]:return None
        return tuple(row[:6])
    def report(self,label,roles,expected):
        # Never pass free-form field text through the diagnostic logger.
        if (not isinstance(label,str) or not label.isascii() or not 1<=len(label)<=60
                or any(c not in 'ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_' for c in label)):return
        for role in sorted(set(roles)&ROLES):
            data=self.summary(role,expected)
            fields=('spawn_ms','first_bytes_ms','first_100ms_ms','first_second_ms','full_ms','max_read_gap_ms')
            print('GPUI_VIRTUAL_READER_CLOCK '+label+' '+role+' '+(
                ' '.join(f'{k}={n}' for k,n in zip(fields,data)) if data else 'UNKNOWN'),flush=True)
