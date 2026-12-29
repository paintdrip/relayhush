import os,sys,unittest
from pathlib import Path
from unittest.mock import Mock
sys.path.insert(0,str(Path(os.environ['RH_GROUP_MEMBER'])/'scripts'))
from align import align,compare,ROLES,RATE,EXTRA
class Bounds(unittest.TestCase):
    def make(self,raw,starts,n):
        c=Mock()
        def val(role,count):
            x=starts[role]
            return (0,x+6,x+101,x+1000,x+(n+EXTRA)*1000,9) if count==len(raw[role]) else None
        c.summary.side_effect=val;return c
    def test_equal_duration_same_take_no_padding_and_bad_clocks_rejected(self):
        n=6;starts={k:0 for k in ROLES};starts['b_input']=1370
        data=bytes(i%251 for i in range((n+EXTRA)*RATE))
        raw=dict.fromkeys(ROLES,data);c=self.make(raw,starts,n);v,_=align(raw,c,n)
        self.assertEqual(len(v['a']),n*RATE);self.assertEqual(v['a'],data[1370*96:1370*96+n*RATE]);self.assertEqual(v['b_input'],data[:n*RATE])
        for bad in [(0,2,100,1000,9000,520),(0,2,100,1741,9000,12),(0,2,5000,6000,13000,12)]:
            c=Mock();c.summary.return_value=bad
            with self.assertRaises(ValueError):align(raw,c,n)
    def test_late_virtual_input_not_late_communication_and_true_leak_or_latency_still_fails(self):
        import math
        from test_gui_speech_witness import VoicedEvidence
        from run_sfu_loopback_lab import LabError
        parts=[VoicedEvidence.phrase(seed) for seed in (3,11,63)];m=min(len(v) for v in parts)//2*2
        ref=b"".join(v[:m] for v in parts);n=math.ceil(1.25+len(ref)/RATE+1.2)
        starts=dict.fromkeys(ROLES,0);starts['b_input']=1370
        def data(offset):
            a=bytearray((n+EXTRA)*RATE);i=offset*96;a[i:i+len(ref)]=ref;return bytes(a)
        yes={'a':True,'c':False};raw={k:bytes((n+EXTRA)*RATE) for k in ROLES};raw['b_input']=data(1250);raw['a']=data(1370+1250+90)
        c=self.make(raw,starts,n);self.assertIn('a',compare(ref,raw,c,'b',yes,report=False))
        for bad in [raw|{'a':data(1370+1250+720)},raw|{'a':raw['c']},raw|{'c':data(0)}]:
            with self.assertRaises(LabError):compare(ref,bad,self.make(bad,starts,n),'b',yes,report=False)
