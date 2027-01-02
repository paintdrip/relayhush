import re
import sys
import unittest
from unittest import mock
from pathlib import Path
import voice_note_feasibility as v
from voice_note_feasibility import budget, probe

class VoiceNoteBudget(unittest.TestCase):
    def test_sixty_seconds_and_recipient_fanout(self):
        v=budget(seconds=60, members=8, bitrate=24000)
        self.assertEqual(v['payload_bytes'],180000)
        self.assertEqual(v['pcm16_bytes'],1920000)
        self.assertEqual(v['recipient_payload_bytes'],1260000)
        self.assertGreater(v['framed_bytes'],v['payload_bytes'])
    def test_refuses_unbounded_inputs(self):
        for args in [(61,8,24000),(0,8,24000),(60,101,24000),(60,8,64000)]:
            with self.assertRaises(ValueError):budget(*args)
    def test_ordinary_linux_ci_provisions_system_codec_before_probe(self):
        workflow=(Path(__file__).resolve().parents[1]/'.github/workflows/ci.yml').read_text(encoding='utf-8')
        core=workflow.split('  core-and-desktop:',1)[1].split('  native-voice-check:',1)[0]
        install=re.search(r"(?m)^      - if: runner\.os == 'Linux'\n        run: sudo apt-get update && sudo apt-get install -y (.+)$",core)
        self.assertIsNotNone(install)
        self.assertIn('libopus0',install.group(1).split())
        self.assertLess(install.end(),core.index("run: python -m unittest discover"))
    def test_unsupported_platform_refuses_without_codec_or_rss_calls(self):
        with mock.patch.object(v.sys,'platform','win32'), mock.patch.object(v,'codec') as codec, mock.patch.object(v,'rss_kib') as rss, mock.patch.object(v.time,'sleep') as sleep:
            with self.assertRaises(v.UnsupportedPlatform):probe(seconds=1,repetitions=1)
            codec.assert_not_called();rss.assert_not_called();sleep.assert_not_called()
    def test_actual_synthetic_codec_no_recording(self):
        if sys.platform != 'linux':
            with self.assertRaises(v.UnsupportedPlatform):probe(seconds=1,repetitions=1)
            return
        row=probe(seconds=1, repetitions=1)
        self.assertEqual(row['frames'],50)
        self.assertEqual(row['payload_bytes'],3000)
        self.assertEqual(row['decoded_samples'],16000)
        self.assertGreater(row['output_energy'],0)
        self.assertEqual(row['stored_and_retrieved_bytes'],3100)
