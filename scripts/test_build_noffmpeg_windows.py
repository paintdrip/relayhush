import os
import tempfile
from pathlib import Path
import unittest
from build_noffmpeg_windows import *

class BuildPreparationTests(unittest.TestCase):
    def test_native_server_cannot_depend_on_installed_vc_runtime(self):
        os_dll='    KERNEL32.dll\n'
        check_server_crt(os_dll,os_dll)
        for dll in ('VCRUNTIME140.dll','vcruntime140_1.dll','MSVCP140.dll','UCRTBASE.dll',
                    'api-ms-win-crt-runtime-l1-1-0.dll'):
            for left,right in [(dll,os_dll),(os_dll,dll)]:
                with self.assertRaisesRegex(BuildError,'SERVER_.*CRT'):
                    check_server_crt(left,right)


    def test_local_link_input_canonical_variants_never_accept_multifile_or_device(self):
        import build_noffmpeg_windows as b
        expected=r'C:\Program Files\SDK\library.lib'
        for line in ['"'+expected+'"',expected,r'\\?\C:\Program Files\SDK\library.lib']:
            self.assertEqual(b.read_link_input_report((line+'\r\n').encode()),[expected])
        for line in [r'\\host\share\bad.lib',r'\\?\UNC\host\share\bad.lib',
                     r'C:\local\first.obj D:\other\second.obj',r'/DEFAULTLIB:something.lib',
                     r'C:\local\..\bad.lib',r'C:\local\bad*.lib','"C:\\bad.lib" "D:\\other.lib"',
                     r'C:\local\trailing.\bad.lib',expected+' ', ' '+expected,'']:
            with self.assertRaises(b.BuildError):
                b.read_link_input_report((line+'\n').encode())
        counts=b.link_input_report_shapes(('"' + expected + '"\n'+expected+'\n/DEFAULTLIB:do-not-print.lib\n').encode())
        self.assertEqual(counts['quoted_local'],1)
        self.assertEqual(counts['bare_local'],1)
        self.assertEqual(counts['not_local_absolute'],1)
        self.assertNotIn('do-not-print',str(counts))
        self.assertEqual(counts['rejected'][0]['kind'],'linker_option')
        names=b.link_input_report_shapes(b'"libcmt.lib"\n"x:/bad:stream.obj"\n"\\\\unknown\\share\\bad.lib"\n')
        self.assertEqual(names['rejected'][0]['kind'],'bare_filename_or_other')
        self.assertTrue(names['rejected'][0]['runtime_alias_pattern'])
        self.assertEqual(names['rejected'][1]['kind'],'drive_with_invalid_character')
        self.assertNotIn('libcmt.lib',str(names))


    def test_only_exact_natvis_file_option_is_typed_and_counted(self):
        import build_noffmpeg_windows as b
        natvis=r'C:\Program Files\Rust\lib\rustlib\etc\intrinsic.natvis'
        obj=r'D:\work\client.obj'
        raw=('"'+obj+'"\r\n"/NATVIS:'+natvis+'"\r\n').encode('utf-16')
        self.assertEqual(b.read_link_input_rows(raw),[
            {'kind':'file','path':obj},{'kind':'natvis-debugger-visualizer','path':natvis}])
        self.assertEqual(b.read_link_input_report(raw),[obj,natvis])
        self.assertEqual(b.link_input_report_shapes(raw)['natvis_debugger_visualizer'],1)
        for option in ['/NATVIS:'+r'C:\debug\a.obj','/NATVIS:relative.natvis',
                       '/NATVIS:'+r'\\host\share\a.natvis',
                       '/NATVIS:'+r'C:\debug\..\a.natvis',
                       '/NATVIS:'+natvis+' /DEBUG',
                       '/NATVIS:'+natvis+' /NATVIS:'+natvis,
                       '/DEFAULTLIB:'+natvis,'/WHOLEARCHIVE:'+natvis,
                       '/LIBPATH:'+natvis,'/NATVIS:"'+natvis+'"']:
            with self.subTest(),self.assertRaises(b.BuildError):
                b.read_link_input_rows(('"'+option+'"\n').encode())

    def test_rejected_linker_option_diagnostic_only_emits_fixed_vendor_name_and_shape(self):
        import build_noffmpeg_windows as b
        raw=('"'+r'/MANIFESTINPUT:C:\do-not-print\private-file.manifest'+'"\n'+
             '"'+r'/SECRET_TOKEN:C:\do-not-print\private-file.bin'+'"\n').encode()
        facts=b.link_input_report_shapes(raw)
        self.assertEqual(facts['rejected'][0]['known_option'],'MANIFESTINPUT')
        self.assertEqual(facts['rejected'][0]['argument_shape'],'local_absolute')
        self.assertEqual(facts['rejected'][0]['argument_extension'],'manifest')
        self.assertNotIn('known_option',facts['rejected'][1])
        self.assertNotIn('SECRET_TOKEN',str(facts))
        self.assertNotIn('private-file',str(facts))
        self.assertNotIn('do-not-print',str(facts))
        with self.assertRaises(b.BuildError):b.read_link_input_rows(raw)

    def test_absolute_default_library_is_retained_and_typed_not_a_general_switch(self):
        import build_noffmpeg_windows as b
        lib=r'C:\Program Files\MSVC\lib\libcmt.lib'
        raw=('"/DEFAULTLIB:'+lib+'"\r\n"'+lib+'"\r\n').encode('utf-16')
        self.assertEqual(b.read_link_input_rows(raw),[
            {'kind':'default-library','path':lib},{'kind':'file','path':lib}])
        self.assertEqual(b.read_link_input_report(raw),[lib,lib])
        self.assertEqual(b.link_input_report_shapes(raw)['default_library'],1)
        for option in ['/DEFAULTLIB:libcmt.lib','/DEFAULTLIB:'+r'C:\libs\x.obj',
                       '/DEFAULTLIB:'+r'C:\libs\..\x.lib',
                       '/DEFAULTLIB:'+r'\\host\share\x.lib',
                       '/DEFAULTLIB:'+lib+' /DEFAULTLIB:'+lib,
                       '/DEFAULTLIB:"'+lib+'"','/WHOLEARCHIVE:'+lib,'/NODEFAULTLIB:'+lib]:
            with self.subTest(),self.assertRaises(b.BuildError):
                b.read_link_input_rows(('"'+option+'"\n').encode())

    def test_runtime_alias_diagnostic_identifies_only_standard_names_and_counts(self):
        import build_noffmpeg_windows as b
        expected={'root':'msvc','name':'libcmt.lib','relative_path':'lib/secret/path/libcmt.lib'}
        other={'root':'rust-toolchain','name':'vcruntimeprivate-token.lib','relative_path':'secret/path'}
        report=b.runtime_alias_diagnostic('libucrt',[],[expected,other],
                                         [('libucrt','private-member.obj')])
        self.assertEqual(report['alias'],'libucrt')
        self.assertEqual(report['candidate_count'],0)
        self.assertEqual(report['map_member_count'],1)
        self.assertEqual(report['selected_standard_runtime_names'],[{'root':'msvc','name':'libcmt'}])
        self.assertNotIn('secret',str(report))
        self.assertNotIn('private',str(report))
        self.assertNotIn('path',str(report))

    def test_actual_linker_stdout_is_a_single_explicit_rust_diagnostic(self):
        import json
        import msvc_verbose_link as v
        raw=json.dumps({'$message_type':'diagnostic','message':'linker stdout: Searching libraries\n  Searching C:\\SDK\\libucrt.lib:\n    Loaded libucrt.lib(foo.obj)\nFinished searching libraries',
                        'level':'warning','code':{'code':'linker_messages'}}).encode()+b'\n'
        report=v.rust_verbose_diagnostic(raw)
        self.assertIn('Loaded libucrt.lib(foo.obj)',report)
        for bad in (raw+raw,b'{}\n',raw.replace(b'linker_messages',b'other'),raw.replace(b'linker stdout:',b'linker stderr:')):
            with self.assertRaises(v.VerboseLinkError):
                v.rust_verbose_diagnostic(bad)

    def test_verbose_loaded_member_must_correspond_to_exact_current_search_library(self):
        import msvc_verbose_link as v
        text='Searching libraries\n  Searching C:\\SDK\\libucrt.lib:\n    Found _foo\n      Loaded libucrt.lib(foo.obj)\n  Searching D:\\MSVC\\libcmt.lib:\n    Loaded libcmt.lib(start.obj)\nFinished searching libraries'
        facts=v.verbose_link_facts(text)
        self.assertEqual(facts['libraries'],2)
        self.assertEqual(facts['loaded_events'],2)
        self.assertEqual(facts['unmatched_loaded'],0)
        self.assertEqual(facts['standard_runtime_loaded'],{'libcmt':1,'libucrt':1})
        self.assertNotIn('foo.obj',str(facts));self.assertNotIn('C:',str(facts))
        bad=text.replace('libucrt.lib(foo.obj)','wrong.lib(foo.obj)')
        self.assertEqual(v.verbose_link_facts(bad)['unmatched_loaded'],1)

    def test_runtime_search_map_binding_requires_unique_actual_searched_path(self):
        import msvc_verbose_link as v
        path=r'C:\SDK\libucrt.lib'
        text='Searching '+path+':\nSearching '+path+':\nFinished searching libraries'
        mapped='0001 00000000 public libucrt:foo.obj\n0001 00000001 other libucrt:bar.obj'
        expected=v.runtime_search_candidates(text,mapped,[])
        self.assertEqual(expected,[{'alias':'libucrt','path':path,'members':['bar.obj','foo.obj']}])
        with self.assertRaises(v.VerboseLinkError):
            v.runtime_search_candidates(text+'\nSearching D:\\SDK\\libucrt.lib:',mapped,[])
        with self.assertRaises(v.VerboseLinkError):
            v.runtime_search_candidates(text,mapped,[r'D:\SDK\libucrt.lib'])
        with self.assertRaises(v.VerboseLinkError):
            v.runtime_search_candidates('Searching C:\\SDK\\another.lib:',mapped,[])

    def test_mapped_archive_members_must_be_unique_actual_member_names(self):
        import msvc_verbose_link as v
        raw=b'C:\\vendor\\foo.obj\nD:/vendor/bar.obj\nother.obj\n'
        receipt=v.archive_member_receipt(raw,['bar.obj','foo.obj'])
        self.assertEqual(receipt['member_count'],3)
        self.assertEqual(receipt['matched_member_count'],2)
        self.assertEqual(receipt['raw_listing_sha256'],__import__('hashlib').sha256(raw).hexdigest())
        with self.assertRaises(v.VerboseLinkError):
            v.archive_member_receipt(raw,['missing.obj'])
        with self.assertRaises(v.VerboseLinkError):
            v.archive_member_receipt(raw+b'foo.obj\n',['foo.obj'])

    def test_full_archive_member_projection_keeps_all_entries_and_map_match_only(self):
        import msvc_verbose_link as v
        raw=b'C:\\vendor\\foo.obj\nD:/vendor/another.obj\n'
        projection=v.archive_member_projection(raw,['foo.obj'])
        self.assertEqual(len(projection['ordered_member_identities']),2)
        self.assertEqual(projection['ordered_member_identities'][0]['matched_map_member'],'foo.obj')
        self.assertNotIn('matched_map_member',projection['ordered_member_identities'][1])
        self.assertNotIn('vendor',str(projection))
        with self.assertRaises(v.VerboseLinkError):
            v.archive_member_projection(raw,['missing.obj'])

    def test_cargo_verbose_capture_from_only_exact_final_bin(self):
        import json
        import msvc_verbose_link as v
        compiler={'message':'linker stdout: Searching libraries\nFinished searching libraries',
                  'level':'warning','code':{'code':'linker_messages'}}
        row={'reason':'compiler-message','target':{'name':'relayhush-desktop','kind':['bin']},'message':compiler}
        wrong={**row,'target':{'name':'another','kind':['bin']}}
        raw=(json.dumps(wrong)+'\n'+json.dumps(row)+'\n').encode()
        self.assertIn('Searching libraries',v.rust_verbose_diagnostic(raw,cargo_target='relayhush-desktop'))
        with self.assertRaises(v.VerboseLinkError):
            v.rust_verbose_diagnostic(raw,cargo_target='relayhush-server')
        with self.assertRaises(v.VerboseLinkError):
            v.rust_verbose_diagnostic(raw+json.dumps(row).encode()+b'\n',cargo_target='relayhush-desktop')

    def test_strict_host_scope(self):
        env={'GITHUB_ACTIONS':'true','RUNNER_OS':'Windows','RUNNER_ENVIRONMENT':'github-hosted','GITHUB_REF':'refs/heads/media-native-sdk-20261228','GITHUB_EVENT_NAME':'push','GITHUB_RUN_ATTEMPT':'1'}
        scope(env,'win32')
        for k,v in [('RUNNER_ENVIRONMENT','self-hosted'),('GITHUB_RUN_ATTEMPT','2'),('GITHUB_REF','refs/heads/main'),('GITHUB_EVENT_NAME','pull_request')]:
            with self.assertRaises(BuildError):scope(env|{k:v},'win32')
        with self.assertRaises(BuildError):scope(env,'linux')
    def test_ordinary_archive_diagnostic_scope_is_separate_and_exact(self):
        import build_noffmpeg_windows as b
        sha='1'*40;env={'GITHUB_ACTIONS':'true','RUNNER_OS':'Windows','RUNNER_ENVIRONMENT':'github-hosted','GITHUB_REPOSITORY':'paintdrip/relayhush','GITHUB_EVENT_NAME':'pull_request','GITHUB_RUN_ATTEMPT':'1','GITHUB_ACTOR':'paintdrip','GITHUB_HEAD_REF':b.ORDINARY_ARCHIVE_BRANCH,'GITHUB_BASE_REF':'main','EXPECTED_DIAGNOSTIC_SHA':sha}
        event={'repository':{'full_name':'paintdrip/relayhush'},'pull_request':{'head':{'repo':{'full_name':'paintdrip/relayhush'},'ref':b.ORDINARY_ARCHIVE_BRANCH,'sha':sha},'base':{'ref':'main'}}}
        b.archive_diagnostic_scope(env,'win32',event,sha)
        for k,v in [('GITHUB_EVENT_NAME','push'),('GITHUB_HEAD_REF',b.FINAL_REF),('GITHUB_RUN_ATTEMPT','2'),('GITHUB_ACTOR','not-owner'),('EXPECTED_DIAGNOSTIC_SHA','2'*40)]:
            with self.assertRaises(b.BuildError):b.archive_diagnostic_scope(dict(env,**{k:v}),'win32',event,sha)
        with self.assertRaises(b.BuildError):b.scope(env,'win32',final_mode=True)
        with self.assertRaises(b.BuildError):b.archive_diagnostic_scope(env,'linux',event,sha)
        flow=(Path(__file__).resolve().parents[1]/'.github/workflows/native-custom-archive-diagnostic.yml').read_text(encoding='utf-8')
        self.assertIn('timeout-minutes: 75',flow);self.assertNotIn('uses: actions/upload-artifact',flow);self.assertNotIn('contents: write',flow)
    def test_clean_env_and_no_sdk_fallback(self):
        env=clean_env({'PATH':'path','GITHUB_TOKEN':'secret','AWS_KEY':'secret','ACTIONS_RUNTIME_TOKEN':'secret','GITHUB_OUTPUT':'secret','GITHUB_ENV':'secret','GITHUB_PATH':'secret','GITHUB_STEP_SUMMARY':'secret','LK_CUSTOM_WEBRTC':'wrong','CXX':'wrong','DEPOT_TOOLS_UPDATE':'1','RUSTFLAGS':'wrong'})
        self.assertNotIn('secret',str(env));self.assertNotIn('wrong',str(env));self.assertEqual(env['DEPOT_TOOLS_UPDATE'],'0');self.assertEqual(env['GIT_TERMINAL_PROMPT'],'0')
    def test_ambient_cargo_build_directory_is_removed(self):
        env=clean_env({'CARGO_BUILD_BUILD_DIR':'wrong','cargo_build_target_dir':'elsewhere','PATH':'system'})
        self.assertNotIn('CARGO_BUILD_BUILD_DIR',env)
        self.assertNotIn('cargo_build_target_dir',env)
    def test_pinned_gn_context_shared_generation_and_independent_query(self):
        import build_noffmpeg_windows as b, os
        env=b.gn_build_environment(b.clean_env({'PATH':'system','GH_TOKEN':'do-not-forward'}),Path('depot'),Path('vs2022'))
        self.assertEqual(env['PATH'],'depot'+os.pathsep+'system')
        self.assertEqual(env['DEPOT_TOOLS_WIN_TOOLCHAIN'],'0');self.assertEqual(env['GYP_MSVS_VERSION'],'2022')
        self.assertEqual(env['GYP_MSVS_OVERRIDE_PATH'],'vs2022');self.assertNotIn('GH_TOKEN',env)
    def test_gpui_shader_overrides_cannot_enter_reviewed_final_build(self):
        env=clean_env({'GPUI_FXC_PATH':'arbitrary','gpui_shaders_dir':'outside','PATH':'system'})
        self.assertNotIn('GPUI_FXC_PATH',env);self.assertNotIn('gpui_shaders_dir',env)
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
    def test_zero_commit_timestamp_reproduces_exact_lld_error_and_source_clock_is_pinned(self):
        self.assertEqual(chromium_monthly_timestamp(0),-2142000)
        # Chromium documented example 2016-02-08 05:00 -> Feb 7 05:00 UTC.
        stamp=int(datetime.datetime(2016,2,8,5,tzinfo=datetime.timezone.utc).timestamp())
        expected=int(datetime.datetime(2016,2,7,5,tzinfo=datetime.timezone.utc).timestamp())
        self.assertEqual(chromium_monthly_timestamp(stamp),expected)
        self.assertEqual(pinned_commit_clock(f'{WEBRTC_SHA} {stamp}\n'),stamp)
        for wrong in (f'{WEBRTC_SHA} 0',f'{WEBRTC_SHA} -1',f'{WEBRTC_SHA} 4294967296',f'{"0"*40} {stamp}',f'{WEBRTC_SHA} {stamp} extra'):
            with self.assertRaisesRegex(BuildError,'SOURCE_COMMIT_CLOCK_INVALID'):pinned_commit_clock(wrong)
    def test_generated_lastchange_requires_source_revision_year_and_exact_epoch(self):
        stamp=1778518470;valid=f'LASTCHANGE={WEBRTC_SHA}\nLASTCHANGE_YEAR=2026\n'
        verify_lastchange_contents(valid,str(stamp),stamp)
        for revision,clock in ((valid,'0'),(valid,str(stamp+1)),(valid.replace('2026','1970'),str(stamp)),(valid.replace(WEBRTC_SHA,'0'*40),str(stamp))):
            with self.assertRaisesRegex(BuildError,'LASTCHANGE_'):verify_lastchange_contents(revision,clock,stamp)
        self.assertNotIn('BASE_COMMIT_HASH',clean_env({'BASE_COMMIT_HASH':'wrong','BASE_COMMIT_SUBMISSION_MS':'wrong'}))
        self.assertNotIn('BASE_COMMIT_SUBMISSION_MS',clean_env({'BASE_COMMIT_SUBMISSION_MS':'wrong'}))
    def test_generated_link_timestamp_must_match_source_quantization_before_ninja(self):
        with tempfile.TemporaryDirectory() as name:
            out=Path(name);ninja=out/'protoc.ninja';ninja.write_text('ldflags = /TIMESTAMP:1770000000 /OPT:REF')
            self.assertEqual(check_generated_link_timestamps(out,1770000000),1)
            for value in ('-2142000','4294967296','1770000001','abc'):
                ninja.write_text('ldflags = /TIMESTAMP:'+value+' /OPT:REF')
                with self.assertRaisesRegex(BuildError,'NINJA_LINK_TIMESTAMP'):check_generated_link_timestamps(out,1770000000)
            ninja.write_text('ldflags = /OPT:REF')
            with self.assertRaisesRegex(BuildError,'NINJA_LINK_TIMESTAMP'):check_generated_link_timestamps(out,1770000000)
    def test_protoc_actual_pe_header_must_have_exact_timestamp(self):
        with tempfile.TemporaryDirectory() as name:
            path=Path(name)/'protoc.exe';data=bytearray(128);data[:2]=b'MZ';struct.pack_into('<I',data,60,64);data[64:68]=b'PE\0\0';struct.pack_into('<HHI',data,68,0x8664,1,1770000000);path.write_bytes(data)
            self.assertEqual(check_protoc_pe_timestamp(path,1770000000),1770000000)
            for bad in (0,1770000001,0xffffffff):
                struct.pack_into('<I',data,72,bad);path.write_bytes(data)
                with self.assertRaisesRegex(BuildError,'PROTOC_PE_TIMESTAMP'):check_protoc_pe_timestamp(path,1770000000)
    def test_symbol_origin_candidates_are_only_real_sources_inside_pinned_tree(self):
        with tempfile.TemporaryDirectory() as name:
            root=Path(name);src=root/'src';out=src/'out';out.mkdir(parents=True)
            (src/'modules').mkdir();(src/'modules/a.cc').write_text('public source A');(src/'modules/b.cc').write_text('public source B')
            (root/'private.cc').write_text('outside tree')
            (out/'objects.ninja').write_text('build obj/a/candidate.obj: cxx ../modules/a.cc\nbuild obj/b/candidate.obj: cxx ../modules/b.cc\nbuild obj/x/candidate.obj: cxx ../../private.cc\nbuild obj/other.obj: cxx ../modules/b.cc\n')
            origins=source_origin_candidates(out,src,{'candidate.obj'})
            self.assertEqual(origins,{'candidate.obj':['modules/a.cc','modules/b.cc']})
    def test_g722_pinned_patch_rejects_modified_patch_and_source(self):
        with tempfile.TemporaryDirectory() as name:
            root=Path(name).resolve();patch=root/'no-g722-builtins.patch';patch.write_bytes(b'changed or unreviewed patch')
            with self.assertRaisesRegex(BuildError,'G722_PATCH_HASH'):verified_g722_patch_bytes(patch)
            source=root/'api/audio_codecs/BUILD.gn';source.parent.mkdir(parents=True);source.write_text('unreviewed')
            with self.assertRaisesRegex(BuildError,'G722_SOURCE_PRE_HASH'):verify_g722_source_files(root,post=False)
    def test_candidate_ice_address_inventory_is_private_and_never_uses_external_network(self):
        self.assertEqual(local_candidate_ips('10.0.0.7\n172.31.0.8\n192.168.1.3\n8.8.8.8\n169.254.1.2\n10.0.0.7\n'),
                         ['10.0.0.7','127.0.0.1','172.31.0.8','192.168.1.3'])
        with self.assertRaisesRegex(BuildError,'CANDIDATE_IPV4_INVENTORY_INVALID'):local_candidate_ips('10.0.0.7\nunexpected output')
    def test_exact_final_self_check_rejects_missing_false_or_duplicate_flavor_markers(self):
        lines=['Relayhush 0.2.0 | native voice compiled: true | OS: windows | no devices accessed','Screen policy: software VP8 <=720p30 requested; not proof of an FFmpeg-free SDK.','Subscriber-local voice/stream gain compiled: true','Headset-only native policy compiled: true','Headset fixed input gain policy compiled: true','GPUI workbench compiled: true','Windows GPUI D3D11 renderer selected: true','Windows native DX12 renderer compiled: false','isolated media evidence compiled: true']
        check_final_self_check('\r\n'.join(lines))
        for index in range(len(lines)):
            with self.assertRaises(BuildError):check_final_self_check('\n'.join(line for i,line in enumerate(lines) if i!=index))
            with self.assertRaises(BuildError):check_final_self_check('\n'.join(lines+[lines[index]]))
        for marker in ('native voice compiled: true','Subscriber-local voice/stream gain compiled: true','Headset-only native policy compiled: true','Headset fixed input gain policy compiled: true','GPUI workbench compiled: true','Windows GPUI D3D11 renderer selected: true','isolated media evidence compiled: true'):
            with self.assertRaises(BuildError):check_final_self_check('\n'.join(lines).replace(marker,marker.replace('true','false')))
        with self.assertRaises(BuildError):check_final_self_check('\n'.join(lines).replace('0.2.0','0.1.0'))
        with self.assertRaises(BuildError):check_final_self_check("\n".join(lines).replace("DX12 renderer compiled: false","DX12 renderer compiled: true"))
    def test_exact_msvc_link_input_rsp_rejects_nonabsolute_unc_unquoted_and_binary(self):
        names=[r'C:\Program Files\Microsoft VS\lib\libcmt.lib',r'D:\a\candidate\example.obj']
        raw=('\r\n'.join('"'+v+'"' for v in names)+'\r\n').encode()
        self.assertEqual(read_link_input_report(raw),names)
        self.assertEqual(read_link_input_report(('\r\n'.join('"'+v+'"' for v in names)+'\r\n').encode('utf-16')),names)
        for bad in (b'',b'local.obj',b'"local.obj"\n',b'"\\\\host\\share\\x.lib"\n',b'"C:relative.lib"\n',b'MZ\x00',b'/DEFAULTLIB:libcmt.lib'):
            with self.assertRaises((BuildError,UnicodeError)):read_link_input_report(bad)
    def test_actual_link_rsp_alias_must_resolve_one_exact_installed_library(self):
        with tempfile.TemporaryDirectory() as name:
            folder=Path(name).resolve();msvc=folder/'msvc';sdk=folder/'sdk';msvc.mkdir();sdk.mkdir()
            lib=msvc/'libcmt.lib';lib.write_bytes(b'actual selected SDK CRT')
            another=sdk/'kernel32.lib';another.write_bytes(b'actual selected import lib')
            outsider=folder/'libcmt.lib';outsider.write_bytes(b'outside selected installed roots')
            unknown=folder/'native-wrapper.lib';unknown.write_bytes(b'not toolchain')
            roots={'msvc':msvc,'windows-sdk':sdk}
            text=' 0001:00000000 symbol 0000000000000000 f LIBCMT:exe_main.obj\n'
            result=link_input_records([str(lib),str(another),str(unknown)],roots,text,desktop=True)
            link_input_records([str(lib)],roots,text,desktop=False)
            with self.assertRaisesRegex(BuildError,'STATIC_SERVER_RUNTIME_OBJECTS'):
                link_input_records([str(another)],roots,'no mapped static runtime',desktop=False)
            self.assertEqual(result['map_runtime_alias_bindings'][0]['input']['sha256'],sha(lib))
            self.assertEqual(result['map_runtime_alias_bindings'][0]['input']['relative_path'],'libcmt.lib')
            self.assertEqual(result['map_runtime_alias_bindings'][0]['members'],['exe_main.obj'])
            self.assertEqual(result['unclassified_library_input_count'],1)
            self.assertNotIn(str(folder),str(result))
            with self.assertRaisesRegex(BuildError,'OUTSIDE_VERIFIED_ROOTS'):link_input_records([str(outsider)],roots,text,desktop=True)
            with self.assertRaisesRegex(BuildError,'ALIAS_INPUT_NOT_UNIQUE_OR_ABSENT'):link_input_records([str(another)],roots,text,desktop=True)
            duplicate=sdk/'libcmt.lib';duplicate.write_bytes(b'other library')
            with self.assertRaisesRegex(BuildError,'ALIAS_INPUT_NOT_UNIQUE_OR_ABSENT'):link_input_records([str(lib),str(duplicate)],roots,text,desktop=True)
            with self.assertRaisesRegex(BuildError,'STATIC_DESKTOP_RUNTIME_OBJECTS'):link_input_records([str(another)],roots,'no mapped static runtime',desktop=True)
    def test_host_rtc_transport_is_never_run_without_proven_isolation(self):
        import json
        with tempfile.TemporaryDirectory() as name:
            root=Path(name).resolve();(root/'evidence').mkdir()
            class ForbiddenRunner:
                def run(self,*args,**kwargs):raise AssertionError('host RTC must not execute')
            runner=ForbiddenRunner();runner.root=root
            run_candidate_opus_loopback(runner,root,[],[])
            data=json.loads((root/'evidence/native_rtp_isolation.json').read_text())
            self.assertEqual(data['status'],'blocked-unverified-windows-network-isolation')
            self.assertIs(data['executed'],False)
    def test_child_git_keeps_exact_tracked_lf_bytes_and_removes_ambient_config(self):
        env={'PATH':'path','GIT_CONFIG_COUNT':'3','GIT_CONFIG_KEY_0':'core.autocrlf','GIT_CONFIG_VALUE_0':'true','GIT_CONFIG_KEY_1':'core.longpaths','GIT_CONFIG_VALUE_1':'false','GIT_CONFIG_KEY_2':'credential.helper','GIT_CONFIG_VALUE_2':'unreviewed'}
        result=clean_env(env)
        self.assertEqual({k:v for k,v in result.items() if k.startswith('GIT_CONFIG_')},{'GIT_CONFIG_COUNT':'2','GIT_CONFIG_KEY_0':'core.longpaths','GIT_CONFIG_VALUE_0':'true','GIT_CONFIG_KEY_1':'core.autocrlf','GIT_CONFIG_VALUE_1':'false'})
        self.assertNotIn('unreviewed',str(result))
    def test_exact_pins_and_limits(self):
        for pin in (SDK_SHA,WEBRTC_SHA,DEPOT_SHA,*PINNED_DEPS.values()):self.assertRegex(pin,r'^[0-9a-f]{40}$')
        self.assertEqual(len(PATCHES),4)
if __name__=='__main__':unittest.main()
