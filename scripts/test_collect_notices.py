import hashlib,json,pathlib,tempfile,unittest
from collect_notices import collect_crate_notices, validate_scope, verify_audit_graph

class NoticeTests(unittest.TestCase):
 def test_native_scope_fails_closed(self):
  with self.assertRaisesRegex(ValueError,'LGPL'):
   validate_scope('native','x86_64-pc-windows-msvc',set())
 def test_text_scope_rejects_native_dependency(self):
  with self.assertRaisesRegex(ValueError,'native'):
   validate_scope('text','x86_64-pc-windows-msvc',{('webrtc-sys','0.4.2')})
 def test_text_scope_requires_reviewed_target_and_exact_graph(self):
  with self.assertRaises(ValueError):
   validate_scope('text','aarch64-pc-windows-msvc',set())
  with self.assertRaisesRegex(ValueError,'scope'):
   verify_audit_graph([{'name':'new','version':'1','checksum':'abc','license':'MIT'}],{'packages':[]})
 def test_windows_host_graph_is_an_exact_independently_reviewed_variant(self):
  libc={'name':'libc','version':'1','checksum':'abc','license':'MIT'}
  rng={'name':'getrandom','version':'2','checksum':'def','license':'MIT OR Apache-2.0'}
  audit={'packages':[libc],'host_graph_variants':{'x86_64-unknown-linux-gnu':{'add':[],'remove':[]},'x86_64-pc-windows-msvc':{'add':[rng],'remove':[libc]}}}
  verify_audit_graph([rng],audit,host='x86_64-pc-windows-msvc')
  verify_audit_graph([libc],audit,host='x86_64-unknown-linux-gnu')
  with self.assertRaisesRegex(ValueError,'scope'):
   verify_audit_graph([libc,rng],audit,host='x86_64-pc-windows-msvc')
  with self.assertRaisesRegex(ValueError,'scope'):
   verify_audit_graph([rng],audit,host='aarch64-pc-windows-msvc')
 def test_inherited_licenses_and_nested_fonts_are_copied_with_verified_hashes(self):
  with tempfile.TemporaryDirectory() as temp:
   root=pathlib.Path(temp); crate=root/'crate';crate.mkdir();fonts=crate/'fonts';fonts.mkdir();out=root/'out';vendor=root/'vendor';vendor.mkdir()
   (crate/'.cargo_vcs_info.json').write_text(json.dumps({'git':{'sha1':'a'*40}}));
   for name in ('Hack-Regular.txt','OFL.txt','UFL.txt','emoji-icon-font-mit-license.txt'):(fonts/name).write_text('font license '+name)
   source=vendor/'LICENSE';source.write_text('actual inherited license\n'); digest=hashlib.sha256(source.read_bytes()).hexdigest()
   entry={'packages':['epaint_default_fonts-0.31.1'],'repository':'https://github.com/emilk/egui','revision':'a'*40,'upstream_path':'LICENSE','url':f'https://raw.githubusercontent.com/emilk/egui/{"a"*40}/LICENSE','sha256':digest,'local_path':'vendor/LICENSE'}
   package={'name':'epaint_default_fonts','version':'0.31.1','license':'(MIT OR Apache-2.0) AND OFL-1.1 AND Ubuntu-font-1.0','manifest_path':str(crate/'Cargo.toml')}
   row=collect_crate_notices(package,out,[entry],root)
   self.assertEqual(len(row['inherited_notices']),1)
   self.assertTrue((out/'fonts/OFL.txt').is_file());self.assertTrue((out/'fonts/UFL.txt').is_file());self.assertTrue((out/'upstream/LICENSE').is_file())
   source.write_text('tampered')
   with self.assertRaisesRegex(ValueError,'checksum'):
    collect_crate_notices(package,out,[entry],root)
 def test_missing_license_is_not_silently_accepted(self):
  with tempfile.TemporaryDirectory() as temp:
   root=pathlib.Path(temp);crate=root/'crate';crate.mkdir()
   with self.assertRaisesRegex(ValueError,'missing'):
    collect_crate_notices({'name':'test','version':'1','license':'MIT','manifest_path':str(crate/'Cargo.toml')},root/'out',[],root)
if __name__=='__main__':unittest.main()
