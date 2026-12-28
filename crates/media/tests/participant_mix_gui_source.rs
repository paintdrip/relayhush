#![cfg(all(feature = "sfu", target_os = "linux"))]
//! Private synthetic stream publisher for the two real GUI receiver clients.
use relayhush_media::VoiceSession;
use std::{path::PathBuf, time::Duration};

#[tokio::test]
#[ignore = "requires private virtual PulseAudio and an actual control-server-issued SFU grant"]
async fn synthetic_gui_stream_source() {
    let url = std::env::var("RH_GUI_SOURCE_URL").expect("fixture source URL");
    let token = std::env::var("RH_GUI_SOURCE_TOKEN").expect("fixture source grant");
    let dir = PathBuf::from(std::env::var("RH_GUI_SOURCE_DIR").expect("fixture markers"));
    let mut session = VoiceSession::connect(&url, &token)
        .await
        .expect("authorized source");
    assert!(session.is_muted());
    let mic = session
        .recording_devices()
        .into_iter()
        .find(|d| d.name == "RH_LAB_MIC")
        .expect("isolated mic");
    let output = session
        .playout_devices()
        .into_iter()
        .find(|d| d.name == "RH_LAB_OUT")
        .expect("isolated output");
    session
        .select_playout_device(&output.id)
        .expect("isolated playout");
    session
        .select_recording_device(&mic.id)
        .await
        .expect("isolated recording");
    session
        .set_muted(false)
        .await
        .expect("synthetic voice publication");
    let permit = session
        .mute_handle()
        .request_app_audio()
        .expect("explicit source consent");
    session
        .start_app_audio_with_permit(permit)
        .await
        .expect("separate synthetic app audio publication");
    std::fs::write(dir.join("stream-ready"), b"ok").expect("ready marker");
    let pcm: Vec<i16> = (0..480)
        .flat_map(|i| {
            let v =
                (5000.0 * (2.0 * std::f64::consts::PI * 1300.0 * i as f64 / 48000.0).sin()) as i16;
            [v, v]
        })
        .collect();
    let mut interval = tokio::time::interval(Duration::from_millis(10));
    interval.set_missed_tick_behavior(tokio::time::MissedTickBehavior::Skip);
    tokio::time::timeout(Duration::from_secs(180), async {
        while !dir.join("finish-stream").is_file() {
            session
                .push_app_audio_pcm(permit, &pcm)
                .await
                .expect("synthetic stream frame");
            interval.tick().await;
        }
    })
    .await
    .expect("fixture deadline");
    session.stop_app_audio().await.expect("source stop");
    session.disconnect().await.expect("source disconnect");
}
