"""Pure source/scope/receipt fixtures only; never execute real PEs or network."""
import copy
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch
import v021_runtime_adapter as v

H='a'*40;TREE='b'*40;D='c'*64;RUN='12345'

def scope():return {'schema':1,'status':v.SCOPE,'product':v.product_pin(),'hs':v.hs_pin(),'harness':{'commit':H,'tree':TREE,'workflow_sha256':D},'run_id':RUN,'ref':v.REF,'release_clearance':False}
def scope_bytes(doc):return json.dumps(doc,sort_keys=True).encode()
def event():return {'ref':v.REF,'before':'0'*40,'after':H,'created':True,'deleted':False,'forced':False,'repository':{'id':v.REPO_ID,'full_name':v.REPO,'private':False,'owner':{'id':v.OWNER_ID,'login':v.OWNER}},'sender':{'id':v.OWNER_ID,'login':v.OWNER}}
def env():return {'GITHUB_ACTIONS':'true','RUNNER_OS':'Windows','RUNNER_ENVIRONMENT':'github-hosted','ImageOS':'win22','GITHUB_REPOSITORY':v.REPO,'GITHUB_REPOSITORY_ID':str(v.REPO_ID),'GITHUB_REPOSITORY_OWNER':v.OWNER,'GITHUB_REPOSITORY_OWNER_ID':str(v.OWNER_ID),'GITHUB_ACTOR':v.OWNER,'GITHUB_TRIGGERING_ACTOR':v.OWNER,'GITHUB_ACTOR_ID':str(v.OWNER_ID),'GITHUB_REF':v.REF,'GITHUB_EVENT_NAME':'push','GITHUB_RUN_ATTEMPT':'1','GITHUB_SHA':H,'GITHUB_WORKFLOW_SHA':H,'GITHUB_WORKFLOW_REF':v.REPO+'/'+v.WORKFLOW+'@'+v.REF,'GITHUB_RUN_ID':RUN}
def row(ok=True):return {'status':'passed' if ok else 'failed','evidence':'inert fixture check row'}

