"""One fixed synthetic source, separate silence controls, no application/device/network uplink."""
import os,sys,tempfile
from pathlib import Path
def main():
    if len(sys.argv)!=3:raise ValueError('fixed runner only')
    p=Path(sys.argv[1])
    if p.name!='rh-resident-window' or p.resolve()!=p:raise ValueError('owned harness required')
    sys.path.insert(0,str(p/'scripts'))
    import run_two_peer_media_lab as lab,run_sfu_loopback_lab as sfu
    from gui_speech_witness import acquire
    from gui_capture_clock import DeliveryClock
    from bounded_window import PrivateWindow,judge
    sfu.require_isolation(int(sys.argv[2]),'loopback')
    old=os.umask(0o077);procs=[]
    try:
        with tempfile.TemporaryDirectory(prefix='rhgui-',dir='/tmp') as td:
            root=Path(td)
            try:
                env={r:lab.start_pulse(root,r,procs,gui_names=True) for r in 'abc'}
                with PrivateWindow(root,env) as observer:
                    t=DeliveryClock();ref,raw=acquire(root,env,procs,'a',delivery_clock=t)
                    result=judge(ref,raw,t,'a',{'b':False,'c':False},observer)
                    if set(result)!=set(result.original) or len(result)!=3:raise ValueError('missing known source')
            finally:
                for proc in reversed(procs):sfu.terminate_group(proc)
    finally:os.umask(old)
    print('GPUI_RESIDENT_CALIBRATION first and last thirds, entire source, five observed silent controls, original cold path',flush=True)
if __name__=='__main__':main()
