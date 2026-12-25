import io,json,struct,tempfile,unittest,zipfile,stat
from pathlib import Path
from unittest.mock import patch
import cli_verifier_spike as s

class SpikeFixtures(unittest.TestCase):
 def test_scope_and_tokenless_environment(self):
  env={'GITHUB_ACTIONS':'true','RUNNER_OS':'Windows','RUNNER_ENVIRONMENT':'github-hosted','GITHUB_REF':'refs/heads/cli-verifier-snappy-spike','GITHUB_REPOSITORY':'paintdrip/relayhush','GITHUB_EVENT_NAME':'push','GITHUB_RUN_ATTEMPT':'1'};s.assert_scope(env,'win32')
  for key,val in [('GITHUB_RUN_ATTEMPT','2'),('RUNNER_ENVIRONMENT','self-hosted'),('GITHUB_REF','refs/heads/main')]:
   with self.assertRaises(s.SpikeError):s.assert_scope(env|{key:val},'win32')
  with tempfile.TemporaryDirectory() as name:
   root=Path(name)/'private';child=s.clean_env({'SystemRoot':r'C:\Windows','PATH':'malicious','GH_TOKEN':'secret','GITHUB_TOKEN':'secret','GH_ENTERPRISE_TOKEN':'secret','GITHUB_ENTERPRISE_TOKEN':'secret','HTTPS_PROXY':'secret','USERPROFILE':'real','SIGSTORE_TUF_ROOT':'evil'},root);self.assertNotIn('secret',str(child));self.assertNotIn('evil',str(child));self.assertNotIn('real',str(child));self.assertEqual(child['GH_PROMPT_DISABLED'],'1');self.assertEqual(child['GH_CONFIG_DIR'],str(root/'config'));self.assertEqual(child['GH_HOST'],'github.com')
 def test_url(self):
  self.assertTrue(s.allowed('https://api.github.com/repos/a/b',True));self.assertTrue(s.allowed('https://release-assets.githubusercontent.com/a?x=1'));self.assertTrue(s.allowed('https://blob.blob.core.windows.net/path?sig=private'))
  for url in ('http://api.github.com/a','https://user@api.github.com/a','https://api.github.com.evil/a','https://abc.blob.core.windows.net.evil/a','https://api.github.com:444/a'):
   self.assertFalse(s.allowed(url))
 def test_output_matching_exact_certificate_and_subject(self):
  p=s.APP;cert={'sourceRepositoryIdentifier':str(p.repo_id),'sourceRepositoryOwnerIdentifier':str(p.owner_id),'buildTrigger':p.event,'runnerEnvironment':'github-hosted','sourceRepositoryVisibilityAtSigning':'public'}
  def make(c=cert,digest=s.TEXT_SHA,stamp='Tlog'):
   return json.dumps([{'verificationResult':{'signature':{'certificate':c},'verifiedTimestamps':[{'type':stamp}],'statement':{'predicateType':'https://slsa.dev/provenance/v1','subject':[{'digest':{'sha256':digest}}]}}}]).encode()
  self.assertTrue(s.verified_output(make(),p,s.TEXT_SHA));self.assertFalse(s.verified_output(make(digest='0'*64),p,s.TEXT_SHA));self.assertFalse(s.verified_output(make(stamp='TimestampAuthority'),p,s.TEXT_SHA))
  for k in cert:self.assertFalse(s.verified_output(make(cert|{k:'wrong'}),p,s.TEXT_SHA))
  f=s.flags(p,'bundle','root','file');self.assertIn(p.identity,f);self.assertIn(p.commit,f);self.assertIn('--deny-self-hosted-runners',f);self.assertNotIn('--no-public-good',f);self.assertIn('--bundle',f)
 def test_archive_exact_members_and_amd64(self):
  exe=bytearray(512);exe[:2]=b'MZ';struct.pack_into('<I',exe,0x3c,0x80);exe[0x80:0x84]=b'PE\x00\x00';struct.pack_into('<H',exe,0x84,0x8664);struct.pack_into('<H',exe,0x98,0x20b);exe=bytes(exe);license=b'fixture'
  def build(extra=False,mode=stat.S_IFREG):
   b=io.BytesIO()
   with zipfile.ZipFile(b,'w') as z:
    for path,raw in [('bin/gh.exe',exe),('LICENSE',license)]+([('../evil',b'x')] if extra else []):
     info=zipfile.ZipInfo(path);info.create_system=3;info.external_attr=(mode|0o600)<<16;z.writestr(info,raw)
   return b.getvalue()
  for raw,positive in [(build(),True),(build(mode=0),True),(build(extra=True),False),(build(mode=stat.S_IFLNK),False)]:
   with patch.multiple(s,CLI_SIZE=len(raw),CLI_SHA=s.sha(raw),EXE_SIZE=len(exe),EXE_SHA=s.sha(exe),LICENSE_SIZE=len(license),LICENSE_SHA=s.sha(license)):
    if positive:self.assertEqual(s.pinned_zip(raw)['bin/gh.exe'],exe)
    else:
     with self.assertRaises(s.SpikeError):s.pinned_zip(raw)
 def test_safe_diagnostic_is_fixed_category_never_raw(self):
  for raw,kind in [(b"Error HTTP 403 https://secret.invalid/?token=PRIVATE", "HTTP_403"),(b"Please run gh auth login SECRET", "AUTH_REQUIRED"),(b"unknown flag: --secret", "UNKNOWN_FLAG"),(b"TUF root initialization failed", "TUF_ROOT"),(b"connection timeout", "NETWORK_TIMEOUT"),(b"certificate verification failed", "CERT_POLICY"),(b"secret bearer abc", "UNKNOWN")]:
   self.assertEqual(s.safe_diagnostic(raw),kind)
 def test_transport_classification(self):
  raw=b'\x05\x10hello'
  info=s.classify_transport('application/x-snappy','identity','https://blob.blob.core.windows.net/a.json.sn?sig=private',raw)
  self.assertEqual(info,('SNAPPY','IDENTITY','JSON_SN','BINARY'));self.assertTrue(s.snappy_transport(info));self.assertNotIn('private',str(info))
  for args in [('application/octet-stream','identity','https://blob.blob.core.windows.net/a.json.sn',raw),('application/x-snappy','gzip','https://blob.blob.core.windows.net/a.json.sn',raw),('application/x-snappy','identity','https://blob.blob.core.windows.net/a.json',raw),('application/x-snappy','identity','https://blob.blob.core.windows.net/a.json.sn',b'\xff\x06\x00\x00sNaPpY')]:
   self.assertFalse(s.snappy_transport(s.classify_transport(*args)))
  self.assertEqual(s.classify_transport('application/vnd.github+json; charset=utf-8','','https://api.github.com/foo',b' {"attestations":[]}'),('JSON','IDENTITY','OTHER','JSON'))
  self.assertEqual(s.classify_transport('secret','secret','https://blob.blob.core.windows.net/secret?sig=secret',b'\x1f\x8b'),('OTHER','OTHER','OTHER','GZIP_MAGIC'))
 def test_strict_json(self):
  self.assertEqual(s.strict_json(b'{"a":1}', 'TEST'),{'a':1})
  for raw in (b'\xff', b'{"a":1,"a":2}', b'{"a":NaN}', b'null extra'):
   with self.assertRaises(s.SpikeError):s.strict_json(raw,'TEST')
 def test_exact_pins(self):
  self.assertEqual(s.CLI_SIZE,15420133);self.assertEqual(s.TEXT_SIZE,8181221);self.assertEqual(s.EXE_SIZE,42445624);self.assertEqual(s.CLI.commit,'2f28d66fec4786d7e0fe6e549407932b73435b81');self.assertEqual(s.APP.commit,'a27f922b5b6585abfff5f4c884fd737a2b9d8c55')
if __name__=='__main__':unittest.main()
