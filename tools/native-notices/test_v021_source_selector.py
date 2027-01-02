"""Technical v0.2.1 source oracle cannot confer any candidate clearance."""
import copy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import v021_source_selector as s


class SourceOracle(unittest.TestCase):
    def setUp(self):
        self.prepared=s.expected_prepared()
        self.original=s.expected_original(self.prepared)

    def native(self, value, original=False):
        actual=copy.deepcopy(value)
        actual.update(host=s.TARGET,scope=s.ORIGINAL_RAW_SCOPE if original else s.PREPARED_RAW_SCOPE,
                      blockers=[s.MISSING_SEAHASH] if original else [])
        return actual

    def test_exact_independently_reproduced_graphs_and_preserved_disclaimers(self):
        self.assertEqual(s.canonical(self.prepared),s.PREPARED_MODEL_SHA)
        self.assertEqual(s.canonical(self.original),s.ORIGINAL_MODEL_SHA)
        self.assertEqual(self.prepared['blockers'],s.MODEL_BLOCKERS)
        self.assertEqual(self.original['blockers'],[s.MISSING_SEAHASH,*s.MODEL_BLOCKERS])
        self.assertEqual({p['version'] for p in self.prepared['workspace'] if p['name'].startswith('relayhush-')},{'0.2.1'})
        self.assertEqual({p['name'] for p in self.prepared['patched_packages']},{'gpui','libwebrtc','webrtc-sys'})
        s.compare_native(self.native(self.prepared),self.native(self.original,True))

    def test_extra_gate_token_and_all_tampering_refused(self):
        for mutate in (
            lambda x:x.update(release_clearance=True),
            lambda x:x.update(host=s.LINUX),lambda x:x.update(blockers=s.MODEL_BLOCKERS),
            lambda x:x.update(scope=s.MODEL_SCOPE),lambda x:x.update(cargo_lock_sha256='0'*64),
            lambda x:x['workspace'][0].update(version='0.2.1'),
            lambda x:x['workspace'][0]['features'].append('invented'),
            lambda x:x['workspace'][0].update(name='alternate-workspace'),
            lambda x:x['packages'][0].update(name='alternate-registry'),
            lambda x:x['patched_packages'][0].update(name='alternate-patched'),
            lambda x:x['packages'][0].update(checksum='1'*64),
            lambda x:x['packages'][0]['archive_notices'].update(injected='1'*64),
            lambda x:x['patched_packages'][0].update(patched_files_sha256='0'*64),
            lambda x:x['packages'].append(copy.deepcopy(x['packages'][0])),
        ):
            actual=self.native(self.prepared);mutate(actual)
            with self.assertRaises(ValueError):s.compare_native(actual,self.native(self.original,True))
        for mutate in (lambda x:x.update(blockers=[]),lambda x:x['packages'].pop(),
                       lambda x:x['patched_packages'][0].update(license='MIT'),
                       lambda x:x.update(approval='green')):
            original=self.native(self.original,True);mutate(original)
            with self.assertRaises(ValueError):s.compare_native(self.native(self.prepared),original)

    def test_notice_matrix_must_be_exact_bytes_and_no_extra_files(self):
        row={'name':'tiny','version':'1.0.0','archive_notices':{'LICENSE':s.sha(b'legal')},'embedded_notices':{},'inherited_notices':[]}
        graph={'packages':[row],'patched_packages':[]}
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp).resolve();p=root/'rust/tiny-1.0.0/LICENSE';p.parent.mkdir(parents=True);p.write_bytes(b'legal');(root/'NOT-FOR-DISTRIBUTION.txt').write_bytes(s.NOTICE_DISCLAIMER)
            s.verify_notice_matrix(graph,root)
            p.write_bytes(b'changed')
            with self.assertRaises(ValueError):s.verify_notice_matrix(graph,root)
            p.write_bytes(b'legal');(root/'approval.json').write_bytes(b'{}')
            with self.assertRaises(ValueError):s.verify_notice_matrix(graph,root)

    def test_source_pin_exact_fields_and_never_uses_an_unbound_source(self):
        with self.assertRaises(ValueError):s.validate_source_pin(None)
        s.validate_source_pin(s.SOURCE_PIN)
        self.assertEqual(len(s.V021_MANIFEST_SHA),64)
        self.assertEqual(len(s.V021_LOCK_SHA),64)
        pin={'schema':1,'scope':s.PIN_SCOPE,'version':'0.2.1','source_commit':'1'*40,'source_parent':'a'*40,'source_tree':'2'*40,
             'source_crates_sha256':'3'*64,'canonical_manifest_sha256':s.V021_MANIFEST_SHA,'canonical_lock_sha256':s.V021_LOCK_SHA}
        s.validate_source_pin(pin)
        for k,v in [('version','0.2.0'),('source_tree','fake'),('canonical_lock_sha256','4'*64),('scope','approved')]:
            bad={**pin,k:v}
            with self.assertRaises(ValueError):s.validate_source_pin(bad)
        with self.assertRaises(ValueError):s.validate_source_pin({**pin,'release_clearance':True})

    def test_identical_local_twin_tree_cannot_replace_the_authenticated_public_commit(self):
        fake={'commit':'c5bc090642780e5910eb2e372523e4c394f0250c','tree':s.SOURCE_PIN['source_tree']}
        with patch.object(s,'git_identity',return_value=fake),self.assertRaises(ValueError):
            s.source_identity(Path('/unused'))
        fake={'commit':s.SOURCE_PIN['source_commit'],'tree':s.SOURCE_PIN['source_tree']}
        # Even the same exact commit/tree assertion cannot replace checking
        # the actual sole parent against the separate merged-main pin.
        with patch.object(s,'git_identity',return_value=fake),patch.object(s,'git_output',return_value=(fake['commit']+' '+'a'*40).encode()),self.assertRaises(ValueError):
            s.source_identity(Path('/unused'))

    def test_self_rewritten_stage_proof_cannot_replace_both_exact_public_proof_digests(self):
        # Even if a lower-level verifier returned the expected structural
        # description, independently pinned original bytes must still match.
        checked={'release_clearance':False,'original_source_files':172,
                 'changed_source_files':3,'patched_media_crates':2,
                 'member_tree_sha256':s.RENDERER_TREE_SHA}
        with tempfile.TemporaryDirectory() as temp:
            stage=Path(temp).resolve();base=stage/'gain-baseline';base.mkdir()
            (stage/'gpui-clipboard-prov.json').write_bytes(s.stable_json({'source_commit':s.SOURCE_PIN['source_commit'],
                'member_manifests':{'Cargo.lock':s.PREPARED_LOCK_SHA,'Cargo.toml':s.PREPARED_MANIFEST_SHA}}))
            (base/'stage-prov.json').write_bytes(s.stable_json({'source_commit':s.SOURCE_PIN['source_commit'],
                'staged_manifest_hashes':{'Cargo.lock':s.ORIGINAL_LOCK_SHA,'Cargo.toml':s.ORIGINAL_MANIFEST_SHA},
                'source_manifest_hashes':{'Cargo.lock':s.V021_LOCK_SHA,'Cargo.toml':s.V021_MANIFEST_SHA},
                'patch_manifest_sha256':s.bridge.DIAGNOSTIC_PATCH_SHA}))
            with patch.object(s.renderer,'verify',return_value=checked),self.assertRaises(ValueError):
                s.stage_identity(Path('/unused'),stage)


if __name__=='__main__':unittest.main()
