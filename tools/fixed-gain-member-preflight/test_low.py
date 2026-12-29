"""No device. Can a -12 dB input or an almost inaudible receiver fool the gate?"""
from pathlib import Path
import math
import sys
import unittest

sys.path.insert(0,str(Path.cwd()/'scripts'))
from test_gui_speech_witness import VoicedEvidence
fixture_phrase = VoicedEvidence.phrase
del VoicedEvidence
from gui_speech_witness import match

class LowVoice(unittest.TestCase):
    def test_only_emitted_synthetic_bytes_are_attenuated_and_all_three_real_inputs_are_checked(self):
        import numpy as np
        import low
        for seed in (7,31,53):
            reference=fixture_phrase(seed)
            sent=low.quarter(reference)
            self.assertEqual(len(reference),len(sent))
            self.assertLessEqual(np.max(np.abs(np.frombuffer(reference,dtype='<i2').astype(float)*.25-np.frombuffer(sent,dtype='<i2'))),.5)
            pad=lambda x:bytes(120000)+x+bytes(96000)
            self.assertGreater(match(reference,pad(sent))['score'],.85)
            nominal=low.nominal(reference)
            self.assertGreater(nominal,100)
            measured=match(reference,pad(sent))['band_level']
            self.assertTrue(.20<=measured/nominal<=.31)
            rows={'a_input':measured,'b':.5*measured,'c':.3*measured}
            low.check_ratios(nominal,'A_BASELINE','a',{'b':True,'c':True},rows)
            for bad in (rows|{'a_input':nominal},rows|{'a_input':nominal*.12},rows|{'c':.19*measured},rows|{'b':float('nan')}):
                with self.assertRaises(ValueError):low.check_ratios(nominal,'A_BASELINE','a',{'b':True,'c':True},bad)
        for invalid in (b'',bytes(96000),bytes(100001),bytes(960000)):
            with self.assertRaises(ValueError):low.quarter(invalid)
    def test_genuine_local_40_percent_has_its_own_floor_only_on_the_right_listener_and_phase(self):
        import low
        rows={'c_input':250.,'a':24.,'b':60.}
        low.check_ratios(1000.,'C_A_HEARS_40_B_UNCHANGED','c',{'a':True,'b':True},rows)
        for stage,observed in [('C_BASELINE',rows),('C_A_HEARS_40_B_UNCHANGED',rows|{'a':19.}),
                               ('C_RESTORED_LOCALLY',rows|{'b':49.}),('UNRECOGNIZED',rows)]:
            with self.assertRaises(ValueError):low.check_ratios(1000.,stage,'c',{'a':True,'b':True},observed)
        for bad in (math.inf,0,-1):
            with self.assertRaises(ValueError):low.check_ratios(bad,'C_BASELINE','c',{'a':True,'b':True},rows)
