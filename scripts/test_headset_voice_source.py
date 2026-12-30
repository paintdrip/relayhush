"""Member profile is enforced at the native device track; stock SDK is not proof."""
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
def read(name): return (ROOT / name).read_text(encoding="utf-8")

class HeadsetPolicy(unittest.TestCase):
    def test_device_track_changes_only_echo_cancellation(self):
        manifest=json.loads(read("tools/participant-gain/patch-manifest.json"))
        entry=next(p for p in manifest["archives"][0]["patches"] if p["path"]=="src/peer_connection_factory.cpp")
        policy=[r for r in entry["replacements"] if "audio_options.echo_cancellation = true;" in r["from"]]
        self.assertEqual(len(policy),1)
        old,new=policy[0]["from"],policy[0]["to"]
        self.assertIn("audio_options.echo_cancellation = false;",new)
        for setting in ("noise_suppression","auto_gain_control"):
            self.assertIn(f"audio_options.{setting} = true;",old)
            self.assertIn(f"audio_options.{setting} = true;",new)
        self.assertIn("GetAudioProcessingState()", " ".join(r["to"] for r in entry["replacements"]))
        self.assertIn("software_active", " ".join(r["to"] for r in entry["replacements"]))

    def test_both_real_device_paths_reject_mismatch_before_audible_unmute(self):
        for file,start_marker,end_marker in [
            ("sfu.rs","pub async fn unmute_with_permit","track.unmute();"),
            ("direct.rs","pub(crate) fn unmute_with_epoch","self.intent.activate(epoch)")]:
            code=read("crates/media/src/"+file).split(start_marker,1)[1].split(end_marker,1)[0]
            self.assertIn("headset_processing_verified",code)

    def test_members_see_headphone_guidance_before_device_selection(self):
        ui=read("crates/desktop/src/gpui_shell/surface/native_media.rs")
        self.assertIn("Use headphones; echo cancellation is off.",ui)
        self.assertIn("Используйте наушники: эхоподавление отключено.",ui)

if __name__=="__main__":unittest.main()
