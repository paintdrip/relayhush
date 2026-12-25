import hashlib,json,pathlib,tempfile,unittest,tarfile,io
from unittest.mock import patch
from collect_notices import collect_crate_notices, validate_scope, verify_audit_graph, read_registry_snapshot_lock, verify_registry_snapshot, text_graph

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
 def test_text_graph_explicitly_requests_updater(self):
  with patch('collect_notices.subprocess.check_output',return_value='relayhush-updater v0.1.0-alpha.2\nzip v9.10.1\n') as cmd:
   self.assertIn(('zip','9.10.1'),text_graph(pathlib.Path('.'),'x86_64-pc-windows-msvc'))
   args=cmd.call_args.args[0];self.assertIn('relayhush-updater',args);self.assertIn('--locked',args);self.assertIn('--offline',args)
 def test_registry_snapshot_requires_exact_archive_and_original_notice(self):
  with tempfile.TemporaryDirectory() as temp:
   root=pathlib.Path(temp);scripts=root/'scripts';identifier='example-1.0';crate=root/'registry/src/index'/identifier;crate.mkdir(parents=True)
   vcs={'git':{'sha1':'a'*40},'path_in_vcs':''};(crate/'.cargo_vcs_info.json').write_text(json.dumps(vcs));(crate/'LICENSE').write_bytes(b'original license\n')
   cache=root/'registry/cache/index';cache.mkdir(parents=True);archive=cache/(identifier+'.crate')
   with tarfile.open(archive,'w:gz') as tar:
    raw=b'original license\n'; member=tarfile.TarInfo(identifier+'/LICENSE');member.size=len(raw);tar.addfile(member,io.BytesIO(raw))
   checksum=hashlib.sha256(archive.read_bytes()).hexdigest();relative='notice-sources/registry-alpha2/'+identifier+'/LICENSE';snapshot=scripts/relative;snapshot.parent.mkdir(parents=True);snapshot.write_bytes(b'original license\n')
   entry={'name':'example','version':'1.0','checksum':checksum,'license':'MIT','repository':'https://github.com/example/example','crate_download_url':'https://static.crates.io/crates/example/example-1.0.crate','crate_revision':'a'*40,'path_in_vcs':'','files':[{'crate_path':'LICENSE','local_path':relative,'sha256':hashlib.sha256(snapshot.read_bytes()).hexdigest()}]}
   package={'name':'example','version':'1.0','license':'MIT','repository':entry['repository'],'manifest_path':str(crate/'Cargo.toml')}
   (scripts/'alpha2-registry-notice-lock.json').write_text(json.dumps({'packages':[entry]}));(scripts/'notice-scope-lock.json').write_text(json.dumps({'registry_snapshot_packages':[entry]}))
   self.assertIn(('example','1.0'),read_registry_snapshot_lock(scripts));self.assertEqual(verify_registry_snapshot(package,checksum,entry,scripts)['original_archive_sha256'],checksum)
   # Alter both extracted and snapshot bytes and their recorded notice hash: the original tar still defeats them.
   snapshot.write_bytes(b'tampered');(crate/'LICENSE').write_bytes(b'tampered');entry['files'][0]['sha256']=hashlib.sha256(b'tampered').hexdigest()
   with self.assertRaisesRegex(ValueError,'notice mismatch'):verify_registry_snapshot(package,checksum,entry,scripts)
   with self.assertRaisesRegex(ValueError,'checksum mismatch'):read_registry_snapshot_lock(scripts)
   archive.write_bytes(b'wrong archive')
   with self.assertRaisesRegex(ValueError,'archive checksum mismatch'):verify_registry_snapshot(package,checksum,entry,scripts)
   (scripts/'alpha2-registry-notice-lock.json').write_text(json.dumps({'packages':[]}))
   with self.assertRaisesRegex(ValueError,'package set mismatch'):read_registry_snapshot_lock(scripts)
if __name__=='__main__':unittest.main()
