"""Consume only one exact eight-character numeric format from an owned test process. Never buffer arbitrary log lines."""
class Numeric:
    marker=b'RH_MIC_EPOCH '
    def __init__(self,role,emit=print):
        if role not in ('a','b','c'):raise ValueError('only owned fixture roles')
        self.role=role;self.emit=emit;self.pos=0;self.fields=[];self.emitted=0
    def feed(self,data):
        for ch in data:
            if ch==10:
                if self.pos==len(self.marker)+8 and self.emitted<48:
                    f=bytes(self.fields)
                    if len(f)==8 and f[:4].isdigit() and f[4:5]==b' ' and f[5:6] in (b'0',b'1') and f[6:7]==b' ' and f[7:] in (b'0',b'1'):
                        n=int(f[:4]);a=int(f[5:6]);ok=int(f[7:])
                        if not a or n>=20:
                            self.emit(f'GPUI_EPOCH_COUNT role={self.role} closed_callbacks={n} attempted={a} ok={ok}',flush=True);self.emitted+=1
                self.pos=0;self.fields.clear()
            elif self.pos<0:continue
            elif self.pos<len(self.marker):
                if ch==self.marker[self.pos]:self.pos+=1
                else:self.pos=-1
            elif self.pos<len(self.marker)+8 and ch in b'0123456789 ':
                self.fields.append(ch);self.pos+=1
            else:self.pos=-1;self.fields.clear()
