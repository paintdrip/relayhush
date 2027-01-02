"""One bounded, explicitly consumed X11 selection; never emit payload or stderr."""
import os
import select
import subprocess as sp
import time

READY=b'Waiting for one selection request.'


def transfer_once(value, consume, env, root, error, *, spawn=sp.Popen,
                  wait_readable=select.select, read=os.read, clock=time.monotonic):
    if not isinstance(value,str):
        raise error('FAIL_GPUI_FIXTURE_CLIPBOARD_BOUNDS')
    try:data=value.encode('utf-8')
    except UnicodeError:raise error('FAIL_GPUI_FIXTURE_CLIPBOARD_BOUNDS') from None
    if len(data)>4096:raise error('FAIL_GPUI_FIXTURE_CLIPBOARD_BOUNDS')
    try:
        cp=spawn(['xclip','-i','-selection','clipboard','-loops','1','-quiet'],
                 env=env,cwd=root,stdin=sp.PIPE,stdout=sp.DEVNULL,stderr=sp.PIPE)
    except OSError:
        raise error('FAIL_GPUI_FIXTURE_CLIPBOARD_START') from None
    try:
        cp.stdin.write(data);cp.stdin.close()
        # xclip 0.13 does not consume -loops 1 on TARGETS inquiries. Keep this
        # foreground owner until the *actual* selection content was transferred.
        deadline=clock()+4;ready=bytearray()
        while READY not in ready:
            remaining=deadline-clock()
            if remaining<=0 or len(ready)>4096 or not wait_readable([cp.stderr],[],[],remaining)[0]:
                raise error('FAIL_GPUI_FIXTURE_CLIPBOARD_OWNER_READY')
            chunk=read(cp.stderr.fileno(), min(4096,4097-len(ready)))
            if not chunk:raise error('FAIL_GPUI_FIXTURE_CLIPBOARD_OWNER_READY')
            ready.extend(chunk)
        if len(ready)>4096:raise error('FAIL_GPUI_FIXTURE_CLIPBOARD_OWNER_READY')
        consume()
        if cp.wait(timeout=5)!=0:raise error('FAIL_GPUI_FIXTURE_CLIPBOARD_TRANSFER')
    except (OSError,sp.TimeoutExpired):
        raise error('FAIL_GPUI_FIXTURE_CLIPBOARD_TRANSFER') from None
    finally:
        if cp.poll() is None:
            cp.terminate()
            try:cp.wait(timeout=3)
            except sp.TimeoutExpired:cp.kill();cp.wait()
        cp.stderr.close()
