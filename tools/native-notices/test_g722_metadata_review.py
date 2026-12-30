import unittest, hashlib
from unittest.mock import patch
import g722_metadata_review as review

class SourceClassificationTests(unittest.TestCase):
    def test_exact_member_symbol_source_relationship_and_negatives(self):
        # Synthetic source fixture only; production pins remain unchanged.
        keys=list(review.EXACT);sources={k[2]:review.EXACT[k] for k in keys};sources[review.HEADER]=b'extern const char kG722CodecName[];';pins={p:hashlib.sha256(data).hexdigest() for p,data in sources.items()}
        with patch.object(review,'SOURCE_SHA',pins):
            for k in keys:self.assertIn('metadata only',review.classify(*k,sources,review.WEBRTC_REV))
            a,b=keys
            for key in [(a[0],b[1],a[2]),(b[0],a[1],a[2]),(a[0],a[1],b[2]),('g722_encode.obj',a[1],a[2]),(a[0],a[1]+'extra',a[2])]:
                with self.assertRaises(ValueError):review.classify(*key,sources,review.WEBRTC_REV)
            with self.assertRaises(ValueError):review.classify(*a,{**sources,a[2]:sources[a[2]]+b' extra'},review.WEBRTC_REV)
            with self.assertRaises(ValueError):review.classify(*a,sources,'different-revision')
