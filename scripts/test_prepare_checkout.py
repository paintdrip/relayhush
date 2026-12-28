from pathlib import Path
import unittest
from unittest.mock import patch
from prepare_checkout import *
from verify_noffmpeg import check_args

class PreparationTests(unittest.TestCase):
    def test_exact_pinned_source(self):
        # Synthetic fixture: production verifies exact upstream SHA, but no upstream source is vendored.
        data=b'solutions = [{"url": "https://github.com/webrtc-sdk/webrtc.git@m150_release"}]\n'
        with patch('prepare_checkout.GCLIENT_SHA',sha(data)):
            pinned=pin_gclient(data)
        self.assertIn(WEBRTC_SHA.encode(),pinned)
        self.assertNotIn(b'@m150_release',pinned)
        self.assertTrue(pinned.endswith(b'target_os = ["win"]\n'))
        with self.assertRaises(ValueError):pin_gclient(data+b'changed')
    def test_args(self):check_args(gn_args())
if __name__=='__main__':unittest.main()
