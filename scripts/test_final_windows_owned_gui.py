"""Pure tests for final owned WGC artifact/marker gates; no Windows/SDK required."""
import json
from pathlib import Path
import tempfile
import unittest

from final_windows_owned_gui import WitnessError, markers, validate_artifact, validate_witness, witness_sha


LOG = """EXACT_STAGED_VOICE_HASH_AND_FEATURE_PASS
OWN_WGC_GPU_BGRA_PASS dimensions=1002x705 colors=408
OWN_WGC_GPU_BGRA_PASS dimensions=1002x705 colors=404
OWN_WGC_LANGUAGE_BODY_CHANGED pixels=7111
OWN_WGC_GPU_BGRA_PASS dimensions=1002x705 colors=525
OWN_WGC_SETTINGS_BODY_CHANGED pixels=4470
RELAYHUSH_RENDERER_DX12 Cpu
OWN_ENGLISH_PREFERENCE_AFTER_CLOSE_PASS
OWN_WGC_GPU_BGRA_PASS dimensions=1002x705 colors=404
OWN_WGC_ENGLISH_RESTART_BODY_PASS diff_english=0 diff_russian=7111
NATIVE_WINDOWS_VOICE_ENTRY_PAINT_INTERACTION_CLOSE_PASS (visual inspection required)"""


class WitnessGates(unittest.TestCase):
    def test_strict_real_markers(self):
        self.assertTrue(markers(LOG))
        for bad in (
            LOG.replace("OWN_WGC_LANGUAGE_BODY_CHANGED", "OWN_LANGUAGE_BODY_CHANGED"),
            LOG.replace("pixels=7111", "pixels=0"),
            LOG.replace("pixels=4470", "pixels=99"),
            LOG.replace("diff_english=0", "diff_english=7111"),
            LOG.replace("1002x705 colors=404", "1003x705 colors=404", 1),
            LOG.replace("colors=408", "colors=1"),
            LOG.replace("OWN_ENGLISH_PREFERENCE_AFTER_CLOSE_PASS", ""),
            LOG.replace("RELAYHUSH_RENDERER_DX12 Cpu", "RELAYHUSH_RENDERER_DX12 unknown"),
            LOG + "\nOWN_WGC_SETTINGS_BODY_CHANGED pixels=4470",
            LOG.replace("OWN_WGC_GPU_BGRA_PASS dimensions=1002x705 colors=408\n", ""),
        ):
            self.assertFalse(markers(bad))

    def test_exact_fresh_compiler_role(self):
        expected = Path.cwd() / "target/x/release/examples/owned_gui_wgc.exe"
        source = Path.cwd() / "src/owned_gui_wgc.rs"
        item = {
            "reason": "compiler-artifact",
            "target": {"name": "owned_gui_wgc", "kind": ["example"], "crate_types": ["bin"],
                       "src_path": str(source)},
            "package_id": "path+file:///source#relayhush-platform@0.2.0",
            "fresh": False, "features": [], "executable": str(expected),
        }
        finish = {"reason": "build-finished", "success": True}
        def transcript(*rows):
            return "\n".join(map(json.dumps, rows))
        validate_artifact(transcript(item, finish), expected, source)
        for bad in (
            transcript(dict(item, fresh=True), finish),
            transcript(dict(item, executable=str(expected.with_name("old.exe"))), finish),
            transcript(dict(item, target=dict(item["target"], src_path="other.rs")), finish),
            transcript(dict(item, target=dict(item["target"], kind=["bin"])), finish),
            transcript(item, item, finish),
            transcript(item),
            transcript(item, dict(finish, success=False)),
            transcript(item, finish, finish),
        ):
            with self.assertRaises(WitnessError):
                validate_artifact(bad, expected, source)

    def test_witness_hash_changes_fail(self):
        with tempfile.TemporaryDirectory() as work:
            witness = Path(work).resolve() / "owned_gui_wgc.exe"
            witness.write_bytes(b"test-only initial")
            held = witness_sha(witness)
            validate_witness(witness, held)
            witness.write_bytes(b"test-only changed")
            with self.assertRaises(WitnessError):
                validate_witness(witness, held)


if __name__ == "__main__":
    unittest.main()
