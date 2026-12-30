//! Shared private synthetic sender; the normal desktop does not compile this fixture.
use super::{ScreenGeometry, VoiceSession};
use std::{path::PathBuf, time::Duration};
pub(super) async fn run() {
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
    let mut permit = session
        .mute_handle()
        .request_app_audio()
        .expect("explicit source consent");
    session
        .start_app_audio_with_permit(permit)
        .await
        .expect("separate synthetic app audio publication");
    // Separate opt-in fixture for real GPUI receivers. No capture API is involved.
    let mut picture = if std::env::var("RH_GUI_FIXTURE_VIDEO").as_deref() == Ok("1") {
        let permit = session
            .start_screen_share(ScreenGeometry::new(320, 240, 8).expect("fixture geometry"))
            .await
            .expect("separately publish fixture video");
        let bars: Vec<u8> = (0..320 * 240)
            .flat_map(|i| {
                if i % 320 < 160 {
                    [157, 49, 216, 255]
                } else {
                    [90, 167, 43, 255]
                }
            })
            .collect();
        Some((permit, bars))
    } else {
        None
    };
    if picture.is_some() {
        super::launch_bracket_observer(&session, &dir);
    }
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
    tokio::time::timeout(Duration::from_secs(480), async {
        let mut witnessed = false;
        let mut stopped = false;
        let mut republished = false;
        let mut next_frame = tokio::time::Instant::now();
        while !dir.join("finish-stream").is_file() {
            if !witnessed && dir.join("observe-remote-counters").is_file() {
                witnessed = true;
                super::launch_witness(&session, &dir);
            }
            if picture.is_some() && dir.join("stop-fixture-video").is_file() {
                session
                    .stop_screen_share()
                    .await
                    .expect("withdraw fixture video");
                picture = None;
                std::fs::write(dir.join("fixture-video-stopped"), b"ok")
                    .expect("fixture video stopped");
            }
            if let Some((permit, bars)) = &picture
                && tokio::time::Instant::now() >= next_frame
            {
                session
                    .push_screen_bgra(*permit, bars, 320 * 4)
                    .expect("synthetic bars");
                next_frame = tokio::time::Instant::now() + Duration::from_millis(125);
            }
            if dir.join("stop-stream").is_file() && !stopped {
                session
                    .stop_app_audio()
                    .await
                    .expect("fixture source withdrawal");
                stopped = true;
                std::fs::write(dir.join("stream-stopped"), b"ok").expect("withdrawal marker");
            }
            if dir.join("republish-stream").is_file() && stopped && !republished {
                let former = permit;
                permit = session
                    .mute_handle()
                    .request_app_audio()
                    .expect("fresh synthetic publisher consent");
                session
                    .stop_app_audio_with_permit(former)
                    .await
                    .expect("late close leaves new consent intact");
                session
                    .start_app_audio_with_permit(permit)
                    .await
                    .expect("fixture source republication");
                session
                    .stop_app_audio_with_permit(former)
                    .await
                    .expect("late close leaves new publication intact");
                assert!(session.push_app_audio_pcm(former, &pcm).await.is_err());
                republished = true;
                std::fs::write(dir.join("stream-republished"), b"ok")
                    .expect("republication marker");
            }
            if !stopped || republished {
                session
                    .push_selected_app_audio_pcm(
                        permit,
                        pcm.clone(),
                        std::time::Instant::now() + Duration::from_millis(100),
                        || true,
                    )
                    .await
                    .expect("synthetic stream frame");
            }
            interval.tick().await;
        }
    })
    .await
    .expect("fixture deadline");
    session.stop_app_audio().await.expect("source stop");
    session.disconnect().await.expect("source disconnect");
}
