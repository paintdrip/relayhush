import os
import sys
import unittest
from gui_endpoint_trace import summarize, numeric_volume, safe_label, permit_private
def endpoint(name, index=2, volume=65536, state="RUNNING"):
    return {"name":name,"index":index,"state":state,"mute":False,"volume":{"mono":{"value":volume}}}
def stream(which,pid,idx=2,gain=65536):
    return {which:idx,"properties":{"application.process.id":str(pid),"application.name":"must stay private"},
            "mute":False,"corked":False,"volume":{"mono":{"value":gain}}}
class OwnedEndpointTrace(unittest.TestCase):
    def test_exact_owned_app_and_device_not_a_different_client_or_its_output(self):
        own=344;data={"sources":[endpoint("mic"),endpoint("alt",5,7777)],
          "sinks":[endpoint("out",3)],"source-outputs":[stream("source",own,gain=44000),stream("source",own,5,2222),stream("source",999,gain=99)],
          "sink-inputs":[stream("sink",own,3),stream("sink",999,3,gain=3000)]}
        value=summarize(data,own)
        self.assertEqual(value["mic_pa"],65536);self.assertEqual(value["mic_stream_pa"],44000)
        self.assertEqual((value["mic_count"],value["out_count"],value["out_corked"]),(1,1,0))
        data["source-outputs"].append(stream("source",own,gain=11111))
        self.assertEqual(summarize(data,own)["mic_stream_pa"],-1)
        self.assertEqual(summarize(data,own)["mic_count"],2)
        data["sink-inputs"].clear();r=summarize(data,own);self.assertEqual(r["out_count"],0);self.assertEqual(r["out_corked"],-1)
    def test_bad_numeric_shapes_and_ambiguous_endpoint_are_not_fabricated_zero(self):
        for v in [True,-1,99999999,"42"]:self.assertEqual(numeric_volume(endpoint("mic",volume=v)),-1)
        self.assertEqual(numeric_volume({"volume":{"l":{"value":65536},"r":{"value":44000}}}),-1)
        with self.assertRaises((ValueError,TypeError)):summarize({"sources":[endpoint("mic"),endpoint("mic")],"sinks":[]},3)
    def test_log_labels_and_host_are_fenced(self):
        self.assertTrue(safe_label("REPEAT_2_B_LISTEN_NO_MIC"))
        for s in ["https://private","my name", "x"*100]:self.assertFalse(safe_label(s))
        with self.assertRaises(Exception):permit_private(os.stat("/proc/self/ns/net").st_ino if sys.platform=="linux" else 0)
