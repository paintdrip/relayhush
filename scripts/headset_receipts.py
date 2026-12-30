"""Consume only exact short APM-state lines of owned synthetic member processes."""
import re

STATE=re.compile(rb'RELAYHUSH_HEADSET_FIXED_PROCESSING flags=(0|[1-9]|[12][0-9]|3[01])\r?')

class ReceiptReader:
    def __init__(self):
        self.tail=b''
        self.overlong=False
        self.count=0

    def feed(self,data):
        lines=data.split(b'\n')
        out=[]
        for i,line in enumerate(lines):
            if self.overlong:
                if i<len(lines)-1:self.overlong=False
                continue
            if len(self.tail)+len(line)>96:
                self.tail=b''
                if i==len(lines)-1:self.overlong=True
                continue
            self.tail+=line
            if i==len(lines)-1:break
            hit=STATE.fullmatch(self.tail)
            if hit and self.count<64:
                self.count+=1
                out.append(int(hit.group(1)))
            self.tail=b''
        return out

def report_private_children(children):
    # All callers set this path only for their own isolated process. Never emit
    # raw stderr, paths, role identity, key or SDP. Cap input and output.
    for index,child in enumerate(children[:12]):
        path=getattr(child,'rh_private_log',None)
        if path is None:continue
        try:
            if not path.is_file() or path.is_symlink():continue
            with path.open('rb') as f:data=f.read(262144)
        except OSError:continue
        for flag in ReceiptReader().feed(data):
            print(f'GPUI_NATIVE_HEADSET_FIXED_CHILD slot={index} flags={flag}',flush=True)
