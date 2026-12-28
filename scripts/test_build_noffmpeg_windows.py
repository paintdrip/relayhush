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
    def test_gn_uses_real_deps_tool_not_unbootstrapped_depot_wrapper(self):
        with tempfile.TemporaryDirectory() as name:
            src=Path(name); win=src/'buildtools/win'; (win/'gn').mkdir(parents=True)
            (win/'gn.bat').write_text('must not run'); (src/'gn.exe').write_bytes(b'MZspoof')
            with self.assertRaisesRegex(BuildError,'GN_DEPS_TOOL_MISSING'):synced_gn(src)
            legacy=win/'gn.exe'; legacy.write_bytes(b'MZlegacy')
            self.assertEqual(synced_gn(src),legacy.resolve())
            nested=win/'gn/gn.exe'; nested.write_bytes(b'MZpreferred')
            self.assertEqual(synced_gn(src),nested.resolve())
            nested.write_bytes(b'not windows')
            with self.assertRaisesRegex(BuildError,'GN_NOT_PE'):synced_gn(src)
    def test_gn_runtime_requires_matching_deps_revision(self):
        self.assertEqual(gn_revision('2394 (3357c4f51b1a)'), '3357c4f51b1a')
        for wrong in ('2394','2394 (123456789abc)','git_revision:3357c4f51b1a foo'):
            with self.assertRaisesRegex(BuildError,'GN_VERSION_PIN_MISMATCH'):gn_revision(wrong)
    def test_inspectors_require_reviewed_program_files_pair_not_path_or_chromium(self):
        import struct
        with tempfile.TemporaryDirectory() as name:
            program=Path(name); bin=program/'LLVM/bin';bin.mkdir(parents=True)
            data=bytearray(128);data[:2]=b'MZ';struct.pack_into('<I',data,60,64);data[64:68]=b'PE\0\0';struct.pack_into('<H',data,68,0x8664)
            (program/'llvm-ar.exe').write_bytes(data)
            with self.assertRaisesRegex(BuildError,'INSPECTOR_MISSING'):inspector_paths(program)
            ar=bin/'llvm-ar.exe';nm=bin/'llvm-nm.exe';ar.write_bytes(data);nm.write_bytes(data)
            self.assertEqual(inspector_paths(program),(ar.resolve(),nm.resolve()))
            struct.pack_into('<H',data,68,0xaa64);nm.write_bytes(data)
            with self.assertRaisesRegex(BuildError,'INSPECTOR_NOT_X64_PE'):inspector_paths(program)
    def test_inspector_version_matches_reviewed_image(self):
        self.assertEqual(llvm_inspector_version('LLVM (http://llvm.org/):\n  LLVM version 20.1.8\n  Optimized build.\n'),'20.1.8')
        for wrong in ('LLVM version 20.1.9','LLVM version 20.1.8-dev','bogus version 20.1.8','LLVM version 20.1.80'):
            with self.assertRaisesRegex(BuildError,'INSPECTOR_VERSION_MISMATCH'):llvm_inspector_version(wrong)
    def test_coff_probe_is_real_x64_symbol_table_not_a_string_scan(self):
        import struct
        payload=coff_probe_object([('opus_encode',1,2),('vpx_codec_rh',1,2),('probe_local',1,3),('probe_undefined',0,2)])
        machine,sections,_,offset,count,_,_=struct.unpack_from('<HHIIIHH',payload)
        self.assertEqual((machine,sections,count),(0x8664,1,4))
        strings=payload[offset+18*count:]
        self.assertEqual(struct.unpack_from('<I',strings)[0],len(strings))
        observed=[]
        for i in range(count):
            zero,long_offset,value,section,kind,storage,aux=struct.unpack_from('<IIIhHBB',payload,offset+18*i)
            self.assertEqual((zero,value,aux),(0,0,0))
            symbol=strings[long_offset:].split(b'\0',1)[0].decode('ascii')
            observed.append((symbol,section,storage))
        self.assertEqual(observed,[('opus_encode',1,2),('vpx_codec_rh',1,2),('probe_local',1,3),('probe_undefined',0,2)])
    def test_inspector_diagnostics_fail_closed_even_when_exit_zero(self):
        with self.assertRaisesRegex(review.ReviewError,'inspector diagnostics'):
            review.run_tool(Path(sys.executable),'-c','import sys; print("opus_encode"); print("unknown member",file=sys.stderr)')
    def test_exact_pins_and_limits(self):
        for pin in (SDK_SHA,WEBRTC_SHA,DEPOT_SHA,*PINNED_DEPS.values()):self.assertRegex(pin,r'^[0-9a-f]{40}$')
        self.assertEqual(len(PATCHES),4)
if __name__=='__main__':unittest.main()