class RuntimeTests(unittest.TestCase):
    def test_owner_scope_exact_product_hs_and_distinct_harness(self):
        doc=scope();raw=scope_bytes(doc);self.assertEqual(v.load_scope(raw,v.sha_bytes(raw)),doc)
        for mutate in (lambda x:x.update(release_clearance=True),lambda x:x.update(ref=v.final.FINAL_REF),lambda x:x['product'].update(commit=v.P_PARENT),lambda x:x['hs'].update(commit=v.P),lambda x:x['harness'].update(commit=v.HS),lambda x:x['harness'].update(commit=v.HLINK),lambda x:x.update(gate_token='approved')):
            bad=copy.deepcopy(doc);mutate(bad);body=scope_bytes(bad)
            with self.assertRaises(v.RuntimeScopeError):v.load_scope(body,v.sha_bytes(body))
        with self.assertRaises(v.RuntimeScopeError):v.load_scope(raw,'0'*64)

    def test_distinct_first_created_owner_host_no_historical_or_link_ref(self):
        v.check_event(scope(),env(),event(),'win32','AMD64',20348)
        for key,bad in [('GITHUB_REF',v.final.FINAL_REF),('GITHUB_REF','refs/heads/reserved/v021-private-link-fcde0dd-r1'),('GITHUB_RUN_ATTEMPT','2'),('GITHUB_SHA',v.P),('GH_TOKEN','inert fixture'),('ACTIONS_ID_TOKEN_REQUEST_URL','inert fixture'),('GITHUB_ACTOR_ID','0')]:
            with self.assertRaises(v.RuntimeScopeError):v.check_event(scope(),{**env(),key:bad},event(),'win32','AMD64',20348)
        for key,bad in [('before',v.P),('created',False),('after','f'*40),('forced',True),('deleted',True)]:
            with self.assertRaises(v.RuntimeScopeError):v.check_event(scope(),env(),{**event(),key:bad},'win32','AMD64',20348)
        with self.assertRaises(v.RuntimeScopeError):v.check_event(scope(),env(),event(),'linux','x86_64',20348)

    def test_old_link_only_and_prior_run_receipt_refused(self):
        checks={'source_pair':True,'desktop_link_screen':True,'server_static_crt_screen':True,'link_inputs':True,'split_trace_source_union':True,'shader_binding':True,'application_execution':False,'runtime':False,'rights_clearance':False,'package':False,'distribution':False}
        pins={'desktop':{'size':10,'sha256':D},'server':{'size':11,'sha256':'d'*64}};stage={'provenance':'fixture'}
        link={'schema':1,'status':v.LINK_STATUS,'product':v.product_pin(),'hs':v.hs_pin(),'harness':scope()['harness'],'run_id':RUN,'ref':v.REF,'stage':stage,'files':pins,'checks':checks,'release_clearance':False}
        v.check_link_receipt(link,scope(),pins,stage)
        for mutate in (lambda x:x.update(status='private_exact_link_and_inspection_only'),lambda x:x.update(run_id='9876'),lambda x:x.update(ref='refs/heads/reserved/v021-private-link-fcde0dd-r1'),lambda x:x['files'].update(desktop={'size':10,'sha256':'0'*64}),lambda x:x['checks'].update(application_execution=True),lambda x:x.update(release_clearance=True)):
            bad=copy.deepcopy(link);mutate(bad)
            with self.assertRaises(v.RuntimeScopeError):v.check_link_receipt(bad,scope(),pins,stage)

    def test_exact_selfcheck_refuses_old_version_and_ambiguous_marker(self):
        text='\n'.join(['Relayhush 0.2.1 | native voice compiled: true | OS: windows | no devices accessed','Screen policy: software VP8 <=720p30 requested; not proof of an FFmpeg-free SDK.','Subscriber-local voice/stream gain compiled: true','Headset-only native policy compiled: true','Headset fixed input gain policy compiled: true','GPUI workbench compiled: true','Windows GPUI D3D11 renderer selected: true','Windows native DX12 renderer compiled: false','isolated media evidence compiled: true'])
        v.self_check(text);v.builder.check_final_self_check(text.replace('0.2.1','0.2.0'))
        for bad in (text.replace('0.2.1','0.2.0'),text+'\nGPUI workbench compiled: false',text.replace('Windows GPUI D3D11 renderer selected: true','Windows GPUI D3D11 renderer selected: false')):
            with self.assertRaises(v.builder.BuildError):v.self_check(bad)
        with self.assertRaises(v.builder.BuildError):v.builder.check_final_self_check(text)

    def test_actual_attachment_marker_sequence(self):
        markers=list(v.ATTACHMENT_MARKERS);self.assertTrue(v.attachment_check('\n'.join(markers)))
        for row in (markers[1:],markers[:-1],markers+[markers[-1]],markers[:3]+markers[4:]):self.assertFalse(v.attachment_check('\n'.join(row)))

    def test_pe_header_fixture_only_exact_x64_and_no_app_execution(self):
        with tempfile.TemporaryDirectory() as name:
            p=Path(name).resolve()/'fixture.exe';data=bytearray(128);data[:2]=b'MZ';data[60:64]=(64).to_bytes(4,'little');data[64:70]=b'PE\x00\x00\x64\x86';p.write_bytes(data);v.pe_x64(p)
            data[68:70]=b'\x4c\x01';p.write_bytes(data)
            with self.assertRaises(v.RuntimeScopeError):v.pe_x64(p)

    def test_unadmitted_cannot_reach_any_real_worker(self):
        with patch.object(v.final,'_auth_text_smoke',side_effect=AssertionError('unexpected binary')),patch.object(v.media,'_run_contained_media_worker',side_effect=AssertionError('unexpected media')),patch.object(v.final,'_run_private_gui',side_effect=AssertionError('unexpected GUI')):
            with self.assertRaises(v.RuntimeScopeError):v.run(None)

    def test_historical_exact_media_wrapper_cannot_use_new_ref(self):
        with patch.dict('os.environ',env(),clear=True),patch.object(v.media.sys,'platform','win32'),patch.object(v.media,'_run_contained_media_worker') as worker:
            result=v.media.run_exact_contained_media(None,None,None,None,{},100)
            worker.assert_not_called();self.assertEqual(set(result),set(v.media.RUNTIME_KEYS));self.assertTrue(all(x['status']=='failed' for x in result.values()))

    def test_exact_five_check_rows_only(self):
        checks={key:row() for key in v.CHECKS};self.assertTrue(v.exact_checks(checks))
        for key in v.CHECKS:
            self.assertFalse(v.exact_checks({k:x for k,x in checks.items() if k!=key}))
            self.assertFalse(v.exact_checks({**checks,key:row(False)}))
        self.assertFalse(v.exact_checks({**checks,'approval_token':row()}))

    def test_synthetic_dispatch_calls_real_worker_interfaces_and_preserves_partial_failure(self):
        # Pure call assertions, no actual runtime or proof. Scope and bytes are
        # deliberately patched only in this test, never in the real entry.
        with tempfile.TemporaryDirectory() as name:
            root=Path(name).resolve();(root/'evidence').mkdir();raw=scope_bytes(scope())
            a=v.Admission(raw,v.sha_bytes(raw),root/'h',root/'p',root/'w',root,{'size':5,'sha256':D},time.monotonic()+1200)
            desktop=root/'relayhush-desktop.exe';server=root/'relayhush-server.exe';pins={desktop.name:{'size':10,'sha256':D},server.name:{'size':11,'sha256':'d'*64}}
            with patch.object(v,'verify_held',return_value=(desktop,server,pins)),patch.object(v.final,'_auth_text_smoke',return_value=row()),patch.object(v.media,'_run_contained_media_worker',return_value={k:row(False) for k in v.media.RUNTIME_KEYS}),patch.object(v.final,'_run_private_gui') as gui:
                with self.assertRaises(v.RuntimeScopeError):v.run(a)
                gui.assert_not_called();value=json.loads((root/'evidence/package_runtime_acceptance.json').read_text());self.assertEqual(value['status'],'partial-not-approved');self.assertEqual(set(value['checks']),{'private-server-auth-text',*v.media.RUNTIME_KEYS});self.assertFalse((root/'evidence/v021-runtime-only-receipt.json').exists())

    def test_synthetic_success_dispatch_exact_all_five_and_receipt(self):
        with tempfile.TemporaryDirectory() as name:
            root=Path(name).resolve();(root/'evidence').mkdir();raw=scope_bytes(scope());a=v.Admission(raw,v.sha_bytes(raw),root/'h',root/'p',root/'w',root,{'size':5,'sha256':D},time.monotonic()+1200)
            desktop=root/'relayhush-desktop.exe';server=root/'relayhush-server.exe';pins={desktop.name:{'size':10,'sha256':D},server.name:{'size':11,'sha256':'d'*64}}
            def auth(*args,self_check_receipt):self_check_receipt.write_bytes(b'inert fixture only');return row()
            with patch.object(v,'verify_held',return_value=(desktop,server,pins)),patch.object(v,'verify_admission',return_value=scope()),patch.object(v.final,'_auth_text_smoke',side_effect=auth) as at,patch.object(v.media,'_run_contained_media_worker',return_value={k:row() for k in v.media.RUNTIME_KEYS}) as mt,patch.object(v.final,'_run_private_gui',return_value=row()) as gt:
                value=v.run(a);self.assertIs(value['release_clearance'],False)
                at.assert_called_once_with(desktop,server,root,pins,v.self_check,self_check_receipt=root/'evidence/desktop_self_check.stdout')
                mt.assert_called_once_with(a.source,root,desktop,server,pins,a.end,ordinary=False)
                gt.assert_called_once_with(a.source,root,desktop,server,pins,a.end,attachment_check=v.attachment_check)
                actual=json.loads((root/'evidence/package_runtime_acceptance.json').read_text());self.assertEqual(set(actual['checks']),v.CHECKS);self.assertEqual(actual['status'],'actual-exact-candidate-passed')
                self.assertEqual(value['runtime_record'],v.record(root/'evidence/package_runtime_acceptance.json'))
                with self.assertRaises(v.RuntimeScopeError):v.run(a) # never overwrite

if __name__=='__main__':unittest.main()
