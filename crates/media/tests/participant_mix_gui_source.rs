#![cfg(all(feature = "sfu", target_os = "linux"))]
//! Backwards-compatible legacy integration-harness entry point.
use relayhush_media::{ScreenGeometry, VoiceSession};
use std::path::Path;
#[path = "support/participant_mix_source.rs"]
mod runner;
fn launch_bracket_observer(_: &VoiceSession, _: &Path) {
    panic!("acquisition counters require the isolated library test fixture");
}
fn launch_witness(_: &VoiceSession, _: &Path) {
    panic!("receiver counters require the isolated library test fixture");
}
#[tokio::test]
#[ignore = "requires private virtual PulseAudio and an actual control-server-issued SFU grant"]
async fn synthetic_gui_stream_source() {
    runner::run().await
}
