"""Numerical policy decisions for invented synthetic room components only."""
import unittest
from protocol import clean_source, retained, echo_safe, candidate

def sample(score=.93, level=70, parts=(True,True,True), foil=.24, hit=True):
    return {'score':score,'band_level':level,'hit':hit,'foil':foil,'thirds':parts}

class Contract(unittest.TestCase):
    def test_bad_input_never_rescued(self):
        self.assertFalse(clean_source(sample(.829)))
        self.assertFalse(clean_source(sample(hit=False)))
        self.assertTrue(clean_source(sample(.83)))
    def test_missed_part_and_tiny_sound_are_not_recovery(self):
        self.assertFalse(retained(sample(parts=(True,False,True)), sample(), floor=.20))
        self.assertFalse(retained(sample(level=13), sample(level=90), floor=.20))
        self.assertTrue(retained(sample(level=18), sample(level=90), floor=.20))
    def test_true_echo_separate_from_near_speech(self):
        self.assertTrue(echo_safe(.00115,.00115))
        self.assertFalse(echo_safe(.033,.00115))
        self.assertFalse(echo_safe(1.23,.00115))
    def test_missing_qualified_or_echo_condition_not_green(self):
        self.assertFalse(candidate({'clean':True},{'clean','overlap','far_only'}))
        self.assertFalse(candidate({'clean':True,'far_only':False},{'clean','far_only'}))
        self.assertTrue(candidate({'clean':True,'far_only':True},{'clean','far_only'}))
if __name__=='__main__':unittest.main()
