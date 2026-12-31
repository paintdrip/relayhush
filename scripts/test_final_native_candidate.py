import json
import tempfile
import unittest
from pathlib import Path
from final_native_candidate import *
from final_windows_owned_gui import markers as legacy_egui_markers

class TransferTimeBudget(unittest.TestCase):
    def test_keep_bounded_same_host_review_and_package_window(self):
        import final_native_candidate as f
        self.assertEqual(f.PRIVATE_WINDOW_MINUTES,169)
        reserves=[f.BUILD_AND_INITIAL_EVIDENCE_RESERVE_MINUTES,
                  f.REFERENCE_REVIEW_RESERVE_MINUTES,
                  f.REFERENCE_RECOLLECTION_RESERVE_MINUTES,
                  f.PACKAGE_STAGE_RESERVE_MINUTES,
                  f.FINAL_REVIEW_RESERVE_MINUTES]
        self.assertEqual(reserves,sorted(set(reserves),reverse=True))
        self.assertGreaterEqual(f.FINAL_REVIEW_RESERVE_MINUTES,22)
        workflow=(Path(__file__).resolve().parents[1]/'.github/workflows/native-media-final.yml').read_text(encoding='utf-8')
        self.assertIn('timeout-minutes: 180',workflow)

class FinalContractTests(unittest.TestCase):
    def test_invalid_projection_stops_before_upload_and_never_escapes_as_a_traceback(self):
        from unittest.mock import patch
        from contextlib import redirect_stdout
        from io import StringIO
        with tempfile.TemporaryDirectory() as d:
            root = Path(d).resolve()
            inventory = root/'inventory.json'
            inventory.write_text('{"checkout":"same","evidence":{"PRIVATE":null}}', encoding='ascii')
            output = StringIO()
            with patch.object(os, 'environ', {'GITHUB_RUN_ID':'1', 'GITHUB_RUN_ATTEMPT':'1',
                                             'GITHUB_OUTPUT':str(root/'uploaded')}), redirect_stdout(output):
                with self.assertRaisesRegex(FinalError, 'FINAL_PUBLIC_PROJECTION_FAILED'):
                    public_review_output(root, root, {'commit':'same'}, inventory, None)
            self.assertFalse((root/'uploaded').exists())
            self.assertNotIn('PRIVATE', output.getvalue())
            self.assertIn('private_reason_sha256', output.getvalue())

    def setUp(self):
        self.commit='1'*40
        self.env={'GITHUB_ACTIONS':'true','RUNNER_OS':'Windows','RUNNER_ENVIRONMENT':'github-hosted','GITHUB_REF':FINAL_REF,'GITHUB_EVENT_NAME':'push','GITHUB_RUN_ATTEMPT':'1','GITHUB_REPOSITORY':REPOSITORY,'GITHUB_SHA':self.commit,'GITHUB_RUN_ID':'123'}
        self.event={'ref':FINAL_REF,'before':'0'*40,'after':self.commit,'created':True,'deleted':False,'forced':False,'repository':{'full_name':REPOSITORY}}
    def test_exact_authorized_creation_only(self):
        validate_push_scope(self.env,self.event,self.commit,self.commit,'win32')
        for key,value in [('GITHUB_REF','refs/heads/main'),('GITHUB_REF','refs/heads/media-native-rights-final-20261230-r2'),('GITHUB_RUN_ATTEMPT','2'),('GITHUB_REPOSITORY','other/repo'),('GITHUB_SHA','2'*40),('RUNNER_ENVIRONMENT','self-hosted'),('GITHUB_EVENT_NAME','workflow_dispatch')]:
            with self.assertRaises(FinalError):validate_push_scope(dict(self.env,**{key:value}),self.event,self.commit,self.commit,'win32')
        for key,value in [('created',False),('forced',True),('deleted',True),('before','2'*40),('after','2'*40),('ref','refs/heads/main'),('repository',{'full_name':'other/repo'})]:
            with self.assertRaises(FinalError):validate_push_scope(self.env,dict(self.event,**{key:value}),self.commit,self.commit,'win32')
        with self.assertRaises(FinalError):validate_push_scope(self.env,self.event,self.commit,'2'*40,'win32')
        with self.assertRaises(FinalError):validate_push_scope(self.env,self.event,'2'*40,self.commit,'win32')
        with self.assertRaises(FinalError):validate_push_scope(self.env,self.event,self.commit,self.commit,'linux')
    def test_artifact_schema_requires_exact_product_features_and_fresh_same_bytes(self):
        with tempfile.TemporaryDirectory() as name:
            root=Path(name).resolve();desktop=root/'relayhush-desktop.exe';desktop.write_bytes(b'desktop')
            server=root/'relayhush-server.exe';server.write_bytes(b'server')
            def trace(role,path,features):
                return '\n'.join(map(json.dumps,[{'reason':'compiler-artifact','target':{'name':'relayhush-'+role,'kind':['bin']},'package_id':'path+file:///project/crates/'+role+'#relayhush-'+role+'@0.2.0','features':list(features),'executable':str(path),'fresh':False},{'reason':'build-finished','success':True}]))
            check_compiled_artifact(trace('desktop',desktop,FINAL_FEATURES),desktop,'desktop',FINAL_FEATURES)
            check_compiled_artifact(trace('server',server,FINAL_SERVER_FEATURES),server,'server',FINAL_SERVER_FEATURES)
            with self.assertRaises(FinalError):check_compiled_artifact(trace('server',server,set()),server,'server',FINAL_SERVER_FEATURES)
            for bad in [trace('desktop',desktop,{'voice','voice-vp8-only'}),trace('desktop',desktop,FINAL_FEATURES-{'isolated-media-evidence'}),trace('desktop',desktop,FINAL_FEATURES).replace('"fresh": false','"fresh": true'),trace('desktop',server,FINAL_FEATURES),trace('desktop',desktop,FINAL_FEATURES).replace('@0.2.0','@0.1.0'),trace('desktop',desktop,FINAL_FEATURES).replace('"success": true','"success": false')]:
                with self.assertRaises(FinalError):check_compiled_artifact(bad,desktop,'desktop',FINAL_FEATURES)
            pins=executable_records(desktop,server);desktop.write_bytes(b'changed')
            with self.assertRaises(FinalError):require_same_bytes(pins,desktop,server)
    def test_legacy_egui_markers_require_real_whole_lines_and_exact_adapter(self):
        exact = 'EXACT_STAGED_VOICE_HASH_AND_FEATURE_PASS'
        close = 'NATIVE_WINDOWS_VOICE_ENTRY_PAINT_INTERACTION_CLOSE_PASS (visual inspection required)'
        def output(adapter,feature=exact,finish=close):
            return '\r\n'.join([feature,*['OWN_WGC_GPU_BGRA_PASS dimensions=1002x705 colors=408']*4,'OWN_WGC_LANGUAGE_BODY_CHANGED pixels=360','OWN_WGC_SETTINGS_BODY_CHANGED pixels=1234','OWN_ENGLISH_PREFERENCE_AFTER_CLOSE_PASS','OWN_WGC_ENGLISH_RESTART_BODY_PASS diff_english=0 diff_russian=7111',adapter,finish,''])
        for name in ('Cpu','DiscreteGpu','IntegratedGpu','VirtualGpu','Other'):
            self.assertTrue(legacy_egui_markers(output('RELAYHUSH_RENDERER_DX12 '+name)))
        for text in [output('RELAYHUSH_RENDERER_DX12 Cpu').replace('OWN_WGC_', 'OWN_GDI_'),output(r'RELAYHUSH_RENDERER_DX12 Cpu\s'),output('RELAYHUSH_RENDERER_DX12 Unknown'),
                     output('prefix RELAYHUSH_RENDERER_DX12 Cpu'),output('RELAYHUSH_RENDERER_DX12 Cpu and something'),
                     output('RELAYHUSH_RENDERER_DX12 Cpu',feature='expected '+exact),
                     output('RELAYHUSH_RENDERER_DX12 Cpu',finish='did not get '+close),
                     output('RELAYHUSH_RENDERER_DX12 Cpu')+'RELAYHUSH_RENDERER_DX12 Other\n']:
            self.assertFalse(legacy_egui_markers(text))
    def test_complete_legacy_participant_stage_cannot_stand_for_frozen_gpui_source(self):
        with tempfile.TemporaryDirectory() as name:
            folder=Path(name).resolve();project=folder/'source';stage=folder/'stage';actual=stage/'source'
            project.mkdir();actual.mkdir(parents=True)
            for root in (project,actual):
                (root/'crates/media').mkdir(parents=True);(root/'crates/media/main.rs').write_text('source')
                (root/'Cargo.toml').write_text('manifest');(root/'Cargo.lock').write_text('lock')
            (project/'tools/participant-gain').mkdir(parents=True);(project/'tools/participant-gain/patch-manifest.json').write_text('{}')
            (actual/'crates/media/.relayhush-participant-gain').write_bytes(b'reviewed-pinned-remote-gain-v1\n')
            (stage/'original-archives').mkdir();rows=[]
            for n,v in [('libwebrtc','0.5.2'),('webrtc-sys','0.4.2')]:
                slug=n+'-'+v;crate=stage/'original-archives'/(slug+'.crate');crate.write_bytes(b'actual archive')
                dest=actual/'patched-upstream'/slug;dest.mkdir(parents=True);(dest/'Cargo.toml').write_text('upstream manifest')
                rows.append({'name':n,'version':v,'path':'patched-upstream/'+slug,'archive_path':'original-archives/'+slug+'.crate','archive_sha256':sha(crate),'patched_files':source_tree_hashes(dest)})
            source={'commit':'1'*40}
            prov={'schema':1,'source_commit':source['commit'],'source_manifest_hashes':{n:sha(project/n) for n in ('Cargo.toml','Cargo.lock')},'staged_manifest_hashes':{n:sha(actual/n) for n in ('Cargo.toml','Cargo.lock')},'patch_manifest_sha256':sha(project/'tools/participant-gain/patch-manifest.json'),'source_crates_inventory':source_tree_hashes(project/'crates'),'staged_crates_inventory':source_tree_hashes(actual/'crates'),'inherited_legal':[],'path_packages':rows}
            (stage/'stage-prov.json').write_text(json.dumps(prov))
            with self.assertRaises(FinalError):verify_staged_source(project,stage,source)
            (actual/'patched-upstream/webrtc-sys-0.4.2/Cargo.toml').write_text('changed')
            with self.assertRaises(FinalError):verify_staged_source(project,stage,source)
    def test_runtime_acceptance_default_partial_and_release_lock_fail_closed(self):
        with tempfile.TemporaryDirectory() as name:
            root=Path(name).resolve();a=root/'relayhush-desktop.exe';b=root/'relayhush-server.exe';a.write_bytes(b'a');b.write_bytes(b'b')
            pins=executable_records(a,b)
            record=runtime_acceptance(pins,{'private-server-auth-text':{'status':'passed','evidence':'auth smoke'},'actual-opus-audio-duplex':{'status':'candidate-sdk-only','evidence':'raw native loopback'}})
            self.assertEqual(record['status'],'partial-not-approved')
            self.assertEqual(record['executables'],pins)
            self.assertFalse(package_authorized(record,None))
            forged={'status':'actual-exact-candidate-passed','executables':pins,'checks':record['checks']}
            self.assertFalse(package_authorized(forged,None))
            all_checks={key:{'status':'passed','evidence':'exact proof'} for key in EXACT_RUNTIME_CHECKS}
            exact=runtime_acceptance(pins,all_checks)
            self.assertEqual(exact['status'],'actual-exact-candidate-passed')
            self.assertFalse(package_authorized(exact,None))
            independent={'status':'independently-reviewed-exact-candidate'}
            self.assertFalse(package_authorized(exact,independent))
            self.assertFalse(package_authorized(record,independent,independently_verified=True))
            self.assertTrue(package_authorized(exact,independent,independently_verified=True))
if __name__=='__main__':unittest.main()
