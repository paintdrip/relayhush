"""Known file on exactly one private input, no call or app. Refuse unless loopback-only."""
import math, os, sys, tempfile
from pathlib import Path
def main():
    if len(sys.argv)!=3:raise ValueError('only the fixed runner invocation')
    harness=Path(sys.argv[1])
    if harness.name!='rh-private-clock-harness' or harness.resolve()!=harness:raise ValueError('owned harness required')
    sys.path.insert(0,str(harness/'scripts'))
    import run_two_peer_media_lab as lab,run_sfu_loopback_lab as sfu
    from gui_speech_witness import acquire,match,section_matches
    from gui_capture_clock import DeliveryClock
    from gui_speech_call import quiet
    from group_aligned_clock import align,RATE
    sfu.require_isolation(int(sys.argv[2]),'loopback')
    old=os.umask(0o077);procs=[]
    try:
        with tempfile.TemporaryDirectory(prefix='rhgui-',dir='/tmp') as td:
            root=Path(td)
            try:
                env={r:lab.start_pulse(root,r,procs,gui_names=True) for r in 'abc'}
                timer=DeliveryClock();ref,raw=acquire(root,env,procs,'a',delivery_clock=timer)
                duration=math.ceil(1.25+len(ref)/RATE+1.2)
                for k,v in sorted(raw.items()):
                    row=timer.summary(k,len(v))
                    if row is None:raise ValueError('incomplete known-file acquisition')
                    _,first,small,one,end,gap=row
                    z=(small-100,one-1000,end-(duration+3)*1000)
                    print(f'GPUI_CLOCK_CALIBRATION {k} first_ms={first} gap_ms={gap} origins_ms='+','.join(map(str,z)),flush=True)
                observed,_=align(raw,timer,duration)
                if (not all(quiet(v) for k,v in raw.items() if k!='a_input') or
                    match(ref,observed['a_input'])['score']<.83 or not all(v['hit'] for v in section_matches(ref,observed['a_input']))):
                    raise ValueError('known file source or negative controls not confirmed')
            finally:
                for p in reversed(procs):sfu.terminate_group(p)
    finally:os.umask(old)
    print('GPUI_CLOCK_CALIBRATION_CONFIRMED all six clocks; one fixed source and five silent controls',flush=True)
if __name__=='__main__':main()
