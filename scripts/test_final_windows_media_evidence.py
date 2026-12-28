import copy
import hashlib
from pathlib import Path
import tempfile
import unittest

import final_windows_media_evidence as m

def specimen():
    common={'actual_server_lease':True,'device_free':True,'local_ice_dtls':True,
            'opus_sent_packets':100,'opus_received_packets':110,'vp8_sent_packets':0,
            'vp8_received_packets':0,'decoded_audio_amplitude':4000.0,
            'decoded_changing_screen':False,'revoked_local_source_blocked':True,'remote_revoke_silent':False}
    return {'schema':1,'desktop_sha256':'a'*64,'server_sha256':'b'*64,'livekit_sha256':'c'*64,
            'image_manifest_sha256':m.IMAGE_MANIFEST,'image_config_sha256':m.IMAGE_CONFIG,'image_family':'server-full',
            'no_uplink':True,'unprivileged':True,'exact_loader_pass':True,
            'roles':[dict(common,role='a',vp8_sent_packets=12),
                     dict(common,role='b',vp8_received_packets=12,decoded_changing_screen=True,remote_revoke_silent=True)]}

class EvidenceTests(unittest.TestCase):
    def checked(self,row):
        return m.validate_evidence(row,'a'*64,'b'*64,'c'*64)
    def test_strict_schema_accepts_expected_shape(self):
        self.assertEqual(len(self.checked(specimen())),2)
    def test_missing_false_or_unexpected_results_are_rejected(self):
        for role,key,value in [(0,'opus_sent_packets',0),(1,'opus_received_packets',False),
            (1,'remote_revoke_silent',False),(1,'decoded_changing_screen',False),
            (0,'actual_server_lease',1),(0,'decoded_audio_amplitude',float('nan')),
            (1,'decoded_audio_amplitude',40),(1,'unexpected','never logged')]:
            row=specimen()
            row['roles'][role][key]=value
            with self.assertRaises(m.MediaEvidenceError):self.checked(row)
        for key,value in [('desktop_sha256','x'*64),('image_config_sha256','wrong'),
                          ('no_uplink',False),('exact_loader_pass',False),('roles',[])]:
            row=specimen();row[key]=value
            with self.assertRaises(m.MediaEvidenceError):self.checked(row)
    def test_held_binary_digest_and_size_bound(self):
        with tempfile.TemporaryDirectory() as d:
            f=Path(d).resolve()/'relayhush-desktop.exe';f.write_bytes(b'fictional-exe')
            pins={f.name:{'sha256':hashlib.sha256(f.read_bytes()).hexdigest(),'size':f.stat().st_size}}
            self.assertEqual(m.held_hash(pins,f),pins[f.name]['sha256'])
            f.write_bytes(b'fictional-exf')
            with self.assertRaises(m.MediaEvidenceError):m.held_hash(pins,f)
if __name__=='__main__':unittest.main()
