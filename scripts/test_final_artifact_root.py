import tempfile
import unittest
from pathlib import Path
from final_artifact_root import artifact_root, ArtifactRootError

class FinalArtifactRootTests(unittest.TestCase):
    def test_exact_absolute_sibling_no_traversal_and_distinct_fixture(self):
        with tempfile.TemporaryDirectory() as name:
            parent=Path(name).resolve();project=parent/'repo';project.mkdir()
            self.assertEqual(artifact_root(project,'123'),parent/'rh-nf-123')
            self.assertEqual(artifact_root(project,'123',fixture=True),parent/'rh-nf-fixture-123')
            for run in ('../123','abc','123\nkey=value','','12/34'):
                with self.assertRaises(ArtifactRootError):artifact_root(project,run)
            root=artifact_root(project,'123');root.mkdir()
            with self.assertRaises(ArtifactRootError):artifact_root(project,'123',fresh=True)
            self.assertEqual(artifact_root(project,'123'),root)
    def test_exact_workflow_upload_root_is_preflighted_no_parent_pattern(self):
        project=Path(__file__).resolve().parents[1]
        flow=(project/'.github/workflows/native-media-final.yml').read_text(encoding='utf-8')
        self.assertIn('id: artifact-root',flow)
        self.assertIn('scripts/final_artifact_root.py',flow)
        self.assertNotIn('${{ github.workspace }}/../',flow)
        for path in ('/public-review/review-evidence.json','/rights-review-material/**','/member-restricted-transfer/relayhush-0.2.0-windows-x64-client.msi.age','/member-restricted-transfer/relayhush-0.2.0-windows-x64-client.zip.age','/member-restricted-transfer/transfer-manifest.json'):
            self.assertIn('${{ steps.artifact-root.outputs.root }}'+path,flow)
        self.assertEqual(flow.count('retention-days: 1'),3)
        self.assertEqual(flow.count('include-hidden-files: false'),3)

    def test_r4_scope_is_exact_and_old_lanes_are_not_reused(self):
        import build_noffmpeg_windows as builder
        import final_native_review_rendezvous as rendezvous
        import final_windows_media_evidence as contained
        import check_native_review_record as signer
        project=Path(__file__).resolve().parents[1]
        final='refs/heads/media-native-rights-final-20261231-r4'
        reference='refs/heads/media-native-rights-reference-20261231-r4'
        review='refs/heads/media-native-rights-review-20261231-r4'
        def historical(ref):
            return [ref.replace('20261231-r4',suffix) for suffix in
                    ('20261230','20261230-r1','20261230-r2','20261230-r3','20261231')]
        self.assertEqual((builder.FINAL_REF,contained.FINAL_REF,signer.CANDIDATE_REF),(final,final,final))
        self.assertEqual((rendezvous.REFERENCE_REF,signer.REFERENCE_REF),(reference,reference))
        self.assertEqual((rendezvous.REVIEW_REF,signer.REF),(review,review))
        for path,ref in (('native-media-final.yml',final),('native-media-reference-review.yml',reference),('native-media-review.yml',review)):
            text=(project/'.github/workflows'/path).read_text(encoding='utf-8')
            self.assertIn('branches: ['+ref.rsplit('/',1)[1]+']',text)
            self.assertIn("github.actor == 'paintdrip'",text)
            self.assertIn("github.event.created == true",text)
            self.assertIn("github.run_attempt == 1",text)
            for old in historical(ref):
                self.assertNotIn('branches: ['+old.rsplit('/',1)[1]+']',text)
        for path in ('scripts/smoke_verified_member_packages.ps1','crates/media/tests/noffmpeg_opus_loopback.rs'):
            text=(project/path).read_text(encoding='utf-8')
            self.assertIn(final,text)
            for old in historical(final):
                self.assertNotIn(old+'"',text)
                self.assertNotIn(old+"'",text)
        env={'GITHUB_ACTIONS':'true','RUNNER_OS':'Windows','RUNNER_ENVIRONMENT':'github-hosted','GITHUB_REF':final,'GITHUB_EVENT_NAME':'push','GITHUB_RUN_ATTEMPT':'1'}
        builder.scope(env,'win32',final_mode=True)
        for old in (*historical(final),'refs/heads/media-native-final-20261228','refs/heads/main'):
            with self.assertRaises(builder.BuildError):builder.scope(dict(env,GITHUB_REF=old),'win32',final_mode=True)
