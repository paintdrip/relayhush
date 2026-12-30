"""Normal release must attest the compiled GPUI binary, not a feature listed in the manifest."""
import unittest
import native_package_evidence as collector
class CompiledMemberScope(unittest.TestCase):
    def test_requires_gpui_and_all_media_safety_features_without_admitting_the_legacy_renderer(self):
        required={'gpui-shell','voice','voice-vp8-only','stable-client','portable-provenance','isolated-media-evidence'}
        collector.compiled_features('desktop',collector.FINAL_FEATURES,required)
        for actual in (required-{'gpui-shell'}|{'windows-native-renderer'},required|{'windows-native-renderer'},
                       required-{'isolated-media-evidence'},required-{'voice'},set(),required|{'default'}):
            with self.assertRaises(ValueError):collector.compiled_features('desktop',collector.FINAL_FEATURES,actual)
        collector.compiled_features('server',collector.FINAL_FEATURES,{'sfu-gateway'})
        with self.assertRaises(ValueError):collector.compiled_features('server',collector.FINAL_FEATURES,set())
        with self.assertRaises(ValueError):collector.compiled_features('server',collector.FINAL_FEATURES,required)
        collector.compiled_features('desktop','voice-vp8-only',{'voice','voice-vp8-only'})
