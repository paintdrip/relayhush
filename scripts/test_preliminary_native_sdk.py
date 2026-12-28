import tempfile,json,unittest
from pathlib import Path
from preliminary_native_sdk import *

class PreliminaryTests(unittest.TestCase):
    def test_exact_fresh_preliminary_scope_never_final_or_old_ref(self):
        sha='1'*40
        env={'GITHUB_ACTIONS':'true','RUNNER_OS':'Windows','RUNNER_ENVIRONMENT':'github-hosted','GITHUB_REPOSITORY':REPO,'GITHUB_REF':REF,'GITHUB_EVENT_NAME':'push','GITHUB_RUN_ATTEMPT':'1','GITHUB_ACTOR':'paintdrip','GITHUB_SHA':sha,'GITHUB_RUN_ID':'123'}
        event={'ref':REF,'before':'0'*40,'after':sha,'created':True,'forced':False,'deleted':False,'repository':{'full_name':REPO}}
        check_scope(env,event,sha,sha,'win32')
        for change in ({'GITHUB_REF':builder.FINAL_REF},{'GITHUB_RUN_ATTEMPT':'2'},{'GITHUB_ACTOR':'other'},{'GITHUB_SHA':'2'*40},{'RUNNER_ENVIRONMENT':'self-hosted'}):
            with self.assertRaises(PreliminaryError):check_scope(dict(env,**change),event,sha,sha,'win32')
        with self.assertRaises(PreliminaryError):check_scope(env,dict(event,created=False),sha,sha,'win32')
        with self.assertRaises(PreliminaryError):check_scope(env,event,'2'*40,sha,'win32')
    def test_only_metadata_no_binary_body_or_final_runtime_claim(self):
        with tempfile.TemporaryDirectory() as name:
            folder=Path(name).resolve();root=folder/'build';root.mkdir();(root/'evidence').mkdir();sdk=root/'custom-sdk';(sdk/'lib').mkdir(parents=True)
            data=b'PRIVATE_SDK_BINARY_CONTENT';(sdk/'lib/webrtc.lib').write_bytes(data);(sdk/'LICENSE.md').write_text('# webrtc\n# opus\n# libvpx\n')
            review=folder/'review';review.mkdir();inventory=review/'candidate-inventory.json'
            source={'repository':REPO,'ref':REF,'commit':'1'*40,'tree':'2'*40,'run_id':'123','attempt':'1'}
            inventory.write_text(json.dumps({'checkout':source['commit'],'hard_blockers':['private path C:/secret/path missing final PE'],'native_notices':[],'actual_graphs':{},'evidence':{}}))
            summary=evidence_summary(root,source,inventory,True);raw=typed.json_bytes(summary)
            self.assertNotIn(data,raw);self.assertNotIn(b'C:/secret',raw)
            self.assertEqual(summary['status'],'preliminary-sdk-diagnostic-not-final-not-approved')
            self.assertEqual(summary['runtime_scope'],'not-run-no-rust-exe-no-rtc-no-device-no-legal-approval')
            self.assertEqual(summary['compiled_native_archive_screen'],'passed')
            self.assertEqual(summary['sdk_archive']['sha256'],typed.sha_bytes(data))
            import contextlib,io
            log=io.StringIO()
            with contextlib.redirect_stdout(log):emit_factual_log(summary,typed.sha_bytes(raw))
            self.assertIn('PRELIMINARY_SOURCE_FACTS ',log.getvalue())
            self.assertNotIn(data.decode(),log.getvalue())
            self.assertNotIn('C:/secret',log.getvalue())
            (sdk/'LICENSE.md').write_text('# webrtc\n# opus\n# libvpx\n# g722\n')
            with self.assertRaises(PreliminaryError):evidence_summary(root,source,inventory,True)
            self.assertEqual(evidence_summary(root,source,inventory,False)['compiled_native_archive_screen'],'blocked')
if __name__=='__main__':unittest.main()
