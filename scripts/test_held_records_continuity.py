"""Synthetic byte-continuity regressions only: no compiled, runtime or legal proof."""
from pathlib import Path
import tempfile
import unittest
import final_native_candidate as final
import rights_review_material as rights


class HeldRecordsContinuity(unittest.TestCase):
    def test_exact_held_pe_pair_and_sdk_are_rechecked_independently(self):
        # These are inert text sentinels, never PE/SDK files or approvals. The
        # historical recheck must reject each same-length substitution even if
        # another pair remains unchanged between independent review phases.
        with tempfile.TemporaryDirectory() as d:
            root=Path(d).resolve()
            desktop=root/'cargo-target'/final.builder.TARGET/'release/relayhush-desktop.exe'
            server=root/'server-cargo-target'/final.builder.TARGET/'release/relayhush-server.exe'
            sdk=root/'custom-sdk/lib/webrtc.lib'
            originals={desktop:b'desktop-original',server:b'server-original',sdk:b'sdk-original'}
            for path,raw in originals.items():
                path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(raw)
            pins=final.executable_records(desktop,server)
            candidate={'executables':pins,'sdk_archive':rights.observe_local(sdk,'sdk')}
            rights.read_actual_candidate(root,candidate)
            final.require_same_bytes(pins,desktop,server)
            for path,raw in originals.items():
                with self.subTest(path=path.name):
                    path.write_bytes(b'X'+raw[1:]);self.assertEqual(path.stat().st_size,len(raw))
                    with self.assertRaises(rights.ReviewMaterialError):rights.read_actual_candidate(root,candidate)
                    if path!=sdk:
                        with self.assertRaises(final.FinalError):final.require_same_bytes(pins,desktop,server)
                    else:
                        # PE-only re-read alone is not sufficient SDK continuity.
                        final.require_same_bytes(pins,desktop,server)
                    path.write_bytes(raw)
                    rights.read_actual_candidate(root,candidate)

    def test_untrusted_resealed_manifest_cannot_reuse_external_saved_digest(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d).resolve()
            pin=rights.file_record_bytes(b'fixture inventory')
            candidate={'commit':'1'*40,'tree':'2'*40,'run_id':'123','attempt':'1',
                       'executables':{'relayhush-desktop.exe':pin,'relayhush-server.exe':pin},'sdk_archive':pin}
            def bundle(name,raw):
                folder=root/name;obj=rights.PrivateTextBundle(folder)
                obj.add('original-notices/LICENSE',raw,rights.file_record_bytes(raw),'exact-original-public-legal-text')
                obj.finish(candidate,pin)
                return folder
            before=b'License fixture A\n';after=b'License fixture B\n'
            self.assertEqual(len(before),len(after))
            first=bundle('initial',before);replacement=bundle('replacement',after)
            original_pin=rights.verify_bundle(first,candidate,pin)
            self.assertEqual(rights.verify_bundle(first,candidate,pin),original_pin)
            with self.assertRaises(rights.ReviewMaterialError):rights.verify_bundle(first,dict(candidate,run_id='124'),pin)
            # Both bundles are internally well-formed — only the original
            # externally saved manifest digest prevents replacement in review.
            self.assertNotEqual(rights.verify_bundle(replacement,candidate,pin),original_pin)
            (first/'original-notices/LICENSE').write_bytes(after)
            with self.assertRaises(rights.ReviewMaterialError):rights.verify_bundle(first,candidate,pin)
            (first/'manifest.json').write_bytes((replacement/'manifest.json').read_bytes())
            self.assertNotEqual(rights.verify_bundle(first,candidate,pin),original_pin)


if __name__=='__main__':unittest.main()
