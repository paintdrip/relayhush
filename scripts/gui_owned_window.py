"""Configure only the verified native window on its owner's private display."""
import time


def configure_owned_window(command,window,pid,error,sleep=time.sleep):
    if not window or command('xdotool','getwindowpid',window)!=str(pid):
        raise error('FAIL_GUI_PRIVATE_WINDOW_OWNER')
    command('xdotool','windowmove','--sync',window,'0','0')
    command('xdotool','windowsize','--sync',window,'1180','760')
    command('xdotool','windowfocus','--sync',window)
    if command('xdotool','getwindowfocus')!=window:
        raise error('FAIL_GUI_PRIVATE_WINDOW_FOCUS')
    sleep(1)
