"""Printed only after an original numeric verdict. Never read or echo free-form fields."""
import os,re,stat,time
from pathlib import Path
CODES={'TIMING','SCOPE','COUNTERS','NO_SOURCE','NO_OUTBOUND','CALLBACK','NO_STATS','INACTIVE'}
FIELDS=('delivery_span_ms','source_ms','rms_ppm','packets','bytes','max_callback_ms')

def reduced(raw):
    if type(raw) is not bytes or len(raw)>100:return None
    if raw in {s.encode('ascii') for s in CODES}:return 'UNKNOWN_'+raw.decode('ascii')
    if not re.fullmatch(rb'(0|[1-9][0-9]{0,6})( (0|[1-9][0-9]{0,6})){5}',raw):return None
    row=list(map(int,raw.split()))
    if (not 600<=row[0]<=1600 or not 350<=row[1]<=1850 or abs(row[1]-row[0])>281
        or row[2]>1_000_000 or row[3]>500 or row[4]>500_000 or row[5]>220 or (row[3]==0)!=(row[4]==0)):return None
    return ' '.join(f'{k}={v}' for k,v in zip(FIELDS,row))

def get_result(d,n,uid):
    if not (type(n) is int and 1<=n<=64 and d.name in ('a','b') and d.resolve()==d and
            d.parent.parent==Path('/tmp') and re.fullmatch('rhgui-[a-z0-9_]{8}',d.parent.name)):return None
    for p in (d,d.parent):
        st=p.lstat()
        if not stat.S_ISDIR(st.st_mode) or st.st_uid!=uid or st.st_mode&0o077:return None
    fd=os.open(d/f'publisher-{n}-result',os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,'rb') as f:
        st=os.fstat(f.fileno())
        if not stat.S_ISREG(st.st_mode) or st.st_nlink!=1 or st.st_uid!=uid or st.st_mode&0o077 or not 0<st.st_size<=100:return None
        return reduced(f.read(101))

def report(c,label,state):
    if (not state or state['end'] is None or not re.fullmatch('[A-Z0-9_]{1,80}',label) or c.name!='c'):return
    match=re.fullmatch(r'rtc-([0-9]{1,2})-result',state['file'].name)
    if not match or state['file'].parent!=c:return
    n=int(match[1]);deadline=time.monotonic()+.28
    rows={}
    while len(rows)<2 and time.monotonic()<deadline:
        for actor in ('a','b'):
            if actor in rows:continue
            try:
                value=get_result(c.parent/actor,n,os.geteuid())
                if value is not None:rows[actor]=value
            except OSError:pass
        if len(rows)<2:time.sleep(.012)
    for actor in ('a','b'):
        print('GPUI_OVERLAP_PUBLISHER_'+actor.upper()+' '+label+' '+rows.get(actor,'UNKNOWN_UNAVAILABLE'),flush=True)
