import unittest
from verify_pe_imports import verify

class ImportsTest(unittest.TestCase):
    def test_exact_system_and_redistributable(self):
        self.assertEqual(verify('  KERNEL32.dll\n  VCRUNTIME140.dll\n', '  api-ms-win-crt-runtime-l1-1-0.dll\n  USER32.DLL\n'), ['api-ms-win-crt-runtime-l1-1-0.dll','kernel32.dll','user32.dll','vcruntime140.dll'])
    def test_windows_dispatcher_queue_system_dependency(self):
        self.assertEqual(verify('  CoreMessaging.dll\n  KERNEL32.dll\n', '  COREMESSAGING.DLL\n'), ['coremessaging.dll','kernel32.dll'])
    def test_non_system_and_codec_rejected(self):
        for name in ['avcodec.dll','webrtc.dll','libcrypto-3-x64.dll','unknown.dll']:
            with self.assertRaises(ValueError):
                verify('KERNEL32.dll\n', f'  {name}\n')
    def test_empty_or_unparseable_fails_closed(self):
        with self.assertRaises(ValueError):
            verify('KERNEL32.dll\n', 'dumpbin format changed')
if __name__ == '__main__': unittest.main()
