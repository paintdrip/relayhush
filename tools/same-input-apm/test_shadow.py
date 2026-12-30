import os,struct,unittest
from reader import CAP,ROW,reduce
class BoundedNativeComparison(unittest.TestCase):
 def rows(self,stock=8,rms=3,drop=None):
  data=bytearray(CAP*ROW.size)
  for n in range(1,11):
   if n==drop:continue
   ROW.pack_into(data,n*ROW.size,n,48000,1000+100*n,7,10,4800,440,4752,6,stock,2000,22,3600,rms,100,101,255,42,n)
  return data
 def test_only_calibrated_equal_input_mirror_qualifies_conditions(self):
  v=reduce(self.rows(),1000,2010);self.assertEqual((v['n'],v['valid_mirror'],v['actual'],v['linear'],v['zero_decay'],v['no_aec']),(10,1,6,2000,22,3600))
  self.assertEqual(reduce(self.rows(stock=186),1000,2010)['valid_mirror'],0)
  self.assertEqual(reduce(self.rows(rms=97),1000,2010)['valid_mirror'],0)
 def test_torn_missing_and_device_closed_qualify_nothing(self):
  self.assertIsNone(reduce(bytes(CAP*ROW.size),1000,2010));self.assertIsNone(reduce(self.rows(drop=4),1000,2010))
  self.assertIsNone(reduce(self.rows(),1400,1500))
 def test_one_inaccurate_window_is_not_hidden_by_its_median(self):
  raw=self.rows();r=list(ROW.unpack_from(raw,7*ROW.size));r[9]=355;ROW.pack_into(raw,7*ROW.size,*r)
  v=reduce(raw,1000,2010);self.assertEqual(v['stock'],8);self.assertEqual(v['valid_mirror'],0)
 def test_qualified_requires_numeric_baseline_for_the_observed_sender(self):
  from receipt import qualified
  cold=reduce(self.rows(),1000,2010);bad='GPUI_NATIVE_SAME_INPUT BASELINE a '+' '.join(str(k)+'='+str(t) for k,t in cold.items());self.assertFalse(qualified(bad))
  raw=self.rows(stock=6,rms=0)
  for n in range(1,11):
   row=list(ROW.unpack_from(raw,n*ROW.size));row[6]=0;ROW.pack_into(raw,n*ROW.size,*row)
  v=reduce(raw,1000,2010);line='GPUI_NATIVE_SAME_INPUT BASELINE a '+' '.join(str(k)+'='+str(t) for k,t in v.items())
  self.assertTrue(qualified(line));self.assertFalse(qualified(line.replace('valid_mirror=1','valid_mirror=0')));self.assertFalse(qualified(line.replace('BASELINE a','BASELINE b')));self.assertFalse(qualified(line+' missing=0'))
