"""One fixed set of already-reading *private fixture* pipes. No microphone, output or app action.
Used to distinguish starting a reader late from missing the first utterance after Listen.
Only full original PCM enters the existing judge; no timestamp reconstruction, zero fill or retry.
"""
import threading
import time
from gui_capture_clock import DeliveryClock, BYTES_PER_SECOND, ROLES
import gui_speech_witness as speech
import run_two_peer_media_lab as lab
from run_sfu_loopback_lab import LabError, terminate_group

class ReadyClock(DeliveryClock):
    def __init__(self,roles,origin):
        super().__init__(origin);self.expected=frozenset(roles)
        if not self.expected or not self.expected<=ROLES:raise ValueError('unknown private reader')
        self.ready=threading.Event();self.ready_at=None
    def read(self,role,count,stamp):
        super().read(role,count,stamp)
        if (role in self.expected and not self.ready.is_set() and
                all(self.rows.get(r) and self.rows[r][2] is not None for r in self.expected)):
            self.ready_at=stamp;self.ready.set()

class ContinuousCapture:
    def __init__(self,root,envs,*,seconds,inputs):
        if type(seconds) is not int or not 8<=seconds<=10 or type(inputs) is not bool:raise ValueError('invalid duration or role set')
        speech.check_scope(root,envs)
        self.expected=frozenset(set(envs)|({r+'_input' for r in envs} if inputs else set()))
        self.clock=ReadyClock(self.expected,time.monotonic());self.raw=None;self.failed=False;self.seconds=seconds
        def run():
            owned=[]
            try:self.raw=lab.capture(root,envs,owned,seconds=seconds,include_fixture_inputs=inputs,delivery_clock=self.clock)
            except Exception:self.failed=True  # Never emit an endpoint, path or sample.
            finally:
                for proc in reversed(owned):
                    terminate_group(proc)
                    if proc.stdout is not None:proc.stdout.close()
        self.thread=threading.Thread(target=run,daemon=True);self.thread.start()
    def arm(self):
        if not self.clock.ready.wait(3.75) or self.failed or self.clock.ready_at is None:
            raise LabError('FAIL_PRIVATE_PREARM_NOT_ALREADY_READING')
        return self.clock.ready_at
    def finish(self):
        self.thread.join(self.seconds+6)
        if self.thread.is_alive() or self.failed or not isinstance(self.raw,dict) or set(self.raw)!=self.expected:
            raise LabError('FAIL_PRIVATE_PREARM_INCOMPLETE_READERS')
        for r,v in self.raw.items():
            if not isinstance(v,bytes) or len(v)!=self.seconds*BYTES_PER_SECOND or self.clock.summary(r,len(v)) is None:
                raise LabError('FAIL_PRIVATE_PREARM_INCOMPLETE_RECORDED_WINDOW')
        return self.raw
    def close(self):
        # Never kill a user process or unblock a real UI by faking a successful sample.
        self.thread.join(self.seconds+6)
        if self.thread.is_alive():raise LabError('FAIL_PRIVATE_PREARM_SHUTDOWN')
