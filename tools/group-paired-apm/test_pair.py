import os,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'group-apm-witness'))
import report as _base
sys.modules["pair_counts_core"]=_base
from pair_report import ROW, CAP, reduce_pair
class SameInput(unittest.TestCase):
    def make(self,change=lambda i,x:x):
        raw=bytearray(ROW.size*CAP)
        for i in range(1,56):
            rec=change(i,(i,48000,100*i,4200,6100,1410,2000,7,10,1,i))
            if rec is not None:ROW.pack_into(raw,(i%CAP)*ROW.size,*rec)
        return bytes(raw)
    def test_large_drop_only_after_filter(self):
        def dip(i,x):return (*x[:5],350,61,*x[7:]) if 32<=i<=41 else x
        data=reduce_pair(self.make(dip),3100,4100)
        self.assertEqual(data['flags'],7);self.assertEqual(data['in'][0],(10,4200,4200,4200,6100,6100,6100))
        self.assertEqual(data['out'][0],(10,350,350,350,61,61,61))
    def test_flag_change_unpaired_and_missing_refuse(self):
        for f in (lambda i,x: (*x[:7],3,*x[8:]) if i==35 else x,
                  lambda i,x: (*x[:9],0,x[-1]) if i==35 else x,
                  lambda i,x: (*x[:-1],0) if i==35 else x,
                  lambda i,x: None if i==35 else x):
            self.assertIsNone(reduce_pair(self.make(f),3100,4100))
