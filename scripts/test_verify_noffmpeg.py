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
    def test_ninja_and_stubs(self):
        check_ninja('defines = -DWEBRTC_WIN\nbuild obj/webrtc.lib: alink opus.obj h264_decoder_impl.obj')
        with self.assertRaises(ReviewError):check_ninja('defines = -DWEBRTC_USE_H264\nbuild obj/webrtc.lib: alink opus.obj')
        with self.assertRaises(ReviewError):check_ninja('defines = -DWEBRTC_WIN\nbuild obj/webrtc.lib: alink opus.obj\n  flags = -DRTC_ENABLE_H265')
        with self.assertRaises(ReviewError):check_ninja('defines = -DWEBRTC_WIN\nbuild obj/webrtc.lib: alink third_party/ffmpeg/avcodec.obj')
if __name__=='__main__':unittest.main()
