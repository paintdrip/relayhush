import os
import tempfile
from pathlib import Path
import unittest
from build_noffmpeg_windows import *

class BuildPreparationTests(unittest.TestCase):
    def test_strict_host_scope(self):
        env={'GITHUB_ACTIONS':'true','RUNNER_OS':'Windows','RUNNER_ENVIRONMENT':'github-hosted','GITHUB_REF':'refs/heads/media-native-sdk-20261228','GITHUB_EVENT_NAME':'push','GITHUB_RUN_ATTEMPT':'1'}
        scope(env,'win32')
        for k,v in [('RUNNER_ENVIRONMENT','self-hosted'),('GITHUB_RUN_ATTEMPT','2'),('GITHUB_REF','refs/heads/main'),('GITHUB_EVENT_NAME','pull_request')]:
            with self.assertRaises(BuildError):scope(env|{k:v},'win32')
        with self.assertRaises(BuildError):scope(env,'linux')
    def test_clean_env_and_no_sdk_fallback(self):
        env=clean_env({'PATH':'path','GITHUB_TOKEN':'secret','AWS_KEY':'secret','ACTIONS_RUNTIME_TOKEN':'secret','LK_CUSTOM_WEBRTC':'wrong','CXX':'wrong','DEPOT_TOOLS_UPDATE':'1','RUSTFLAGS':'wrong'})
        self.assertNotIn('secret',str(env));self.assertNotIn('wrong',str(env));self.assertEqual(env['DEPOT_TOOLS_UPDATE'],'0');self.assertEqual(env['GIT_TERMINAL_PROMPT'],'0')
    def test_bat_argv_is_fixed_and_rejects_shell_metacharacters(self):
        command=argv_for(['C:/lab/depot/gclient.bat','sync','-D','--no-history'],'cmd.exe')
        self.assertIsInstance(command, str)
        self.assertEqual(command, 'cmd.exe /d /v:off /s /c ""C:/lab/depot/gclient.bat" "sync" "-D" "--no-history""')
        self.assertIn('"path with spaces"', argv_for(['tool.cmd','path with spaces'],'cmd.exe'))
        with self.assertRaises(BuildError):argv_for(['gn.bat','foo&whoami'],'cmd.exe')
        self.assertEqual(argv_for(['git','fetch','x'],'cmd.exe'),['git','fetch','x'])
    def test_error_category_does_not_leak_arbitrary_output(self):
        with tempfile.TemporaryDirectory() as name:
            p=Path(name)/'error';p.write_text('private-token unresolved external symbol xyz');self.assertEqual(error_category(p),'LINK_SYMBOL')
            p.write_text('private-token');self.assertEqual(error_category(p),'UNKNOWN')
            p.write_text('error: bearer secret\nerror: https://example.test/a?token=hidden\nerror: https://example.test/public missing\nfatal error C1083: missing file\n')
            lines=safe_error_lines(p);self.assertEqual(len(lines),2);self.assertNotIn('secret',str(lines));self.assertNotIn('hidden',str(lines));self.assertNotIn('example.test',str(lines))
    def test_exact_pins_and_limits(self):
        for pin in (SDK_SHA,WEBRTC_SHA,DEPOT_SHA,*PINNED_DEPS.values()):self.assertRegex(pin,r'^[0-9a-f]{40}$')
        self.assertEqual(len(PATCHES),4)
if __name__=='__main__':unittest.main()
