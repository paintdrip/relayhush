import sys
import unittest
from pathlib import Path
from verify_noffmpeg import *

class EvidenceTests(unittest.TestCase):
    def test_exact_args(self):
        valid='\n'.join(f'{k} = {v}' for k,v in EXPECTED.items())
        check_args(valid)
        for name,value in [('rtc_use_h264','true'),('rtc_use_h265','true'),('rtc_include_opus','false')]:
            with self.assertRaises(ReviewError):check_args(valid.replace(name+' = '+EXPECTED[name],name+' = '+value))
        with self.assertRaises(ReviewError):check_args(valid+'\nrtc_use_h264 = false')
    def test_full_gn_json_traverses_only_exact_production_closure(self):
        import json
        opus='//third_party/opus:opus';vp8='//modules/video_coding:webrtc_vp8';vpx='//third_party/libvpx:libvpx'
        data={'//:default':{'type':'group','deps':[opus,vp8]},opus:{'type':'static_library','deps':[],'sources':['//third_party/opus/src/audio.c']},vp8:{'type':'source_set','deps':[vpx],'sources':['//modules/video_coding/vp8.cc']},vpx:{'type':'static_library','deps':[]},'//api/audio_codecs/g722:unused':{'type':'source_set','sources':['//api/audio_codecs/g722/decoder.cc']}}
        text='\n'.join([opus,vp8,vpx])
        self.assertEqual(verify_gn_json_closure(json.dumps(data),text),{'//:default',opus,vp8,vpx})
        for wrong in [text+'\n//x:extra',text.replace(vpx,''),text+'\n'+opus]:
            with self.assertRaises(ReviewError):verify_gn_json_closure(json.dumps(data),wrong)
        missing={k:v for k,v in data.items() if k!=vpx}
        with self.assertRaises(ReviewError):verify_gn_json_closure(json.dumps(missing),text)
        for attribute in ('sources','public','inputs'):
            bad={**data,vp8:{**data[vp8],attribute:['//api/audio_codecs/g722/decoder.h']}}
            with self.assertRaises(ReviewError):verify_gn_json_closure(json.dumps(bad),text)
        with self.assertRaises(ReviewError):verify_gn_json_closure('{"//:default":{},"//:default":{}}',text)
    def test_positive_and_negative_evidence(self):
        graph='//third_party/opus:opus\n//third_party/libvpx:libvpx\n//modules/video_coding:webrtc_vp8\n//api/video_codecs:video_encoder_factory_template_open_h264_adapter'
        check_graph(graph)
        with self.assertRaises(ReviewError): check_graph(graph+'\n//third_party/ffmpeg:ffmpeg')
        with self.assertRaises(ReviewError): check_graph('//third_party/opus:opus')
        check_objects('opus_encoder.obj\nvp8_encoder.obj\nh264_decoder_impl.obj')
        with self.assertRaises(ReviewError):check_objects('opus_encoder.obj\nvp8_encoder.obj\nopenh264.obj')
        check_symbols('opus_encode\nvpx_codec_vp8_cx')
        with self.assertRaises(ReviewError):check_symbols('opus_encode\nvpx_codec_vp8_cx\navcodec_send_packet')
        check_map('C:/work/out-rh-noffmpeg/webrtc.lib:opus_encode\nC:/work/out-rh-noffmpeg/webrtc.lib:vp8_encoder')
        with self.assertRaises(ReviewError):check_map('webrtc.lib:opus_encode\nwebrtc.lib:vp8_encoder\nlibavcodec.lib')
        check_imports('KERNEL32.dll\nWS2_32.dll')
        with self.assertRaises(ReviewError):check_imports('avcodec-61.dll')
        check_license('# webrtc\n# opus\n# libvpx')
        with self.assertRaises(ReviewError):check_license('# webrtc\n# opus\n# libvpx\n# ffmpeg')
    def test_actual_official_windows_ninja_is_rejected_if_available(self):
        root=Path(__file__).resolve().parents[2]/'relayhush-license-audit'
        if not (root/'webrtc.ninja').is_file():self.skipTest('original audited artifact not present')
        with self.assertRaises(ReviewError):check_ninja((root/'webrtc.ninja').read_text())
        with self.assertRaises(ReviewError):check_args((root/'args.gn').read_text())
        with self.assertRaises(ReviewError):check_license((root/'LICENSE.md').read_text())
    def test_symbol_diagnostic_preserves_rejection_and_reports_only_bounded_public_identifiers(self):
        text='C:\\worker\\private-token\\candidate.obj:\n00000000 T opus_encode\n00000000 T vpx_codec_vp8\n00000010 T ?OpenH264Probe@@YAXXZ\n00000020 T av_malloc\n'
        total,rows=forbidden_symbol_findings(text)
        self.assertEqual(total,2)
        self.assertEqual([row['identifier'] for row in rows],['?OpenH264Probe@@YAXXZ','av_malloc'])
        self.assertEqual([row['member'] for row in rows],['candidate.obj','candidate.obj'])
        self.assertNotIn('private-token',str(rows))
        self.assertTrue(all(len(row['identifier_sha256'])==64 for row in rows))
        with self.assertRaises(ReviewError):check_symbols(text)
        too_many='candidate.obj:\n'+'\n'.join('00000000 T av_frame_test'+str(i) for i in range(50))
        total,rows=forbidden_symbol_findings(too_many)
        self.assertEqual(total,50);self.assertEqual(len(rows),24)
        total,rows=forbidden_symbol_findings('candidate.obj:\n00000000 T ../private-avcodec/path')
        self.assertEqual(total,1);self.assertEqual(rows[0]['identifier'],'<redacted>')
        self.assertNotIn('private-',str(rows))
    def test_exact_six_msvc_codec_list_symbols_require_actual_member_and_demangle(self):
        # These are the six exact hosted raw strings; independent LLVM demangle
        # and exact official source verification establish only these meanings.
        raw_names = ["?GetAudioCodecsForAnswer@CodecVendor@webrtc@@AEBA?AVCodecList@2@AEBW4RtpTransceiverDirection@2@0@Z","?GetAudioCodecsForOffer@CodecVendor@webrtc@@AEBA?AVCodecList@2@AEBW4RtpTransceiverDirection@2@@Z","?GetVideoCodecsForAnswer@CodecVendor@webrtc@@AEBA?AVCodecList@2@AEBW4RtpTransceiverDirection@2@0@Z","?GetVideoCodecsForOffer@CodecVendor@webrtc@@AEBA?AVCodecList@2@AEBW4RtpTransceiverDirection@2@@Z","?audio_sendrecv_codecs@CodecVendor@webrtc@@QEBA?AVCodecList@2@XZ","?video_sendrecv_codecs@CodecVendor@webrtc@@QEBA?AVCodecList@2@XZ"]
        human_names = ["private: class webrtc::CodecList __cdecl webrtc::CodecVendor::GetAudioCodecsForAnswer(enum webrtc::RtpTransceiverDirection const &, enum webrtc::RtpTransceiverDirection const &) const","private: class webrtc::CodecList __cdecl webrtc::CodecVendor::GetAudioCodecsForOffer(enum webrtc::RtpTransceiverDirection const &) const","private: class webrtc::CodecList __cdecl webrtc::CodecVendor::GetVideoCodecsForAnswer(enum webrtc::RtpTransceiverDirection const &, enum webrtc::RtpTransceiverDirection const &) const","private: class webrtc::CodecList __cdecl webrtc::CodecVendor::GetVideoCodecsForOffer(enum webrtc::RtpTransceiverDirection const &) const","public: class webrtc::CodecList __cdecl webrtc::CodecVendor::audio_sendrecv_codecs(void) const","public: class webrtc::CodecList __cdecl webrtc::CodecVendor::video_sendrecv_codecs(void) const"]
        raw='codec_vendor.obj:\n'+'\n'.join('00000000 T '+name for name in raw_names)+'\nopus.obj:\n00000000 T opus_encode\nvp8.obj:\n00000000 T vpx_codec_vp8\n'
        human='codec_vendor.obj:\n'+'\n'.join('00000000 T '+name for name in human_names)
        proof=verify_codec_list_demangle(raw,human)
        self.assertEqual(proof,frozenset(raw_names))
        check_symbols(raw,reviewed=proof)
        with self.assertRaises(ReviewError):check_symbols(raw)
        with self.assertRaises(ReviewError):verify_codec_list_demangle(raw.replace('codec_vendor.obj','unrelated.obj'),human)
        with self.assertRaises(ReviewError):verify_codec_list_demangle(raw,human.replace('webrtc::CodecList','FFmpeg::AVCodecList',1))
        with self.assertRaises(ReviewError):verify_codec_list_demangle(raw,human.replace(human_names[0],human_names[1],1))
        for bad in ['avcodec_send_packet','avutil_version','av_malloc','WelsCreateSVCEncoder','av_frame_alloc','AVCodecList','?Fake@CodecVendor@webrtc@@AEBA?AVCodecList@2@XZ',raw_names[0]+'Suffix']:
            with self.assertRaises(ReviewError):check_symbols(raw+'\ncodec_vendor.obj:\n00000000 T '+bad,reviewed=proof)
        with self.assertRaises(ReviewError):check_symbols(raw+'\nother.obj:\n00000000 T '+raw_names[0],reviewed=proof)
        # Exact namespace/class return type on an already reviewed undefined
        # reference is safe; actual undefined FFmpeg C APIs still reject.
        undefined='consumer.obj:\n                 U '+raw_names[0]+'\n                 U malloc\n'
        check_undefined_symbols(undefined,reviewed=proof)
        for bad in ['avcodec_open2','av_free','AVCodecList','WelsCreateSVCEncoder',raw_names[0]+'Extra']:
            with self.assertRaises(ReviewError):check_undefined_symbols(undefined+'                 U '+bad,reviewed=proof)
        good_map='webrtc.lib:opus_encode\nwebrtc.lib:vp8_encoder\n 0001:00000000 '+raw_names[0]+' 0000000000000000 f webrtc:codec_vendor.obj\n'
        check_map(good_map,reviewed=proof)
        with self.assertRaises(ReviewError):check_map(good_map.replace('webrtc:codec_vendor.obj','otherlib:codec_vendor.obj'),reviewed=proof)
        with self.assertRaises(ReviewError):check_map(good_map.replace('webrtc:codec_vendor.obj','webrtc:wrong.obj'),reviewed=proof)
        with self.assertRaises(ReviewError):check_map(good_map+'libavcodec.lib',reviewed=proof)
        with self.assertRaises(ReviewError):check_imports('avcodec-61.dll')
        with self.assertRaises(ReviewError):check_license('# webrtc\n# opus\n# libvpx\n# ffmpeg')
    def test_pinned_cargo_v2_nested_release_package_artifact_is_not_legacy_deps(self):
        import json,tempfile
        with tempfile.TemporaryDirectory() as name:
            root=Path(name).resolve();profile=root/'x86_64-pc-windows-msvc/release'
            out=profile/'build/webrtc-sys/1234567890abcdef/out';out.mkdir(parents=True)
            artifact=out/'libwebrtc_sys-2322f81b7f1ebc34.rlib';artifact.write_bytes(b'own inert fixture')
            record={'reason':'compiler-artifact','package_id':WRTC_PACKAGE,'target':{'name':'webrtc_sys','kind':['lib']},'filenames':[str(artifact)],'fresh':False}
            def trace(row):return json.dumps(row)+'\n'+json.dumps({'reason':'build-finished','success':True})
            self.assertFalse((profile/'deps').exists())
            self.assertEqual(relayhush_rlib(trace(record),root),artifact)
            for parent in (profile/'deps',profile/'build/impostor/1234567890abcdef/out',
                           profile/'build/webrtc-sys/not-a-unit-hash/out',profile/'build/webrtc-sys/1234567890abcdef',
                           root/'x86_64-pc-windows-msvc/debug/build/webrtc-sys/1234567890abcdef/out',
                           root/'release/build/webrtc-sys/1234567890abcdef/out'):
                parent.mkdir(parents=True,exist_ok=True);wrong=parent/artifact.name;wrong.write_bytes(b'wrong location')
                with self.subTest(path=parent.relative_to(root)),self.assertRaises(ReviewError):
                    relayhush_rlib(trace(dict(record,filenames=[str(wrong)])),root)
            for row in (dict(record,fresh=True),dict(record,package_id=WRTC_PACKAGE+'-other'),dict(record,filenames=[str(artifact),str(artifact)])):
                with self.assertRaises(ReviewError):relayhush_rlib(trace(row),root)
            if sys.platform!='win32':
                redirected=profile/'build/webrtc-sys/fedcba0987654321/out';redirected.parent.mkdir(parents=True);redirected.symlink_to(out,target_is_directory=True)
                with self.assertRaises(ReviewError):relayhush_rlib(trace(dict(record,filenames=[str(redirected/artifact.name)])),root)

    def test_gn_qualified_archive_member_requires_unique_exact_path_and_three_equal_objects(self):
        import tempfile
        with tempfile.TemporaryDirectory() as name:
            root=Path(name).resolve();sdk=root/'webrtc.lib';sdk.write_bytes(b'archive');rlib=root/'libwebrtc_sys-0123456789abcdef.rlib';rlib.write_bytes(b'bundle')
            good=b'actual own COFF fixture';qualified='obj/pc/codec_vendor/codec_vendor.obj'
            listing=qualified+'\nopus.obj\nvp8.obj\n'
            # This exact qualified spelling is not a new codec exception. A
            # GN-bound object, original archive and Rust bundle must be equal.
            alias,digest=prove_bundled_codec_member(sdk,rlib,listing,listing,good,good,gn_relative=qualified,gn_object=good)
            self.assertEqual((alias,digest),(rlib.stem,hashlib.sha256(good).hexdigest()))
            for sdk_names,bundle_names,src_bytes,left,right in (
                (listing+'other/codec_vendor.obj\n',listing,good,good,good),
                (listing,listing+'Codec_Vendor.obj\n',good,good,good),
                (listing.replace(qualified,'other/codec_vendor.obj'),listing,good,good,good),
                (listing,listing.replace(qualified,'obj/pc/../codec_vendor.obj'),good,good,good),
                (listing,listing,good,b'other',good),(listing,listing,b'other',good,good),
                (listing,listing,good,good,b'other'),(listing,listing,b'',good,good)):
                with self.assertRaises(ReviewError):prove_bundled_codec_member(sdk,rlib,sdk_names,bundle_names,left,right,gn_relative=qualified,gn_object=src_bytes)

    def test_exact_gn_output_files_bind_all_pinned_source_objects(self):
        import tempfile
        with tempfile.TemporaryDirectory() as name:
            root=Path(name).resolve();out=root/'out';out.mkdir();expected=exact_bundle_sources();lines=[]
            for member,source in expected.items():
                file=root/source;file.parent.mkdir(parents=True,exist_ok=True);file.write_bytes(b'own source fixture')
                relative='obj/'+source.removesuffix('.cc')+'/'+member;obj=out/relative;obj.parent.mkdir(parents=True,exist_ok=True);obj.write_bytes(member.encode())
                lines.append('build '+relative+': cxx ../'+source)
            ninja=out/'objects.ninja';ninja.write_text('\n'.join(lines)+'\n')
            rows=exact_gn_object_files(root,out);self.assertEqual(set(rows),set(expected));self.assertTrue(all(path.read_bytes()==member.encode() and relative.endswith('/'+member) for member,(relative,path) in rows.items()))
            for extra in (lines[0],lines[0].replace('obj/','obj/other/',1),lines[0].replace('../pc/codec_vendor.cc','../api/webrtc_sdp.cc')):
                ninja.write_text('\n'.join(lines+[extra])+'\n')
                with self.assertRaises(ReviewError):exact_gn_object_files(root,out)
            ninja.write_text('\n'.join(lines)+'\n');relative,path=rows['codec_vendor.obj'];path.unlink()
            with self.assertRaises(ReviewError):exact_gn_object_files(root,out)

    def test_map_bundled_rlib_requires_exact_cargo_identity_unique_byte_equal_member_and_local_demangle(self):
        import json,tempfile
        raw="?MatchCodecPreference@?A0x74333B74@webrtc@@YA?AVCodecList@2@AEBV?$vector@URtpCodecCapability@webrtc@@V?$allocator@URtpCodecCapability@webrtc@@@std@@@std@@AEBV32@1@Z"
        human="class webrtc::CodecList __cdecl webrtc::`anonymous namespace'::MatchCodecPreference(class std::vector<struct webrtc::RtpCodecCapability, class std::allocator<struct webrtc::RtpCodecCapability>> const &, class webrtc::CodecList const &, class webrtc::CodecList const &)"
        local_raw='codec_vendor.obj:\n00000000 t '+raw
        local_human='codec_vendor.obj:\n00000000 t '+human
        verify_local_map_demangle(local_raw,local_human)
        for invalid in [local_raw.replace('codec_vendor.obj','wrong.obj'),local_raw.replace(' t ',' T '),local_raw+'\n00000000 t '+raw]:
            with self.assertRaises(ReviewError):verify_local_map_demangle(invalid,local_human)
        with self.assertRaises(ReviewError):verify_local_map_demangle(local_raw,local_human.replace('webrtc::CodecList','FFmpeg::AVCodecList',1))
        with tempfile.TemporaryDirectory() as name:
            root=Path(name).resolve();deps=root/'x86_64-pc-windows-msvc/release/build/webrtc-sys/2322f81b7f1ebc34/out';deps.mkdir(parents=True)
            rlib=deps/'libwebrtc_sys-2322f81b7f1ebc34.rlib';rlib.write_bytes(b'rlib')
            sdk=root/'webrtc.lib';sdk.write_bytes(b'sdk')
            obj={'reason':'compiler-artifact','package_id':'registry+https://github.com/rust-lang/crates.io-index#webrtc-sys@0.4.2','target':{'name':'webrtc_sys','kind':['lib']},'filenames':[str(rlib)],'fresh':False}
            trace=json.dumps(obj)+'\n'+json.dumps({'reason':'build-finished','success':True})
            self.assertEqual(relayhush_rlib(trace,root),rlib)
            # Construct negative Cargo messages from data, not replacements in
            # serialized JSON: Windows backslashes are escaped in that string.
            wrong_root=root/rlib.name;wrong_root.write_bytes(b'wrong root')
            wrong_name=deps/'wrong.rlib';wrong_name.write_bytes(b'wrong name')
            bad_records=[dict(obj,package_id=obj['package_id'].replace('webrtc-sys@0.4.2','webrtc-sys@0.4.3')),dict(obj,fresh=True),dict(obj,filenames=[str(wrong_root)]),dict(obj,filenames=[str(wrong_name)])]
            for bad_record in bad_records:
                self.assertNotEqual(bad_record,obj)
                bad=json.dumps(bad_record)+'\n'+json.dumps({'reason':'build-finished','success':True})
                with self.assertRaises(ReviewError):relayhush_rlib(bad,root)
            with self.assertRaises(ReviewError):relayhush_rlib(trace+'\n'+json.dumps(obj),root)
            member_list='codec_vendor.obj\nopus.obj\nvp8.obj\n'
            good=b'actual object bytes'
            alias,member_sha=prove_bundled_codec_member(sdk,rlib,member_list,member_list,good,good,gn_relative="obj/pc/codec_vendor/codec_vendor.obj",gn_object=good)
            self.assertEqual(alias,rlib.stem)
            self.assertEqual(member_sha,hashlib.sha256(good).hexdigest())
            for left,right,lbytes,rbytes in [(member_list,member_list+'codec_vendor.obj\n',good,good),(member_list.replace('codec_vendor.obj','wrong.obj'),member_list,good,good),(member_list,member_list,good,b'other object'),(member_list,member_list,b'',b'')]:
                with self.assertRaises(ReviewError):prove_bundled_codec_member(sdk,rlib,left,right,lbytes,rbytes,gn_relative="obj/pc/codec_vendor/codec_vendor.obj",gn_object=good)
            proof=frozenset(CODEC_LIST_DEMANGLED)
            external=next(iter(proof))
            good_map=f' 0001:00000000 {external} 0000000000000000 f {alias}:codec_vendor.obj\n 0001:00000001 {raw} 0000000000000001 f {alias}:codec_vendor.obj\n 0001:00000002 opus_encode 0000000000000002 f {alias}:opus.obj\n 0001:00000003 vpx_codec_vp8 0000000000000003 f {alias}:vp8.obj\n'
            check_map(good_map,reviewed=proof,bundle_alias=alias,local_reviewed=True)
            for bad in [good_map.replace(alias+':codec_vendor.obj','otherlib:codec_vendor.obj'),good_map.replace(alias+':codec_vendor.obj',alias+':other.obj'),good_map.replace(raw,raw+'Suffix'),good_map+'av_malloc',good_map+'G722_Decode',good_map.replace(alias+':opus.obj','otherlib:opus.obj')]:
                with self.assertRaises(ReviewError):check_map(bad,reviewed=proof,bundle_alias=alias,local_reviewed=True)
            with self.assertRaises(ReviewError):check_map(good_map,reviewed=proof,bundle_alias=alias,local_reviewed=False)
            with self.assertRaises(ReviewError):check_map(good_map,reviewed=proof,bundle_alias=alias+'wrong',local_reviewed=True)
    def test_exact_staged_webrtc_package_id_requires_actual_metadata_manifest_source(self):
        import json,tempfile
        with tempfile.TemporaryDirectory() as name:
            project=Path(name).resolve();manifest=project/'patched-upstream/webrtc-sys-0.4.2/Cargo.toml';manifest.parent.mkdir(parents=True);manifest.write_text('[package]\nname="webrtc-sys"\nversion="0.4.2"')
            package={'name':'webrtc-sys','version':'0.4.2','source':None,'manifest_path':str(manifest),'id':'path+'+manifest.parent.as_uri()+'#webrtc-sys@0.4.2'}
            data={'packages':[package]}
            self.assertEqual(staged_webrtc_package_id(json.dumps(data),project),package['id'])
            for change in ({'source':'registry+https://github.com/rust-lang/crates.io-index'},{'manifest_path':str(project/'wrong/Cargo.toml')},{'id':'path+'+project.as_uri()+'#webrtc-sys@0.4.2'},{'version':'0.4.3'}):
                with self.assertRaises(ReviewError):staged_webrtc_package_id(json.dumps({'packages':[dict(package,**change)]}),project)
            with self.assertRaises(ReviewError):staged_webrtc_package_id(json.dumps({'packages':[package,package]}),project)
    def test_exact_g722_passive_protocol_data_not_codec_implementation(self):
        names={"??_C@_04HEGNCJCM@G722?$AA@":("webrtc_sdp.obj",'"G722"'),"?kG722CodecName@webrtc@@3QBDB":("media_constants.obj","char const *const webrtc::kG722CodecName")}
        raw='\n'.join(member+':\n00000000 R '+name for name,(member,_) in names.items())+'\nopus.obj:\n00000000 T opus_encode\nvp8.obj:\n00000000 T vpx_codec_vp8\n'
        human='\n'.join(member+':\n00000000 R '+meaning for _,(member,meaning) in names.items())
        proof=verify_g722_metadata_demangle(raw,human)
        self.assertEqual(proof,frozenset(names))
        with self.assertRaises(ReviewError):check_symbols(raw)
        check_symbols(raw,g722_reviewed=proof)
        for bad in (raw.replace('webrtc_sdp.obj','unrelated.obj'),raw.replace(' R ',' T ',1),raw+'\nwebrtc_sdp.obj:\n00000000 R '+next(iter(names))):
            with self.assertRaises(ReviewError):verify_g722_metadata_demangle(bad,human)
        with self.assertRaises(ReviewError):verify_g722_metadata_demangle(raw,human.replace('"G722"','G722Encoder'))
        for bad in ('WebRtcG722_Encode','g722_decode','G722_init','?G722Factory@webrtc@@','?kG722CodecName@webrtc@@3QBDBSuffix'):
            with self.assertRaises(ReviewError):check_symbols(raw+'\nwebrtc_sdp.obj:\n00000000 T '+bad,g722_reviewed=proof)
        const='?kG722CodecName@webrtc@@3QBDB'
        undefined='payload_type_picker.obj:\n                 U '+const
        check_undefined_symbols(undefined,g722_reviewed=proof)
        for bad in (undefined.replace('payload_type_picker.obj','unrelated.obj'),undefined.replace(const,'G722_Encode'),undefined+'\nother.obj:\n                 U '+const):
            with self.assertRaises(ReviewError):check_undefined_symbols(bad,g722_reviewed=proof)
        alias='libwebrtc_sys-2322f81b7f1ebc34';members={'webrtc_sdp.obj','media_constants.obj','payload_type_picker.obj'}
        map_text=f' 0001:00000000 {next(iter(names))} 0000000000000000 f {alias}:webrtc_sdp.obj\n 0001:00000001 {const} 0000000000000001 f {alias}:media_constants.obj\n 0001:00000002 opus_encode 0000000000000002 f {alias}:opus.obj\n 0001:00000003 vpx_codec_vp8 0000000000000003 f {alias}:vp8.obj\n'
        check_map(map_text,g722_reviewed=proof,bundle_alias=alias,g722_bundle_members=members)
        for bad in (map_text.replace(alias+':webrtc_sdp.obj','otherlib:webrtc_sdp.obj'),map_text.replace(alias+':media_constants.obj',alias+':other.obj'),map_text+' G722_Encode',map_text.replace(const,const+'Suffix')):
            with self.assertRaises(ReviewError):check_map(bad,g722_reviewed=proof,bundle_alias=alias,g722_bundle_members=members)
        with self.assertRaises(ReviewError):check_map(map_text,g722_reviewed=proof,bundle_alias=alias,g722_bundle_members={'webrtc_sdp.obj'})
        with self.assertRaises(ReviewError):check_map(map_text,g722_reviewed=proof,bundle_alias=alias)
    def test_exact_g722_metadata_bundle_byte_proof_and_source_pin_negative(self):
        import tempfile
        good=b'actual checked passive metadata COFF member'
        member='webrtc_sdp.obj';members='webrtc_sdp.obj\nmedia_constants.obj\npayload_type_picker.obj\n'
        self.assertEqual(prove_metadata_bundle_member(members,members,member,good,good,gn_relative="obj/api/webrtc_sdp.obj",gn_object=good),hashlib.sha256(good).hexdigest())
        for wrong in [(members,members,member,good,b'other bytes'),(members,members+member+'\n',member,good,good),(members,members,'codec_vendor.obj',good,good)]:
            with self.assertRaises(ReviewError):prove_metadata_bundle_member(*wrong,gn_relative="obj/api/webrtc_sdp.obj",gn_object=good)
        with tempfile.TemporaryDirectory() as name:
            root=Path(name).resolve();out=root/'out';out.mkdir();(root/'api').mkdir();(root/'api/webrtc_sdp.cc').write_text('unreviewed')
            with self.assertRaisesRegex(ReviewError,'G.722 protocol source SHA'):verify_g722_protocol_provenance(root,out)
    def test_codec_list_provenance_refuses_unreviewed_source_file(self):
        import tempfile
        with tempfile.TemporaryDirectory() as name:
            root=Path(name);src=root/'src';out=src/'out';out.mkdir(parents=True)
            (src/'pc').mkdir();(src/'pc/codec_vendor.cc').write_text('unreviewed')
            with self.assertRaisesRegex(ReviewError,'codec-list source'):verify_codec_list_provenance(src,out)
    def test_map_diagnostics_disclose_only_matching_exact_public_token_and_object(self):
        token='?GetAudioCodecsForOffer@CodecVendor@webrtc@@AEBA?AVCodecList@2@AEBW4RtpTransceiverDirection@2@@Z'
        text=' 0001:00000000 '+token+' 0000000000000000 f webrtc:codec_vendor.obj\n C:\\private\\avcodec\\secret.txt\n 0001:00000001 WelsCreateSVCEncoder 0000000000000001 f actual:foreign.obj\n'
        total,rows=forbidden_map_findings(text)
        self.assertEqual(total,3)
        self.assertEqual(rows[0]['identifier'],token);self.assertEqual(rows[0]['object'],'webrtc:codec_vendor.obj')
        self.assertEqual(rows[1]['identifier'],'<redacted>')
        self.assertNotIn('secret.txt',str(rows));self.assertNotIn('private',str(rows))
        self.assertEqual(rows[2]['identifier'],'WelsCreateSVCEncoder')
    def test_g722_implementation_absence_is_required_across_every_evidence_domain(self):
        graph='//third_party/opus:opus\n//third_party/libvpx:libvpx\n//modules/video_coding:webrtc_vp8'
        with self.assertRaises(ReviewError):check_graph(graph+'\n//api/audio_codecs/g722:audio_decoder_g722')
        with self.assertRaises(ReviewError):check_ninja('build obj/webrtc.lib: alink opus.obj g722_decode.obj')
        with self.assertRaises(ReviewError):check_objects('opus_encoder.obj\nvp8_encoder.obj\nG722_Encode.obj')
        for bad in ('WebRtcG722_Encode','g722_decode','?Create@AudioDecoderG722@webrtc@@','G.722','?AudioEncoderG722@webrtc@@'):
            with self.assertRaises(ReviewError):check_symbols('opus_encode\nvpx_codec_vp8\n'+bad)
            with self.assertRaises(ReviewError):check_undefined_symbols('                 U malloc\n                 U '+bad)
            with self.assertRaises(ReviewError):check_map('webrtc.lib:opus_encode\nwebrtc.lib:vp8_encoder\n'+bad)
        with self.assertRaises(ReviewError):check_imports('KERNEL32.dll\nlibg722.dll')
        with self.assertRaises(ReviewError):check_license('# webrtc\n# opus\n# libvpx\n# g722')
        self.assertEqual(EXPECTED['rtc_include_builtin_audio_codecs'],'true')
        import tempfile
        with tempfile.TemporaryDirectory() as name:
            with self.assertRaisesRegex(ReviewError,'no-G.722 patched source'):verify_g722_patched_sources(Path(name))
    def test_ninja_and_stubs(self):
        check_ninja('defines = -DWEBRTC_WIN\nbuild obj/webrtc.lib: alink opus.obj h264_decoder_impl.obj')
        with self.assertRaises(ReviewError):check_ninja('defines = -DWEBRTC_USE_H264\nbuild obj/webrtc.lib: alink opus.obj')
        with self.assertRaises(ReviewError):check_ninja('defines = -DWEBRTC_WIN\nbuild obj/webrtc.lib: alink opus.obj\n  flags = -DRTC_ENABLE_H265')
        with self.assertRaises(ReviewError):check_ninja('defines = -DWEBRTC_WIN\nbuild obj/webrtc.lib: alink third_party/ffmpeg/avcodec.obj')
if __name__=='__main__':unittest.main()
