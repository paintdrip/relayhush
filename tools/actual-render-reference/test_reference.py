import os,struct,tempfile,unittest
from pathlib import Path
from report import ROW,CAP,reduce
class Reference(unittest.TestCase):
    def pair(self,sign=False,delay=3):
        file=bytearray(CAP*2*ROW.size)
        for i in range(1,11):
            n=(-1 if sign and i%2 else 1);ms=1000+i*100
            for lane,when,vals in [(0,ms,(6000,0,20,0,300,0,200,0)),(1,ms+delay,(72*n,0,4000,0,0,0,0,0))]:
                start=(lane*CAP+i%CAP)*ROW.size;ROW.pack_into(file,start,i,48000,when,7,10,1,*vals,i)
        return file
    def test_equal_bands_do_not_imply_equal_phase(self):
        same=reduce(self.pair(),1000,2010,400);flip=reduce(self.pair(True),1000,2010,400)
        for k in ('n','input_own','render_own','render_other','output_other','own_ppm'):
            self.assertEqual(same[k],flip[k])
        self.assertEqual((same['n'],same['input_own'],same['render_own'],same['output_other'],same['own_ppm']),(10,6000,72,200,12000))
        self.assertEqual((same['phase_ppm'],flip['phase_ppm']),(1000000,0));self.assertEqual(same['max_skew_ms'],3)
    def test_missing_unpaired_wrong_rate_seqlock_and_unrelated_role_are_unknown(self):
        b=self.pair()
        for bad in (b'',b[:-1],bytes(len(b)),self.pair(delay=50)):
            self.assertIsNone(reduce(bad,1000,2010,400))
        self.assertIsNone(reduce(b,1000,2010,900))
        for i in range(1,11):struct.pack_into('<I',b,(CAP+i)*ROW.size+ROW.size-4,0)
        self.assertIsNone(reduce(b,1000,2010,400))
    def test_no_aliasing_or_join_across_a_gap(self):
        for wrong in ('rate','flags','gap','same-time'):
            b=self.pair()
            if wrong in ('rate','flags','gap'):
                off=6*ROW.size
                if wrong=='rate':struct.pack_into('<I',b,off+4,44100)
                if wrong=='flags':struct.pack_into('<I',b,off+16,3)
                if wrong=='gap':struct.pack_into('<Q',b,off+8,1779)
            else:
                for i in range(1,11):struct.pack_into('<Q',b,(CAP+i)*ROW.size+8,1100)
            self.assertIsNone(reduce(b,1000,2010,400))
    def test_member_baseline_must_have_exact_two_band_metadata(self):
        from receipt import FIELDS,baseline
        v=reduce(self.pair(),1000,2010,400)
        line='GPUI_NATIVE_RENDER_REF BASELINE a '+' '.join(str(k)+'='+str(v[k]) for k in FIELDS)
        self.assertEqual(baseline(line),'a')
        for s in ('GPUI_NATIVE_RENDER_REF BASELINE a UNKNOWN',line.replace('flags=7','flags=1'),line.replace('input_own=6000','input_own=0'),line+' extra=1'):
            self.assertIsNone(baseline(s))
