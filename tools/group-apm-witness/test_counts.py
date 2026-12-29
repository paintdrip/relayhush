"""Small fixed-number tests; no device access or recorded media."""
import unittest
from report import ROW, CAP, reduce

def sample(change=None):
    rows = bytearray(CAP*ROW.size)
    for i in range(1,56):
        rec = (i,48000,100*i,707,1000,10,i)
        if change:
            rec = change(i,rec)
        if rec is not None:
            ROW.pack_into(rows,(i%CAP)*ROW.size,*rec)
    return bytes(rows)

class Counts(unittest.TestCase):
    def test_exact_contiguous_fixed_band_in_both_intervals(self):
        main,roll=reduce(sample(),3100,4100)
        self.assertEqual(main,(10,707,707,707,1000,1000,1000))
        self.assertEqual(roll,(14,707,707,707,1000,1000,1000))
    def test_discontinuous_format_or_torn_writer_never_assigned(self):
        invalid = (
            lambda i,r: None if i==35 else r,
            lambda i,r: (999,)+r[1:-1]+(999,) if i==35 else r,
            lambda i,r: (i,16000,*r[2:]) if i==35 else r,
            lambda i,r: (*r[:-1],0) if i==35 else r,
            lambda i,r: (i,r[1],r[2]+200,*r[3:]) if i==35 else r,
            lambda i,r: (i,48000,r[2],707,1000,9,i) if i==35 else r,
        )
        for f in invalid:
            with self.subTest(f=f):
                self.assertIsNone(reduce(sample(f),3100,4100))
        for raw,lo,hi in ((sample()[:-1],3100,4100),(sample(),1,5000),
                          (sample(),6300,7300),(sample(),3010.5,4010)):
            self.assertIsNone(reduce(raw,lo,hi))
    def test_quiet_band_is_measured_not_hidden(self):
        def dip(i,r):return (*r[:4],2,*r[5:]) if 35<=i<=39 else r
        main,_=reduce(sample(dip),3100,4100)
        self.assertEqual(main[4:],(2,2,1000))
