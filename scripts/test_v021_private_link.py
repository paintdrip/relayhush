"""Pure negative controls; no hosted scope is executed by these fixtures."""
import ast
import copy
import pathlib
import unittest
from unittest.mock import patch
import v021_private_link as p
import build_noffmpeg_windows as b

class PrivateLink(unittest.TestCase):
    def fixture(self):
        head='1'*40
        env={'GITHUB_ACTIONS':'true','RUNNER_OS':'Windows','RUNNER_ENVIRONMENT':'github-hosted','GITHUB_REPOSITORY':'paintdrip/relayhush','GITHUB_REPOSITORY_ID':'1511597455','GITHUB_REPOSITORY_OWNER':'paintdrip','GITHUB_REPOSITORY_OWNER_ID':'108071652','GITHUB_ACTOR':'paintdrip','GITHUB_ACTOR_ID':'108071652','GITHUB_TRIGGERING_ACTOR':'paintdrip','GITHUB_EVENT_NAME':'push','GITHUB_RUN_ATTEMPT':'1','GITHUB_REF':p.REF,'GITHUB_SHA':head,'GITHUB_WORKFLOW_SHA':head,'GITHUB_WORKFLOW_REF':'paintdrip/relayhush/.github/workflows/v021-private-link-only.yml@'+p.REF,'ImageOS':'win22','GITHUB_RUN_ID':'123'}
        event={'ref':p.REF,'after':head,'before':'0'*40,'created':True,'deleted':False,'forced':False,'repository':{'private':False,'id':1511597455,'full_name':'paintdrip/relayhush','owner':{'id':108071652,'login':'paintdrip'}},'sender':{'id':108071652,'login':'paintdrip'}}
        return env,event,head
    def test_exact_scope_rejects_reuse_token_wrong_owner_workflow_and_host(self):
        env,event,head=self.fixture();p.check_scope(env,event,head,'win32',20348)
        for k in ('GITHUB_REF','GITHUB_SHA','GITHUB_WORKFLOW_SHA','GITHUB_WORKFLOW_REF','GITHUB_REPOSITORY_ID','GITHUB_ACTOR_ID','GITHUB_REPOSITORY_OWNER_ID','GITHUB_RUN_ATTEMPT','ImageOS'):
            with self.assertRaises(p.PrivateLinkError):p.check_scope(env|{k:'wrong'},event,head,'win32',20348)
        for k in ('GH_TOKEN','GITHUB_TOKEN','GH_ENTERPRISE_TOKEN','GITHUB_ENTERPRISE_TOKEN','ACTIONS_ID_TOKEN_REQUEST_URL','ACTIONS_ID_TOKEN_REQUEST_TOKEN'):
            with self.assertRaises(p.PrivateLinkError):p.check_scope(env|{k:'inert'},event,head,'win32',20348)
        for update in ({'created':False},{'forced':True},{'deleted':True},{'before':'2'*40},{'after':'2'*40},{'sender':{'id':0}}):
            with self.assertRaises(p.PrivateLinkError):p.check_scope(env,event|update,head,'win32',20348)
        with self.assertRaises(p.PrivateLinkError):p.check_scope(env,event,head,'win32',26100)
        with self.assertRaises(p.PrivateLinkError):p.check_scope(env,event,head,'linux',20348)
    def test_private_environment_filters_inherited_sensitive_inputs(self):
        env={'GITHUB_EVENT_PATH':'fixture-event','CARGO_HOME':'bad','CARGO_TERM_COLOR':'always','CARGO_TARGET_DIR':'bad','RUSTUP_TOOLCHAIN':'wrong','GIT_ASKPASS':'bad','GIT_CONFIG_GLOBAL':'bad','GITHUB_OUTPUT':'bad','GH_ENTERPRISE_TOKEN':'bad','ACTIONS_ID_TOKEN_REQUEST_URL':'bad','HTTP_PROXY':'bad','DEPOT_TOOLS_REPORT_BUILD':'bad'}
        out=p.clean_worker_env(env)
        for k in ('CARGO_HOME','CARGO_TARGET_DIR','GIT_ASKPASS','GITHUB_OUTPUT','GH_ENTERPRISE_TOKEN','ACTIONS_ID_TOKEN_REQUEST_URL','HTTP_PROXY','DEPOT_TOOLS_REPORT_BUILD'):
            self.assertNotIn(k,out)
        self.assertEqual(out['CARGO_TERM_COLOR'],'never');self.assertEqual(out['RUSTUP_TOOLCHAIN'],b.RUST)
        self.assertEqual(out['GIT_CONFIG_GLOBAL'],'NUL');self.assertEqual(out['GIT_CONFIG_KEY_2'],'credential.helper');self.assertEqual(out['DEPOT_TOOLS_METRICS'],'0')
        child=p.private_builder_env(out|{'CARGO_HOME':'fresh'});self.assertNotIn('GITHUB_EVENT_PATH',child);self.assertEqual(child['CARGO_HOME'],'fresh')

    def test_conflicting_role_never_reaches_host_or_historical_build(self):
        with patch.object(b,'scope',side_effect=AssertionError('historical scope called')):
            self.assertEqual(b.main(private_link=True,final_mode=True),1)
            self.assertEqual(b.main(private_link=True,archive_diagnostic=True),1)
    def test_shared_link_only_returns_before_execution_and_historical_selfcheck_remains(self):
        root=pathlib.Path(__file__).resolve().parents[1]
        text=(root/'scripts/build_noffmpeg_windows.py').read_text(encoding='utf-8')
        self.assertIn("FINAL_REF='refs/heads/media-native-rights-final-20261231-r4'",text)
        start=text.index("        if private_link:\n            mark_phase('LINK_SERVER')")
        self.assertLess(start,text.index("sc=r.run('desktop_self_check'"))
        body=text[start:text.index("sc=r.run('desktop_self_check'")]
        self.assertIn('link_both_and_inspect(',body);self.assertIn('finish_link_only(',body);self.assertIn('return 0',body)
        self.assertNotIn('self-check',body);self.assertNotIn('runtime_acceptance',body)
        w=(root/'.github/workflows/v021-private-link-only.yml').read_text(encoding='utf-8')
        self.assertIn("branches: ['reserved/v021-private-link-fcde0dd-r3']",w);self.assertIn('timeout-minutes: 180',w)
        self.assertNotIn('actions/upload-artifact@',w);self.assertNotIn('actions/cache@',w);self.assertNotIn('id-token:',w)
        self.assertIn('contents: read',w);self.assertIn('GITHUB_WORKFLOW_SHA',w);self.assertIn('ACTIONS_ID_TOKEN_REQUEST_TOKEN',w)
    def test_fresh_trace_requires_exact_metadata_target_output_version_and_script(self):
        import json,tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as d:
            root=Path(d).resolve();exe=root/'relayhush-server.exe';exe.write_bytes(b'fixture');trace=root/'trace.jsonl'
            pid='path+file:///fixture#relayhush-server@0.2.1';ident='relayhush-server@0.2.1'
            target={'name':'relayhush-server','kind':['bin'],'crate_types':['bin'],'src_path':str(root/'main.rs')}
            pkg={'targets':[target],'manifest_path':str(root/'Cargo.toml')}
            row={'reason':'compiler-artifact','target':target,'package_id':pid,'features':['sfu-gateway'],'fresh':False,'filenames':[str(exe)],'executable':str(exe)}
            finish={'reason':'build-finished','success':True}
            def write(rows):trace.write_text('\n'.join(json.dumps(r) for r in rows)+'\n',encoding='utf-8')
            write([row,finish]);self.assertEqual(p.check_trace(trace,exe,'server',{pid:ident},{ident:pkg},root),1)
            for bad in (row|{'fresh':True},row|{'package_id':'path+file:///other#relayhush-server@0.2.1'},row|{'target':target|{'src_path':'other'}},row|{'filenames':[str(root/'missing.exe')]},row|{'features':['invented']}):
                write([bad,finish]);self.assertRaises(p.PrivateLinkError,p.check_trace,trace,exe,'server',{pid:ident},{ident:pkg},root)
            write([row,{'reason':'build-script-executed','package_id':pid},finish]);self.assertRaises(p.PrivateLinkError,p.check_trace,trace,exe,'server',{pid:ident},{ident:pkg},root)

    def test_no_unknown_split_trace_package_or_feature(self):
        import native_package_evidence as evidence
        model={'packages':[{'name':'one','version':'1.0','features':['x,y']}],'workspace':[],'patched_packages':[]}
        def row(flags,identity='one@1.0'):return {'artifacts':[{'id':identity,'features':flags}]}
        with patch.object(evidence,'compiler_artifact_inventory',side_effect=[row(['x']),row(['y'])]):self.assertEqual(p.check_split_artifact_scope(None,None,model),1)
        for values in ([row(['x']),row(['x'])],[row(['x']),row(['y'],'other@1.0')],[row(['x']),row(['z'])]):
            with patch.object(evidence,'compiler_artifact_inventory',side_effect=values),self.assertRaises(p.PrivateLinkError):p.check_split_artifact_scope(None,None,model)

    def test_desktop_system_imports_do_not_change_server_or_crt_scope(self):
        rows='kernel32.dll\ndwrite.dll\nicuuc.dll\nmsdmo.dll\nuiautomationcore.dll'
        with self.assertRaises(ValueError):
            b.check_server_crt(rows,rows)
        p.check_desktop_crt(rows,rows.upper())
        for unsafe in ('ucrtbase.dll','VCRUNTIME140.dll','api-ms-win-crt-string-l1-1-0.dll',
                       'ext-ms-win-crt-heap-l1-1-0.dll','msvcp140.dll','unexpected.dll'):
            report=rows+'\n'+unsafe
            with self.assertRaises(p.PrivateLinkError):
                p.check_desktop_crt(report,report)
        for invalid in ('','kernel32.dll',rows+'\nuser32.dll'):
            with self.assertRaises(p.PrivateLinkError):
                p.check_desktop_crt(rows,invalid)

    def test_server_crt_recheck_uses_server_evidence_not_desktop(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            root=pathlib.Path(d)
            files=p.manifest_paths(root)
            for name in ('server_dependents','server_imports','desktop_imports'):
                files[name].parent.mkdir(exist_ok=True)
                files[name].write_text(name,encoding='utf-8')
            with patch.object(b,'check_server_crt') as check:
                p.check_held_server_crt(files)
            check.assert_called_once_with('server_dependents','server_imports')

    def test_bounded_inspection_failure_codes_do_not_echo_arbitrary_text(self):
        self.assertEqual(p.inspection_error_label(p.PrivateLinkError('PRIVATE_LINK_TRACE_OUTPUT')),
                         'PRIVATE_LINK_TRACE_OUTPUT')
        self.assertEqual(p.inspection_error_label(ValueError('ORDINARY_CARGO_RAW_CONTROL')),
                         'ORDINARY_CARGO_RAW_CONTROL')
        self.assertEqual(p.inspection_error_label(ValueError('PRIVATE_LINK_SECRET_VALUE')),
                         'ValueError')
        self.assertEqual(p.inspection_error_label(OSError('C:/private/secret.txt')),
                         'OSError')
        self.assertEqual(p.inspection_error_label(RuntimeError('unknown value')),
                         'UnexpectedError')
        self.assertIn('INSPECT_DESKTOP_TRACE',p.STAGES)
        self.assertIn('INSPECT_SERVER_TRACE',p.STAGES)
        self.assertIn('INSPECT_SPLIT_SCOPE',p.STAGES)

if __name__=='__main__':unittest.main()
