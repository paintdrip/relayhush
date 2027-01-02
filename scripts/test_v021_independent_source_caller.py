"""The version-scoped caller never builds or exports native material."""
from pathlib import Path
import unittest
ROOT=Path(__file__).resolve().parents[1]
class IndependentSourceCaller(unittest.TestCase):
    def setUp(self):self.workflow=(ROOT/'.github/workflows/v021-independent-source-20270102.yml').read_text(encoding='utf-8')
    def test_scoped_hosted_caller_pins_public_parent_and_disjoint_checkouts(self):
        for marker in ('review/v021-independent-source-20270102-6ca6c0e','runs-on: windows-2022','contents: read',
                       '77f72b6e15fd446c72320c4ceeb5d7bf08a7841c','6ca6c0ee880039ce6dd05b413601ac79380b4017',
                       'b516c99532cb2f0e1f218ffd68271497dc458e50','8bae82bc79ce554d7222f5f1e0f613373ba2f5a3',
                       'path: caller','path: harness','path: product','rev-list --parents -n 1','core.autocrlf false'):
            self.assertIn(marker,self.workflow)
        self.assertEqual(self.workflow.count('persist-credentials: false'),3)
        self.assertIn('path: caller\n          fetch-depth: 4',self.workflow)
        self.assertNotIn('workflow_dispatch',self.workflow)
        self.assertNotIn('pull_request',self.workflow)
    def test_unique_first_ref_creation_and_authenticated_actor_are_guarded_before_checkout(self):
        precheckout=self.workflow.split('- uses: actions/checkout@v4',1)[0]
        for marker in ("github.event.created == true","github.event.deleted == false","github.event.forced == false",
                       "github.event.before == '0000000000000000000000000000000000000000'",
                       'github.event.after == github.sha', "github.event.repository.id == 1511597455",
                       "github.event.repository.name == 'relayhush'", "github.event.repository.owner.login == 'paintdrip'",
                       'github.event.repository.owner.id == 108071652', "github.actor == 'paintdrip'",'github.run_attempt == 1',
                       "$env:GITHUB_ACTOR -cne 'paintdrip'", "$env:GITHUB_RUN_ATTEMPT -cne '1'",
                       '$event.created -isnot [bool]', '$event.deleted -isnot [bool]', '$event.forced -isnot [bool]',
                       '$event.after -cne $env:GITHUB_SHA',"$event.before -cne '0000000000000000000000000000000000000000'",
                       "[string]$event.repository.id -cne '1511597455'","$event.repository.name -cne 'relayhush'",
                       "$event.repository.owner.login -cne 'paintdrip'","[string]$event.repository.owner.id -cne '108071652'",
                       "$event.sender.login -cne 'paintdrip'"):
            self.assertTrue(marker in precheckout,marker)
        self.assertLess(precheckout.index('V021_SOURCE_ONLY_FIRST_REF_CREATE_REFUSED'),precheckout.index('git config --global core.autocrlf false'))
    def test_two_fresh_native_reconstructions_compare_receipts_and_no_private_output(self):
        for marker in ('foreach($index in @(1,2))','prepare-and-check-native','--harness-commit',
                       'v021-source-only-receipt.json','Get-FileHash','independent_native_requery=true',
                       'V021_TWO_FRESH_WINDOWS_SOURCE_ONLY_MATCH','release_clearance'):
            self.assertIn(marker,self.workflow)
        for forbidden in ('upload-artifact','cargo build','cargo rustc','LK_CUSTOM_WEBRTC','id-token: write','gh release','git push'):
            self.assertNotIn(forbidden,self.workflow)
        self.assertIn('1> $stdout 2> $stderr',self.workflow)
if __name__=='__main__':unittest.main()
