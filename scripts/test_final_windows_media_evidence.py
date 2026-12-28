import json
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
    def test_windows_serializer_uses_actual_boolean_literals_not_bare_words(self):
        script=(Path(__file__).parent/'run_windows_contained_transport.ps1').read_text()
        row=next(l for l in script.splitlines() if '$summary=[ordered]@{' in l)
        for key in ('no_uplink','unprivileged','exact_loader_pass'):
            self.assertIn(key+'=$true;',row)

    def test_private_export_revalidates_held_three_file_hashes_and_rejects_stale_results(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d).resolve()
            pe=[root/n for n in ('relayhush-desktop.exe','relayhush-server.exe','livekit-server.exe')]
            row=specimen()
            for file,key in zip(pe,('desktop_sha256','server_sha256','livekit_sha256')):
                file.write_bytes(file.name.encode());row[key]=m.sha(file)
            out=root/'rh-actual-held-pe-role-evidence.json'
            out.write_text(json.dumps(row))
            self.assertEqual(len(m.validate_owned_lab_file(root,out,*pe)),2)
            pe[0].write_bytes(b'changed')
            with self.assertRaises(m.MediaEvidenceError):m.validate_owned_lab_file(root,out,*pe)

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
