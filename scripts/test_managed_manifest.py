import json,tempfile,unittest,hashlib,os
from pathlib import Path
import build_managed_manifest as m

class ManagedManifestFixtures(unittest.TestCase):
 def root(self, path):
  p=Path(path); (p/'third-party').mkdir()
  for n in ('relayhush-desktop.exe','relayhush-server.exe','relayhush-manager.exe','LICENSE','WINDOWS-MANAGED-TEXT-PREVIEW.md','relayhush-desktop.reviewed-dlls.txt','relayhush-server.reviewed-dlls.txt','relayhush-manager.reviewed-dlls.txt'):
   (p/n).write_bytes(n.encode())
  (p/'third-party/crate-notice-index.json').write_text('{}'); return p
 def test_exact_manifest_deterministic_and_verifiable(self):
  with tempfile.TemporaryDirectory() as t:
   p=self.root(t); obj=m.build_manifest(p,'0.1.0-alpha.3'); self.assertEqual(obj['schema'],1);self.assertEqual(obj['manager_api'],1);self.assertEqual(obj['flavor'],'managed-text-preview');self.assertEqual(obj['version'],'0.1.0-alpha.3')
   row=next(x for x in obj['files'] if x['path']=='relayhush-manager.exe');self.assertEqual(row['sha256'],hashlib.sha256(b'relayhush-manager.exe').hexdigest());self.assertNotIn('managed-package.json',[x['path'] for x in obj['files']]);m.write_manifest(p,'0.1.0-alpha.3');self.assertEqual(m.verify_manifest(p,'0.1.0-alpha.3'),obj)
   (p/'relayhush-manager.exe').write_bytes(b'changed');self.assertRaises(ValueError,m.verify_manifest,p,'0.1.0-alpha.3')
 def test_no_helper_binary_native_payload_or_missing_file(self):
  for invalid in ('gh.exe','third-party/libwebrtc.dll','CON.txt','third-party/name:stream'):
   with self.subTest(invalid=invalid), tempfile.TemporaryDirectory() as t:
    p=self.root(t)
    if os.name=='nt' and ':' in invalid:continue
    (p/invalid).write_bytes(b'x');self.assertRaises(ValueError,m.build_manifest,p,'0.1.0-alpha.3')
  with tempfile.TemporaryDirectory() as t:
   p=self.root(t);(p/'relayhush-manager.exe').unlink();self.assertRaises(ValueError,m.build_manifest,p,'0.1.0-alpha.3')
 @unittest.skipIf(os.name=='nt','symlink fixture privilege is not guaranteed')
 def test_symlink_refused(self):
  with tempfile.TemporaryDirectory() as t:
   p=self.root(t);(p/'third-party/link').symlink_to(p/'LICENSE');self.assertRaises(ValueError,m.build_manifest,p,'0.1.0-alpha.3')
 def test_invalid_version_and_extra_after_manifest(self):
  with tempfile.TemporaryDirectory() as t:
   p=self.root(t);self.assertRaises(ValueError,m.build_manifest,p,'../bad');m.write_manifest(p,'0.1.0-alpha.3');(p/'third-party/extra.txt').write_text('extra');self.assertRaises(ValueError,m.verify_manifest,p,'0.1.0-alpha.3')
if __name__=='__main__':unittest.main()
