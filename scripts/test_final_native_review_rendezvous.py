import json,tempfile,unittest
from pathlib import Path
from final_native_review_rendezvous import *

class RendezvousContractTests(unittest.TestCase):
    def public_fixture(self):
        pin={'size':10,'sha256':'a'*64}
        candidate={'repository':REPO,'ref':builder.FINAL_REF,'commit':'1'*40,'tree':'2'*40,'run_id':'123','attempt':'1','cargo_lock_sha256':'b'*64,'product_version':'0.2.0','feature_args':builder.FINAL_FEATURE_ARGS}
        return {'candidate':candidate,'inventory_sha256':'c'*64,'candidate_executables':{'relayhush-desktop.exe':pin,'relayhush-server.exe':pin},'private_stage_manifest':{'relayhush-desktop.exe':pin,'relayhush-server.exe':pin,'PACKAGE-MANIFEST.json':pin},'hard_blocker_count':0,'runtime':{'status':'actual-exact-candidate-passed'}}
    def test_exact_record_rejects_replay_changed_hashes_stage_runtime_unknown_fields(self):
        p=self.public_fixture();q={'schema':1,'status':'independent-review-submitted','candidate':p['candidate'],'public_evidence_sha256':'d'*64,'inventory_sha256':p['inventory_sha256'],'candidate_executables':p['candidate_executables'],'package_manifest':p['private_stage_manifest'],'files':{x:{'size':10,'sha256':'a'*64} for x in CORE_REVIEW_FILES}}
        self.assertEqual(validate_review_record(q,p),q)
        for key,value in [('candidate',dict(p['candidate'],run_id='124')),('inventory_sha256','e'*64),('candidate_executables',{}),('package_manifest',{}),('files',dict(q['files'],**{'../../x.json':{'size':10,'sha256':'a'*64}})),('magic_approval',True)]:
            with self.assertRaises((RendezvousError,KeyError)):validate_review_record(dict(q,**{key:value}),p)
        with self.assertRaises(RendezvousError):validate_review_record(q,dict(p,hard_blocker_count=1))
        with self.assertRaises(RendezvousError):validate_review_record(q,dict(p,runtime={'status':'partial-not-approved'}))
        with self.assertRaises(RendezvousError):validate_review_record(dict(q,files=dict(q['files'],**{'proofs/install.exe':{'size':10,'sha256':'a'*64}})),p)
    def test_proof_bytes_never_allow_binary_or_sensitive_content(self):
        for raw in (b'MZfake',b'PK\x03\x04fake',b'\x00',b'-----BEGIN PRIVATE KEY-----',b'github_pat_'+b'a'*24):
            with self.assertRaises((RendezvousError,ValueError)):proof_text(raw,'proofs/evidence.txt')
        with self.assertRaises(RendezvousError):proof_text(b'{"x":1,"x":2}','proofs/evidence.json')
        self.assertEqual(proof_text(b'{"public":"fact"}','proofs/evidence.json'),b'{"public":"fact"}')
    def test_metadata_only_bridge_rejects_paths_and_never_copies_binary(self):
        with tempfile.TemporaryDirectory() as name:
            root=Path(name).resolve();(root/'evidence').mkdir();review=root/'private-review';review.mkdir()
            source={'commit':'1'*40,'tree':'2'*40,'cargo_lock_sha256':'b'*64,'feature_args':builder.FINAL_FEATURE_ARGS,'product_version':'0.2.0'}
            inv={'checkout':source['commit'],'hard_blockers':['private diagnostic C:/secret/path missing source'], 'evidence':{},'executables':{},'review_decisions':[]}
            (review/'candidate-inventory.json').write_text(json.dumps(inv))
            value=make_public_review(root,review/'candidate-inventory.json',source,'123','1')
            path=root/'review-evidence.json';write_json(path,value);self.assertEqual(validate_public_json(path),value)
            self.assertNotIn('secret',path.read_text());self.assertNotIn('C:/',path.read_text())
            self.assertEqual(value['hard_blocker_count'],1);self.assertEqual(value['candidate_executables'],{})
            with self.assertRaises(RendezvousError):relative('../private.txt')
            with self.assertRaises(RendezvousError):relative('C:/private.txt')
            wrong=root/'wrong.json';write_json(wrong,dict(value,extra='MZ'));self.assertRaises(RendezvousError,validate_public_json,wrong)
    def test_independent_proof_allowlist_and_digests(self):
        with tempfile.TemporaryDirectory() as name:
            folder=Path(name).resolve();value={'files':{}}
            for path in CORE_REVIEW_FILES:
                data=b'{"public":true}';(folder/path).write_bytes(data);value['files'][path]={'size':len(data),'sha256':sha_bytes(data)}
            (folder/RECORD).write_bytes(b'{}')
            review_files_local(folder,value)
            (folder/'review.json').write_bytes(b'{"changed":true}')
            with self.assertRaises(RendezvousError):review_files_local(folder,value)
            (folder/'review.json').write_bytes(b'{"public":true}');(folder/'extra.exe').write_bytes(b'MZ')
            with self.assertRaises(RendezvousError):review_files_local(folder,value)
if __name__=='__main__':unittest.main()
