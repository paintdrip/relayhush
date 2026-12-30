import unittest
from stock_windows_bundle_diagnostic import stock_member_names, STOCK_CODEC_MEMBER, StockBundleError

class StockBundleDiagnosticTests(unittest.TestCase):
    def test_exact_qualified_original_and_only_one_actual_bundle_name(self):
        expected=STOCK_CODEC_MEMBER+'\nobj/pc/typed_codec_vendor/typed_codec_vendor.obj\n'
        self.assertEqual(stock_member_names(expected,'codec_vendor.obj\nother.obj\n'),(STOCK_CODEC_MEMBER,'codec_vendor.obj'))
        self.assertEqual(stock_member_names(expected,STOCK_CODEC_MEMBER+'\n'),(STOCK_CODEC_MEMBER,STOCK_CODEC_MEMBER))
        for original,bundle in [('codec_vendor.obj\n','codec_vendor.obj\n'),(expected+STOCK_CODEC_MEMBER+'\n','codec_vendor.obj\n'),(expected,'codec_vendor.obj\n'+STOCK_CODEC_MEMBER+'\n'),(expected,'other/codec_vendor.obj\n'),(expected,'codec_vendor.obj\nother/codec_vendor.obj\n'),(expected,'other.obj\n')]:
            with self.subTest(original=original,bundle=bundle),self.assertRaises(StockBundleError):stock_member_names(original,bundle)
