"""A source rehearsal is not authority to start the reserved build or publish evidence."""
import os,subprocess,sys,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
class OrdinarySourceEntry(unittest.TestCase):
    def test_only_ordinary_first_party_workspace_and_named_private_location(self):
        import rehearse_gpui_source_preflight as r
        with tempfile.TemporaryDirectory() as name:
            base=Path(name).resolve();source=base/'source';private=base/'private';source.mkdir();private.mkdir();sha='a'*40
            env=dict(GITHUB_REPOSITORY='paintdrip/relayhush',GITHUB_EVENT_NAME='pull_request',GITHUB_REF='refs/pull/5/merge',GITHUB_SHA=sha,GITHUB_WORKSPACE=str(source),RUNNER_TEMP=str(private))
            self.assertEqual(r.ordinary_base(source,sha,env),private/'gpui-ordinary-input')
            for key,wrong in [('GITHUB_REPOSITORY','other/work'),('GITHUB_SHA','b'*40),('GITHUB_EVENT_NAME','push'),('GITHUB_REF','refs/heads/media-native-final-20261228'),('GITHUB_WORKSPACE',str(private)),('RUNNER_TEMP',str(source))]:
                with self.subTest(key),self.assertRaises(ValueError):r.ordinary_base(source,sha,{**env,key:wrong})
            self.assertEqual(r.ordinary_base(source,sha,{**env,'GITHUB_EVENT_NAME':'workflow_dispatch','GITHUB_REF':'refs/heads/media-release-integration-20261228'}),private/'gpui-ordinary-input')
            (private/'gpui-ordinary-input').mkdir()
            with self.assertRaises(ValueError):r.ordinary_base(source,sha,env)
    def test_no_reserved_sdk_or_package_entry_and_real_full_source_recheck(self):
        wf=(ROOT/'.github/workflows/gpui-windows-prepared.yml').read_text(encoding='utf-8')
        helper=(ROOT/'scripts/rehearse_gpui_source_preflight.py').read_text(encoding='utf-8')
        self.assertIn('rehearse_gpui_source_preflight.py',wf)
        self.assertIn('final.stage_member_source(',helper)
        self.assertIn('paired.compare(',helper)
        for forbidden in ('builder.main(', 'final.main(', 'upload-artifact','subprocess.Popen','--await-review'):
            self.assertNotIn(forbidden,helper)
        self.assertIn('gpui-ordinary-input-source-only-inventory/complete-pair/prepared.json',wf)
        self.assertIn('check_gpui_member_source_route.py sources',wf)
        self.assertNotIn('cargo fetch --locked',wf)

    @unittest.skipIf(sys.platform=='win32','the real Windows route is tested in the ordinary workflow')
    def test_native_entry_refuses_this_non_windows_host_before_creating_a_stage(self):
        with tempfile.TemporaryDirectory() as name:
            temp=Path(name).resolve();sha='a'*40
            process=subprocess.run([sys.executable,'-B',str(ROOT/'scripts/rehearse_gpui_source_preflight.py'),'--source',str(ROOT),'--commit',sha],
                env={**os.environ,'RUNNER_TEMP':str(temp),'GITHUB_REPOSITORY':'paintdrip/relayhush','GITHUB_EVENT_NAME':'pull_request','GITHUB_REF':'refs/pull/5/merge','GITHUB_WORKSPACE':str(ROOT),'GITHUB_SHA':sha},capture_output=True,timeout=10)
            self.assertNotEqual(process.returncode,0);self.assertEqual(process.stderr.strip(),b'FAIL_GPUI_ORDINARY_BOUNDED_SOURCE_INPUT_REFUSED')
            self.assertEqual(list(temp.iterdir()),[])
