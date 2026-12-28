import json, tempfile, subprocess, unittest
from pathlib import Path
import staged_bridge as bridge

class StageProofTests(unittest.TestCase):
    def test_diagnostic_manifest_pin_exact_expansion(self):
        gain=bridge.patch_files(bridge.REVIEWED_PATCH_SHA)
        diagnostic=bridge.patch_files(bridge.DIAGNOSTIC_PATCH_SHA)
        self.assertEqual(len(gain['webrtc-sys']),3)
        self.assertEqual(len(gain['libwebrtc']),2)
        self.assertEqual(diagnostic['webrtc-sys']-gain['webrtc-sys'],{'include/livekit/peer_connection_factory.h','src/peer_connection_factory.cpp','src/peer_connection_factory.rs'})
        self.assertEqual(diagnostic['libwebrtc']-gain['libwebrtc'],{'src/peer_connection_factory.rs'})
        with self.assertRaises(ValueError):bridge.patch_files('0'*64)
    def test_internal_stage_path_rules(self):
        for name in ('../outside','a\\b','a//b','C:/x','a/CON.txt','a/x.','a/x ','a/..','/outside','a\x00b'):
            with self.subTest(name=name),self.assertRaises(ValueError):bridge.relative(name)
        self.assertEqual(str(bridge.relative('crates/media/.relayhush-participant-gain')),'crates/media/.relayhush-participant-gain')
    def test_archive_sha_fails_before_parse(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'bad.crate';p.write_bytes(b'wrong archive')
            with self.assertRaisesRegex(ValueError,'checksum mismatch'):bridge.archive_bytes(p,'test-1.0.0','0'*64)
    def test_source_must_be_clean_exact_git_bytes(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);subprocess.run(['git','init','-q',root],check=True);subprocess.run(['git','-C',root,'config','user.name','Local synthetic fixture'],check=True);subprocess.run(['git','-C',root,'config','user.email','fixture@example.invalid'],check=True);subprocess.run(['git','-C',root,'config','core.autocrlf','false'],check=True)
            for path,text in [('Cargo.toml','[workspace]\n'),('Cargo.lock','fixture\n'),('crates/a/src/lib.rs','first party fixture\n'),(bridge.PATCH,'{}\n')]:p=root/path;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(text)
            subprocess.run(['git','-C',root,'add','.'],check=True);subprocess.run(['git','-C',root,'commit','-qm','Local fixture'],check=True);head,rows,crates=bridge.source_identity(root);self.assertEqual(rows['crates/a/src/lib.rs'],crates['a/src/lib.rs']);self.assertEqual(len(head),40)
            (root/'crates/a/src/lib.rs').write_text('changed')
            with self.assertRaisesRegex(ValueError,'not clean'):bridge.source_identity(root)
    def test_unrelated_provenance_location_rejected_first(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);project=root/'stage'/'source';project.mkdir(parents=True)
            with self.assertRaisesRegex(ValueError,'exact separate staged source root'):bridge.verify_stage(root/'clean',project,root/'wrong.json')

if __name__=='__main__':unittest.main()
