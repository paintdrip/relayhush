"""Pure preflight fixtures. No actual signatures, public requests or Windows execution."""
import copy
from pathlib import Path
import unittest
from unittest.mock import patch

import diagnose_public_alpha2_attestation as d


class DiagnosticTests(unittest.TestCase):
    def env_event(self):
        head='a'*40;r=d.r
        env={'GITHUB_ACTIONS':'true','RUNNER_ENVIRONMENT':'github-hosted','RUNNER_OS':'Windows','ImageOS':'win22','GITHUB_REPOSITORY':r.REPO,'GITHUB_REPOSITORY_ID':r.REPO_ID,'GITHUB_REPOSITORY_OWNER':r.OWNER,'GITHUB_REPOSITORY_OWNER_ID':r.OWNER_ID,'GITHUB_ACTOR':r.OWNER,'GITHUB_TRIGGERING_ACTOR':r.OWNER,'GITHUB_ACTOR_ID':r.OWNER_ID,'GITHUB_REF':d.REF,'GITHUB_EVENT_NAME':'push','GITHUB_RUN_ATTEMPT':'1','GITHUB_SHA':head,'GITHUB_WORKFLOW_REF':r.REPO+'/'+d.WORKFLOW+'@'+d.REF,'GITHUB_WORKFLOW_SHA':head}
        event={'ref':d.REF,'before':'0'*40,'after':head,'created':True,'deleted':False,'forced':False,'repository':{'id':int(r.REPO_ID),'full_name':r.REPO,'private':False,'owner':{'id':int(r.OWNER_ID),'login':r.OWNER}},'sender':{'id':int(r.OWNER_ID),'login':r.OWNER}}
        return env,event
    def test_exact_owner_first_created_ref_and_no_credentials(self):
        env,event=self.env_event();self.assertEqual(d.scope(env,event,'win32','AMD64',20348),env['GITHUB_SHA'])
        for k,bad in [('GITHUB_RUN_ATTEMPT','2'),('GITHUB_REF','refs/heads/main'),('GITHUB_ACTOR_ID','0'),('GH_TOKEN','inert-not-credential'),('GITHUB_TRIGGERING_ACTOR','other')]:
            with self.assertRaises(d.r.RendezvousError):d.scope({**env,k:bad},event,'win32','AMD64',20348)
        for k,bad in [('before',d.BASE),('after','b'*40),('created',False),('forced',True),('deleted',True)]:
            with self.assertRaises(d.r.RendezvousError):d.scope(env,{**event,k:bad},'win32','AMD64',20348)
        with self.assertRaises(d.r.RendezvousError):d.scope(env,event,'linux','x86_64',20348)
    def test_only_checksum_and_pinned_helper_or_source_download(self):
        with patch.object(d,'build_opener') as opener:
            with self.assertRaises(d.r.RendezvousError):d.download(d.CHECKSUM_URL.replace(d.ASSET,'relayhush-0.1.0-alpha.2-source.zip'),100)
            opener.assert_not_called()
        for url in ('http://release-assets.githubusercontent.com/github-production-release-asset/x?sig=inert','https://evil.invalid/github-production-release-asset/x?sig=inert','https://release-assets.githubusercontent.com/other?sig=inert'):
            with self.assertRaises(d.r.RendezvousError):d.asset_url(url)
    def test_command_does_not_use_online_default_or_new_ref(self):
        cmd=d.command(Path('SHA256SUMS.txt'),Path('bundle.jsonl'),Path('trusted_root.jsonl'))
        self.assertIn('--bundle',cmd);self.assertIn('--custom-trusted-root',cmd);self.assertIn('--deny-self-hosted-runners',cmd)
        self.assertEqual(cmd[cmd.index('--source-digest')+1],d.HISTORICAL);self.assertEqual(cmd[cmd.index('--signer-digest')+1],d.HISTORICAL)
        self.assertEqual(cmd[cmd.index('--cert-identity')+1],d.IDENTITY);self.assertNotIn(d.REF,cmd)
    def test_postpolicy_requires_exact_historical_cert_and_named_checksum(self):
        r=d.r;cert={'sourceRepositoryIdentifier':r.REPO_ID,'sourceRepositoryOwnerIdentifier':r.OWNER_ID,'sourceRepositoryURI':'https://github.com/'+r.REPO,'sourceRepositoryOwnerURI':'https://github.com/'+r.OWNER,'sourceRepositoryDigest':d.HISTORICAL,'sourceRepositoryRef':d.SOURCE_REF,'buildSignerURI':d.IDENTITY,'buildSignerDigest':d.HISTORICAL,'buildConfigURI':d.IDENTITY,'buildConfigDigest':d.HISTORICAL,'issuer':'https://token.actions.githubusercontent.com','subjectAlternativeName':d.IDENTITY,'buildTrigger':'push','runnerEnvironment':'github-hosted','sourceRepositoryVisibilityAtSigning':'public','runInvocationURI':'https://github.com/'+r.REPO+'/actions/runs/'+d.HISTORICAL_RUN+'/attempts/1'}
        fixture=[{'verificationResult':{'signature':{'certificate':cert},'verifiedTimestamps':[{'type':'Tlog'}],'statement':{'predicateType':'https://slsa.dev/provenance/v1','subject':[{'name':d.ASSET,'digest':{'sha256':d.CHECKSUM['sha256']}}]}}}]
        d.checked_result(r.json_bytes(fixture)) # pure post-policy, never a crypto result
        for key,bad in [('sourceRepositoryIdentifier','0'),('buildSignerDigest',d.BASE),('runInvocationURI','https://github.com/other/run'),('runnerEnvironment','self-hosted')]:
            q=copy.deepcopy(fixture);q[0]['verificationResult']['signature']['certificate'][key]=bad
            with self.assertRaises(r.RendezvousError):d.checked_result(r.json_bytes(q))
        q=copy.deepcopy(fixture);q[0]['verificationResult']['signature']['certificate']['subjectAlternativeName']={'type':'URI','value':d.IDENTITY}
        with self.assertRaises(r.RendezvousError):d.checked_result(r.json_bytes(q))
        q=copy.deepcopy(fixture);q[0]['verificationResult']['statement']['subject'][0]['name']='publish/'+d.ASSET
        with self.assertRaises(r.RendezvousError):d.checked_result(r.json_bytes(q))
        q=copy.deepcopy(fixture);q[0]['verificationResult']['statement']['subject'][0]['digest']['sha256']='0'*64
        with self.assertRaises(r.RendezvousError):d.checked_result(r.json_bytes(q))
    def test_finite_gh_failure_categories_never_expose_raw_stderr(self):
        self.assertEqual(d.failure_kind(b'Error: no attestations were verified; path C:/fixture'),'POLICY_OR_DIGEST')
        self.assertEqual(d.failure_kind(b'unknown flag: --fixture'),'FLAG_OR_USAGE')
        self.assertEqual(d.failure_kind(b'error creating Sigstore verifier: private path'),'TRUST_ROOT')
        self.assertEqual(d.failure_kind(b'gh auth login'),'AUTH_REQUIRED')
        self.assertEqual(d.failure_kind(b'unrecognized private query'),'OTHER')
        self.assertEqual(d.field_status({'subjectAlternativeName':{'type':'URI'}},'subjectAlternativeName',d.IDENTITY),'TYPE_MISMATCH')
        self.assertEqual(d.field_status({'subjectAlternativeName':'other'},'subjectAlternativeName',d.IDENTITY),'VALUE_MISMATCH')
        self.assertEqual(d.field_status({},'subjectAlternativeName',d.IDENTITY),'MISSING')
    def test_workflow_first_created_read_only_and_no_export(self):
        y=(d.ROOT/d.WORKFLOW).read_text()
        self.assertIn("branches: ['"+d.REF.split('refs/heads/')[1]+"']",y);self.assertIn('contents: read',y)
        self.assertIn("$e.before -cne ('0' * 40)",y);self.assertIn("$env:GITHUB_RUN_ATTEMPT -cne '1'",y)
        self.assertIn('persist-credentials: false',y);self.assertIn('actions/checkout@fbc6f3992d24b796d5a048ff273f7fcc4a7b6c09',y)
        self.assertNotIn('workflow_dispatch',y);self.assertNotIn('upload-artifact',y);self.assertNotIn('id-token: write',y);self.assertNotIn('attestations: write',y);self.assertNotIn('contents: write',y)

if __name__=='__main__':unittest.main()
