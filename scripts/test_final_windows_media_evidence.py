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
    def test_pre_child_failure_reports_fixed_phase_without_private_path(self):
        import contextlib, io
        from unittest.mock import patch
        output = io.StringIO()
        with tempfile.TemporaryDirectory() as d, contextlib.redirect_stdout(output), \
                patch.object(m,'windows_powershell_env',return_value={}):
            root = Path(d).resolve()
            result = m._run_contained_media(root,root,root/'private.exe',root/'s.exe',{},0,ordinary=True)
        self.assertTrue(all(r['status']=='failed' for r in result.values()))
        self.assertIn('RH_MEDIA_BLOCKED phase=inputs', output.getvalue())
        self.assertNotIn('private.exe', output.getvalue())

    def test_media_failure_reports_only_fixed_phases_and_known_role_codes(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d).resolve()
            out, err = root/'out', root/'err'
            out.write_bytes(b'COMPARTMENT_LOOPBACK_DATAGRAM_AND_STREAM_PASS\r\n'
                            b'RH_CONTAINER_FAILURE line=94\r\n'
                            b'RH_CONTAINER_EXIT role=server code=-1073741515\r\n'
                            b'RH_CONTAINER_EXIT role=sfu code=1\r\n'
                            b'RH_CONTAINER_EXIT role=private code=1\r\n'
                            b'RH_CONTAINER_EXIT role=sfu code=1 private\r\n'
                            b'EXACT_DESKTOP_ISOLATED_MEDIA_BLOCKED SFU_CONNECT\r\n'
                            b'EXACT_DESKTOP_ISOLATED_MEDIA_BLOCKED UNLISTED_VALUE\r\n'
                            b'RH_CONTAINER_FAILURE line=15 token=private\r\n'
                            b'EXACT_WINDOWS_MEDIA_ROLE_EVIDENCE [private]\r\n')
            err.write_bytes(b'error: C:/private/fixture.exe\n')
            facts = m.media_failure_facts(out, err)
            self.assertEqual(facts['markers'], ['COMPARTMENT_LOOPBACK_DATAGRAM_AND_STREAM_PASS',
                                                'RH_CONTAINER_FAILURE line=94',
                                                'RH_CONTAINER_EXIT role=server code=-1073741515',
                                                'RH_CONTAINER_EXIT role=sfu code=1',
                                                'EXACT_DESKTOP_ISOLATED_MEDIA_BLOCKED SFU_CONNECT'])
            self.assertEqual(facts['stderr_sha256'], hashlib.sha256(err.read_bytes()).hexdigest())
            self.assertNotIn('private', json.dumps(facts))

    def checked(self,row):
        return m.validate_evidence(row,'a'*64,'b'*64,'c'*64)
    def test_windows_powershell_child_uses_only_exact_system_module_path(self):
        base={'PSModulePath':'PowerShell7 modules','psmodulepath':'case variant','PATH':'system paths','SystemRoot':'C:/Windows','GITHUB_RUN_ID':'123','RELAYHUSH_BIND':'unwanted'}
        result=m.windows_powershell_env(base)
        self.assertEqual(result,{'PATH':'system paths','SystemRoot':'C:/Windows','GITHUB_RUN_ID':'123','RELAYHUSH_BIND':'unwanted','PSModulePath':r'C:\Windows\System32\WindowsPowerShell\v1.0\Modules'})
        with self.assertRaises(m.MediaEvidenceError):m.windows_powershell_env({'PATH':'system paths'})
        self.assertIn('PSModulePath',base)
    def test_host_accepts_known_json_numeric_representations_only(self):
        script=(Path(__file__).parent/'run_windows_contained_transport.ps1').read_text(encoding="utf-8")
        check=next(line for line in script.splitlines() if "throw 'Actual decoded duplex evidence failed'" in line)
        for t in ("[int]", "[long]", "[double]", "[decimal]"):
            self.assertIn("$e.decoded_audio_amplitude -isnot "+t, check)
        for boundary in ("::IsNaN(", "::IsInfinity(", "$e.opus_sent_packets -le 0",
                         "$e.opus_received_packets -le 0", "$e.decoded_audio_amplitude -le 40",
                         "$e.decoded_audio_amplitude -gt 65536"):
            self.assertIn(boundary, check)
        self.assertNotIn("[string]",check)

    def test_fraction_is_evidence_only_within_the_original_interval_and_with_two_positive_packet_counts(self):
        for literal in ("4000.125", "4.000125e3", "65536"):
            item=specimen()
            item["roles"][0]["decoded_audio_amplitude"]=json.loads(literal)
            self.checked(item)
        for literal in ('"4000.125"', "true", "null", "-5", "40.0", "65536.0001", "1e309"):
            with self.subTest(literal=literal):
                item=specimen()
                item["roles"][0]["decoded_audio_amplitude"]=json.loads(literal)
                with self.assertRaises(m.MediaEvidenceError):
                    self.checked(item)
        for key in ("opus_sent_packets","opus_received_packets"):
            item=specimen()
            item["roles"][1][key]=0
            with self.assertRaises(m.MediaEvidenceError):
                self.checked(item)

    def test_only_fresh_hosted_windows_may_start_its_existing_local_engine(self):
        src=(Path(__file__).parent/'run_windows_contained_transport.ps1').read_text(encoding="utf-8")
        self.assertIn("$env:GITHUB_RUN_ATTEMPT -ne '1'",src)
        self.assertIn("$env:GITHUB_EVENT_NAME -ne 'push'",src)
        self.assertIn("$env:RUNNER_ENVIRONMENT -ne 'github-hosted'",src)
        self.assertLess(src.index("Scope: fresh project-hosted Windows job required"),src.index("Start-Service -Name 'docker'"))
        self.assertIn("Get-Service -Name 'docker'",src)
        self.assertIn("npipe:////./pipe/docker_engine",src)
        self.assertIn("No Windows Docker engine",src)
        self.assertIn("--network none --isolation process --user ContainerUser",src)
        self.assertNotIn("Install-Package",src)
        self.assertNotIn("Restart-Service",src)

    def test_windows_serializer_uses_actual_boolean_literals_not_bare_words(self):
        script=(Path(__file__).parent/'run_windows_contained_transport.ps1').read_text(encoding="utf-8")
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
            out.write_text(json.dumps(row),encoding="utf-8")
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
