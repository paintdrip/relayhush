"""Member set and attested installer lock binding never accept a generated-only receipt."""
import copy, hashlib, json, os, sys, tempfile, unittest, zipfile
from pathlib import Path
import build_verified_member_packages as mod

class Admission(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name).resolve();self.support=self.root/'review';(self.support/'proofs').mkdir(parents=True)
        self.candidate=self.root/'candidate.json'
        self.review=self.support/'review.json';self.graph=self.support/'expected-graph.json'
        self.tool=self.support/'proofs/installer-toolchain-review.json'
        for file in (self.candidate,self.review,self.graph,self.tool):file.write_bytes(b'{}')
        self.source='1'*40
        self.lock={'schema':'relayhush-native-installer-review-v1','source_commit':self.source,
          'product_version':'0.2.0','candidate_inventory_sha256':mod.sha(self.candidate),'native_review_sha256':mod.sha(self.review),
          'expected_graph_sha256':mod.sha(self.graph),'installer_toolchain_review_sha256':mod.sha(self.tool)}
        self.lock_file=self.support/'proofs/approved-native-installer.json'
        self.lock_file.write_text(json.dumps(self.lock))
        self.rec={'files':{n:mod.record(self.support/n) for n in ('review.json','expected-graph.json','proofs/installer-toolchain-review.json','proofs/approved-native-installer.json')},
                  'candidate':{'commit':self.source,'product_version':'0.2.0'},'inventory_sha256':mod.sha(self.candidate)}
    def test_exact_record_rechecks_four_factual_materials_before_using_approval(self):
        self.assertEqual(mod.bind_installer_inputs(self.rec,self.support,self.candidate,self.source),self.lock)
        self.tool.write_bytes(b'{"changed":true}')
        with self.assertRaises(ValueError):mod.bind_installer_inputs(self.rec,self.support,self.candidate,self.source)
    def test_wrong_version_missing_proof_or_different_frozen_source_is_rejected(self):
        with self.assertRaises(ValueError):mod.bind_installer_inputs(self.rec,self.support,self.candidate,'2'*40)
        r=copy.deepcopy(self.rec);r['candidate']['product_version']='0.2.1'
        with self.assertRaises(ValueError):mod.bind_installer_inputs(r,self.support,self.candidate,self.source)
        r=copy.deepcopy(self.rec);del r['files']['proofs/approved-native-installer.json']
        with self.assertRaises(ValueError):mod.bind_installer_inputs(r,self.support,self.candidate,self.source)
    def test_ordinary_or_manual_host_does_not_get_an_installer_approval(self):
        with self.assertRaises(ValueError):
            mod.require_host({'GITHUB_REPOSITORY':'paintdrip/relayhush'}, {}, self.source,self.source,'win32')
    def test_exported_asset_receipt_never_includes_private_material(self):
        p=self.root/'export';p.mkdir()
        for name in mod.PUBLIC_FILES:(p/name).write_text('fixture')
        self.assertEqual(set(mod.member_asset_records(p)),set(mod.PUBLIC_FILES))
        (p/'candidate-inventory.json').write_text('{}')
        with self.assertRaises(ValueError):mod.member_asset_records(p)

    def test_toolchain_rights_must_be_exact_signed_material(self):
        rights=self.support/'proofs/wix-rights.txt';rights.write_text('reviewed evidence fixture')
        value={'wix_toolchain_lock_sha256':'a'*64,'custom_actions':[['LaunchClient','210','clientexe','']],'binary_streams':{},'rights_proof':{'path':'proofs/wix-rights.txt',**mod.record(rights)}}
        self.tool.write_text(json.dumps(value));self.rec['files']['proofs/wix-rights.txt']=mod.record(rights)
        self.assertEqual(mod.tool_review(self.rec,self.support),value)
        rights.write_text('altered');
        with self.assertRaises(ValueError):mod.tool_review(self.rec,self.support)
    def test_foreign_msi_code_is_rejected_even_in_signed_record(self):
        rights=self.support/'proofs/wix-rights.txt';rights.write_text('reviewed evidence fixture')
        value={'wix_toolchain_lock_sha256':'a'*64,'custom_actions':[['LaunchClient','210','clientexe','']],'binary_streams':{'WixUIWixca':{'size':10,'sha256':'b'*64}},'rights_proof':{'path':'proofs/wix-rights.txt',**mod.record(rights)}}
        self.rec['files']['proofs/wix-rights.txt']=mod.record(rights)
        self.tool.write_text(json.dumps(value))
        with self.assertRaises(ValueError):mod.tool_review(self.rec,self.support)
        value['binary_streams']={}
        value['custom_actions'].append(['WixUIPrintEula','65','WixUIWixca','PrintEula'])
        self.tool.write_text(json.dumps(value))
        with self.assertRaises(ValueError):mod.tool_review(self.rec,self.support)

    def test_actual_msi_inspection_rejects_foreign_stream_action_and_other_launch(self):
        import inspect_member_msi as inspector
        data={'properties':{'ProductName':'Relayhush','Manufacturer':'Relayhush','ProductVersion':'0.2.0','UpgradeCode':'{ac98289c-74c5-430d-9423-e55d033b0913}','ProductCode':'{c13d2f84-951a-5473-ab63-a9ced515d518}'},'summary':{'template':'x64;1033','word_count':10,'page_count':500},'directories':[['installFolder','LocalAppDataFolder','Relayhush Program']],'files':[['clientexe','relayhush-desktop.exe']],'binary_streams':{},'actions':[['LaunchClient','210','clientexe','']],'scheduled_custom_actions':[],'launch_controls':[['MemberFinish','Finish','DoAction','LaunchClient','MEMBER_LAUNCH = 1 AND NOT Installed']],'media':[['#cab1.cab']],'tables':[]}
        proof={'binary_streams':{},'custom_actions':[['LaunchClient','210','clientexe','']]}
        # Exact Windows native agreement must be enforced by standard MSI,
        # not merely stated in a staged document. A missing gate stays red.
        data['properties'].update({'MEMBER_BINARY_TERMS':'0','SecureCustomProperties':'MEMBER_BINARY_TERMS'})
        data['launch_conditions']=[['Installed OR MEMBER_BINARY_TERMS = "1"','read terms']]
        data['terms_events']=[['MemberWelcome','Install','[MEMBER_BINARY_TERMS]','1','1','1'],
                             ['MemberWelcome','Install','EndDialog','Return','1','2']]
        data['terms_control']={'label':'Agree & Install','body':inspector.expected_terms(),'attributes':3,'default':'Cancel'}
        data['terms_sequence']={'InstallExecuteSequence':[['LaunchConditions','1','100']],
                                'InstallUISequence':[]}
        inspector.verify(data,proof)
        for field in ('launch_conditions','terms_events','terms_control','terms_sequence'):
            changed=copy.deepcopy(data);changed[field]={} if isinstance(data[field],dict) else []
            with self.assertRaises((ValueError,KeyError)):inspector.verify(changed,proof)
        for field,val in [('binary_streams',{'WixUIWixca':{'sha256':'a'*64,'size':1}}),('actions',[['LaunchClient','210','clientexe',''],['Print','65','WixUIWixca','PrintEula']]),('launch_controls',[['MemberWelcome','Install','MsiLaunchApp','clientexe','1']]),('scheduled_custom_actions',[['InstallExecuteSequence','LaunchClient','1']])]:
            changed=copy.deepcopy(data);changed[field]=val
            with self.assertRaises(ValueError):inspector.verify(changed,proof)

    def test_portable_zip_exact_member_set_and_hash(self):
        archive=self.root/'fixture.zip';name='relayhush-lifecycle.exe';data=b'exact'
        expected={name:{'size':len(data),'sha256':hashlib.sha256(data).hexdigest()}}
        with zipfile.ZipFile(archive,'w') as z:z.writestr(name,data)
        mod.unpack_exact(archive,self.root/'decoded',expected)
        self.assertEqual((self.root/'decoded'/name).read_bytes(),data)
        with zipfile.ZipFile(archive,'w') as z:z.writestr('../escape',data)
        with self.assertRaises(ValueError):mod.unpack_exact(archive,self.root/'rejected',expected)
