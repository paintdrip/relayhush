"""Member profile is enforced at the native device track; stock SDK is not proof."""
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
def read(name): return (ROOT / name).read_text(encoding="utf-8")

class HeadsetPolicy(unittest.TestCase):
    def test_device_track_changes_echo_and_automatic_gain_only(self):
        manifest=json.loads(read("tools/participant-gain/patch-manifest.json"))
        entry=next(p for p in manifest["archives"][0]["patches"] if p["path"]=="src/peer_connection_factory.cpp")
        policy=[r for r in entry["replacements"] if "audio_options.echo_cancellation = true;" in r["from"]]
        self.assertEqual(len(policy),1)
        old,new=policy[0]["from"],policy[0]["to"]
        self.assertIn("audio_options.echo_cancellation = false;",new)
        self.assertIn("audio_options.noise_suppression = true;",old)
        self.assertIn("audio_options.noise_suppression = true;",new)
        self.assertIn("audio_options.auto_gain_control = true;",old)
        self.assertIn("audio_options.auto_gain_control = false;",new)
        self.assertIn("GetAudioProcessingState()", " ".join(r["to"] for r in entry["replacements"]))
        self.assertIn("software_active", " ".join(r["to"] for r in entry["replacements"]))

    def test_actual_factory_applies_only_requested_headset_changes_before_readback(self):
        manifest=json.loads(read("tools/participant-gain/patch-manifest.json"))
        entry=next(p for p in manifest["archives"][0]["patches"] if p["path"]=="src/peer_connection_factory.cpp")
        source=" ".join(edit["to"] for edit in entry["replacements"])
        self.assertIn("RelayhushHeadsetBuilder",source)
        self.assertIn("BuiltinAudioProcessingBuilder::Build",source)
        body=source.split("PeerConnectionFactory::apply_headset_fixed_input()",1)[1].split("PeerConnectionFactory::",1)[0]
        self.assertIn("worker_thread()->BlockingCall",body)
        self.assertIn("GetConfig()",body)
        self.assertIn("config.echo_canceller.enabled = false;",body)
        self.assertIn("ApplyConfig(config)",body)
        self.assertNotIn("config.noise_suppression",body)
        self.assertIn("config.gain_controller1.enabled = false;",body)
        self.assertIn("config.gain_controller2.enabled = false;",body)
        actual=read("crates/media/src/headset_processing.rs")
        self.assertIn("apply_headset_fixed_input()",actual)

    def test_fixed_input_profile_does_not_accept_old_agc_on_receipts(self):
        manifest=json.loads(read("tools/participant-gain/patch-manifest.json"))
        entry=next(p for p in manifest["archives"][0]["patches"] if p["path"]=="src/peer_connection_factory.cpp")
        source=" ".join(edit["to"] for edit in entry["replacements"])
        for setting in ("echo_cancellation","auto_gain_control"):
            self.assertIn(f"audio_options.{setting} = false;",source)
        self.assertIn("audio_options.noise_suppression = true;",source)
        self.assertIn("config.gain_controller1.enabled = false;",source)
        self.assertIn("config.gain_controller2.enabled = false;",source)
        self.assertIn("s.auto_gain_control.software_active == false",source)
        self.assertIn("s.auto_gain_control.platform_active == false",source)
        self.assertIn("RELAYHUSH_HEADSET_FIXED_PROCESSING",read("crates/media/src/headset_processing.rs"))
        self.assertIn("RELAYHUSH_HEADSET_FIXED_PROCESSING",read("scripts/headset_receipts.py"))
        self.assertIn("hardware_agc: false",read("crates/media/src/sfu.rs"))

    def test_both_real_device_paths_reject_mismatch_before_audible_unmute(self):
        for file,start_marker,end_marker in [
            ("sfu.rs","pub async fn unmute_with_permit","track.unmute();"),
            ("direct.rs","pub(crate) fn unmute_with_epoch","self.intent.activate(epoch)")]:
            code=read("crates/media/src/"+file).split(start_marker,1)[1].split(end_marker,1)[0]
            self.assertIn("headset_processing_verified",code)

    def test_actual_two_client_workflow_uses_the_same_verified_native_source(self):
        for name in ("gpui-voice-lab.yml","gpui-participant-mix.yml"):
            workflow=read(".github/workflows/"+name)
            self.assertIn("scripts/prepare_participant_gain_source.py --source",workflow)
            compile_section=workflow.split("cargo build -p relayhush-desktop",1)[0]
            self.assertRegex(compile_section,r'cd "\$RUNNER_TEMP/rh-(?:gain-gui|headset-voice)-stage/source"')
        self.assertIn("Headset-only native policy compiled:",read("crates/desktop/src/main.rs"))

    def test_members_see_headphone_guidance_before_device_selection(self):
        ui=read("crates/desktop/src/gpui_shell/surface/native_media.rs")
        self.assertIn("Use headphones; echo cancellation is off.",ui)
        self.assertIn("Используйте наушники: эхоподавление отключено.",ui)

if __name__=="__main__":unittest.main()
