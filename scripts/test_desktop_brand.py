"""Portable structural checks; actual EXE extraction is covered on Windows."""
import struct
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / 'crates/desktop/assets'

class DesktopBrand(unittest.TestCase):
    def test_icon_contains_independent_rgba_images_for_titlebar_taskbar_and_explorer(self):
        blob = (ASSETS / 'relayhush.ico').read_bytes()
        reserved, kind, count = struct.unpack_from('<HHH', blob)
        self.assertEqual((reserved, kind), (0, 1))
        sizes = []
        end = 6 + 16 * count
        for i in range(count):
            w, h, palette, zero, planes, depth, length, offset = struct.unpack_from('<BBBBHHII', blob, 6 + 16 * i)
            w, h = w or 256, h or 256
            self.assertEqual((h, palette, zero, planes, depth, offset), (w, 0, 0, 1, 32, end))
            payload = blob[offset:offset+length]
            self.assertEqual(len(payload), length)
            self.assertEqual(payload[:8], b'\x89PNG\r\n\x1a\n')
            self.assertEqual(struct.unpack_from('>IIBB', payload, 16), (w, w, 8, 6))
            sizes.append(w)
            end += length
        self.assertEqual(end, len(blob))
        self.assertEqual(sizes, [16,20,24,30,32,36,40,48,60,64,72,80,96,128,256])

    def test_source_guard_rejects_trailing_or_mismatched_images(self):
        from release_archive_guard import check_brand_icon
        raw = (ASSETS/'relayhush.ico').read_bytes()
        check_brand_icon(raw, 'original')
        for bad in (raw+b'X', raw[:6]+bytes([8])+raw[7:], raw[:-10]):
            with self.assertRaises(ValueError):
                check_brand_icon(bad, 'damaged')

    def test_windows_gpui_loads_resource_one_from_the_member_executable(self):
        # No new native dependencies or compiler: write the documented MSVC resource format.
        script = (ROOT / 'crates/desktop/build.rs').read_text(encoding='utf-8')
        self.assertIn('rustc-link-arg-bin=relayhush-desktop=', script)
        self.assertIn('record(&mut out, 14, 1, &group)', script)
        self.assertIn('relayhush.ico', script)
