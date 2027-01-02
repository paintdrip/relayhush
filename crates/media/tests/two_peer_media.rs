#![cfg(all(feature = "sfu", target_os = "linux"))]
//! Two independent processes use the real app's VoiceSession and virtual PulseAudio endpoints.
use relayhush_media::{LatestScreenFrame, ScreenGeometry, VoiceSession};
use std::{path::Path, time::Duration};
use tokio::time::{Instant, sleep, timeout};

const WIDTH: u32 = 320;
const HEIGHT: u32 = 240;

fn mark(dir: &Path, name: &str) {
    std::fs::write(dir.join(name), b"ok").expect("write lab marker");
}

async fn wait_for(dir: &Path, name: &str) {
    timeout(Duration::from_secs(30), async {
        while !dir.join(name).is_file() {
            sleep(Duration::from_millis(50)).await;
        }
    })
    .await
    .expect("phase deadline");
}

async fn wait_peer(session: &VoiceSession, expected: &str) {
    timeout(Duration::from_secs(15), async {
        while session.participants() != [expected.to_string()] {
            sleep(Duration::from_millis(50)).await;
        }
    })
    .await
    .expect("sole distinct peer did not arrive");
}

fn bgra(red: bool) -> Vec<u8> {
    let color = if red {
        [8, 24, 230, 255]
    } else {
        [230, 24, 8, 255]
    };
    color.repeat((WIDTH * HEIGHT) as usize)
}

#[tokio::test]
#[ignore = "requires isolated SFU, explicitly synthetic private PulseAudio endpoints and lab coordinator"]
async fn production_session_peer() {
    let role = std::env::var("RH_LAB_ROLE").expect("lab role");
    assert!(matches!(role.as_str(), "a" | "b"));
    let marker_dir = std::env::var("RH_LAB_MARKERS").expect("private marker path");
    let dir = Path::new(&marker_dir);
    let url = std::env::var("RH_LAB_URL").expect("lab URL");
    let token = std::env::var("RH_LAB_TOKEN").expect("own token");
    let other = std::env::var("RH_LAB_OTHER").expect("other identity");
    let mut session = VoiceSession::connect(&url, &token)
        .await
        .expect("production session connect");
    assert!(session.is_muted());
    assert!(session.available_screens().is_empty());
    let mic = session
        .recording_devices()
        .into_iter()
        .find(|dev| dev.name == "RH_LAB_MIC")
        .expect("explicit virtual input");
    let alt_mic = session
        .recording_devices()
        .into_iter()
        .find(|dev| dev.name == "RH_LAB_ALT")
        .expect("explicit alternate virtual input");
    let output = session
        .playout_devices()
        .into_iter()
        .find(|dev| dev.name == "RH_LAB_OUT")
        .expect("explicit virtual output");
    session
        .select_recording_device(&mic.id)
        .await
        .expect("select virtual mic");
    session
        .select_playout_device(&output.id)
        .expect("select virtual output");
    wait_peer(&session, &other).await;
    mark(dir, &format!("{role}-joined"));
    wait_for(dir, "start-voice").await;
    let permit = session
        .mute_handle()
        .request_unmute()
        .expect("explicit mic intent");
    session
        .unmute_with_permit(permit)
        .await
        .expect("publish virtual mic");
    assert!(!session.is_muted());
    mark(dir, &format!("{role}-talking"));
    wait_for(dir, "voice-verified").await;
    let health = session.media_health().await;
    assert!(health.audio.bytes_sent.unwrap_or(0) > 0);
    assert!(health.audio.packets_sent.unwrap_or(0) > 0);
    if role == "a" {
        session.set_muted(true).await.expect("production mute");
        assert!(session.is_muted());
        assert!(session.unmute_with_permit(permit).await.is_err());
        mark(dir, "a-muted");
    }
    wait_for(dir, "mute-verified").await;
    if role == "a" {
        session
            .select_recording_device(&alt_mic.id)
            .await
            .expect("switch virtual input");
        assert!(session.is_muted());
        session
            .select_recording_device(&mic.id)
            .await
            .expect("restore virtual input");
        assert!(session.is_muted());
        mark(dir, "a-selector-verified");
        session
            .set_muted(false)
            .await
            .expect("explicit reactivation");
        assert!(!session.is_muted());
        mark(dir, "a-reactivated");
    }
    wait_for(dir, "reactivation-verified").await;
    if role == "a" {
        mark(dir, "a-diag-screen-enter");
        let geometry =
            ScreenGeometry::new(WIDTH, HEIGHT, 10).expect("fixed virtual frame geometry");
        let share = session
            .start_screen_share(geometry)
            .await
            .expect("publish production screen");
        mark(dir, "a-screen-started");
        let start = Instant::now();
        let mut accepted = 0;
        while !dir.join("b-moving-verified").is_file() {
            assert!(
                start.elapsed() < Duration::from_secs(35),
                "screen verification deadline"
            );
            let red = (start.elapsed().as_millis() / 700).is_multiple_of(2);
            if session
                .push_screen_bgra(share, &bgra(red), WIDTH * 4)
                .expect("push real screen transport frame")
            {
                accepted += 1;
            }
            sleep(Duration::from_millis(125)).await;
        }
        assert!(accepted >= 2);
        mark(dir, "a-diag-moving-confirmed");
        // The subscriber has already received moving pixels. A change-driven
        // source now produces a single final green frame, immediately after a
        // successfully delivered red frame, then NO additional callbacks.
        let cadence = Duration::from_millis(100);
        let mut slot = LatestScreenFrame::default();
        slot.replace(bgra(true));
        let send = |frame: &Vec<u8>| session.push_screen_bgra(share, frame, WIDTH * 4);
        let accepted_at = timeout(Duration::from_secs(8), async {
            loop {
                let t = std::time::Instant::now();
                if slot.deliver(t, cadence, send).unwrap() {
                    break t;
                }
                sleep(Duration::from_millis(20)).await;
            }
        })
        .await
        .expect("last red baseline accepted");
        mark(dir, "a-diag-red-accepted");
        slot.replace([8u8, 230, 24, 255].repeat((WIDTH * HEIGHT) as usize));
        assert!(
            !slot
                .deliver(accepted_at + Duration::from_millis(1), cadence, send)
                .unwrap()
        );
        timeout(Duration::from_secs(8), async {
            while slot.has_pending() {
                sleep(Duration::from_millis(20)).await;
                slot.deliver(std::time::Instant::now(), cadence, send)
                    .unwrap();
            }
        })
        .await
        .expect("final capture did not survive native backpressure");
        mark(dir, "a-diag-final-accepted");
        wait_for(dir, "b-screen-verified").await;
        mark(dir, "a-diag-consumer-verified");

        let screen_health = session.media_health().await.screen;
        assert!(screen_health.bytes_sent.unwrap_or(0) > 0);
        assert!(screen_health.packets_sent.unwrap_or(0) > 0);
        assert_eq!(screen_health.encoded_width, Some(WIDTH));
        assert_eq!(screen_health.encoded_height, Some(HEIGHT));
        mark(dir, "a-diag-health-verified");
        session
            .stop_screen_share()
            .await
            .expect("stop production screen");
        assert!(
            session
                .push_screen_bgra(share, &bgra(true), WIDTH * 4)
                .is_err()
        );
        mark(dir, "a-screen-stopped");
    } else {
        mark(dir, "b-diag-screen-enter");
        wait_for(dir, "a-screen-started").await;
        let screens = timeout(Duration::from_secs(15), async {
            loop {
                let screens = session.available_screens();
                if !screens.is_empty() {
                    return screens;
                }
                sleep(Duration::from_millis(50)).await;
            }
        })
        .await
        .expect("remote screen advertisement");
        assert_eq!(screens.len(), 1);
        assert_eq!(screens[0].participant, other);
        mark(dir, "b-diag-advertised");
        assert!(session.open_screen_receiver("invalid-track").await.is_err());
        mark(dir, "b-diag-invalid-refused");
        let mut receiver = session
            .open_screen_receiver(&screens[0].track_sid)
            .await
            .expect("explicit production screen selection");
        mark(dir, "b-diag-initial-selected");
        timeout(Duration::from_secs(15), async {
            let (mut red, mut blue) = (false, false);
            while !(red && blue) {
                let Ok(Some(frame)) = receiver.next_frame().await else {
                    continue;
                };
                assert_eq!((frame.width, frame.height), (WIDTH, HEIGHT));
                let px = &frame.bgra[((WIDTH * HEIGHT / 2 + WIDTH / 2) * 4) as usize..];
                red |= px[2] > 170 && px[0] < 60 && px[1] < 80;
                blue |= px[0] > 170 && px[2] < 60 && px[1] < 80;
            }
        })
        .await
        .expect("both changing decoded remote colors");
        mark(dir, "b-diag-initial-colors");
        // The sender is still changing frames. Replace the exact view permit
        // before the old receiver drops, then run delayed cleanup from the
        // old cancellation. Neither may revoke the newly selected receiver.
        let guard = session.mute_handle();
        guard.cancel_viewing_now();
        let next = guard.request_screen_view();
        mark(dir, "b-diag-new-permit");
        assert!(
            receiver
                .next_frame()
                .await
                .expect("old view revoked")
                .is_none()
        );
        mark(dir, "b-diag-old-revoked");
        drop(receiver);
        mark(dir, "b-diag-old-dropped");
        let mut receiver = session
            .open_screen_receiver_with_permit(&screens[0].track_sid, next)
            .await
            .expect("new explicit selection survives stale receiver drop");
        mark(dir, "b-diag-replacement-selected");
        guard
            .cleanup_cancelled_view_now()
            .expect("delayed cleanup of old view");
        mark(dir, "b-diag-stale-cleaned");
        timeout(Duration::from_secs(10), async {
            loop {
                if let Ok(Some(frame)) = receiver.next_frame().await {
                    assert_eq!((frame.width, frame.height), (WIDTH, HEIGHT));
                    break;
                }
            }
        })
        .await
        .expect("delayed cleanup cannot cancel the replacement view");
        mark(dir, "b-diag-replacement-frame");
        mark(dir, "b-moving-verified");
        timeout(Duration::from_secs(12), async {
            loop {
                let Ok(Some(frame)) = receiver.next_frame().await else {
                    continue;
                };
                let px = &frame.bgra[((WIDTH * HEIGHT / 2 + WIDTH / 2) * 4) as usize..];
                if px[1] > 170 && px[0] < 60 && px[2] < 80 {
                    break;
                }
            }
        })
        .await
        .expect("single final green repaint was not decoded remotely");
        mark(dir, "b-final-green-decoded");

        session
            .mute_handle()
            .stop_viewing_now()
            .expect("cancel viewing");
        mark(dir, "b-diag-stop-issued");
        assert!(
            receiver
                .next_frame()
                .await
                .expect("revoked receiver")
                .is_none()
        );
        drop(receiver);
        mark(dir, "b-diag-stop-revoked");
        mark(dir, "b-screen-verified");
        wait_for(dir, "a-screen-stopped").await;
        timeout(Duration::from_secs(15), async {
            while !session.available_screens().is_empty() {
                sleep(Duration::from_millis(50)).await;
            }
        })
        .await
        .expect("remote publication removed");
        mark(dir, "b-screen-unpublished");
    }
    wait_for(dir, "b-screen-unpublished").await;
    session
        .disconnect()
        .await
        .expect("disconnect production peer");
    mark(dir, &format!("{role}-left"));
    wait_for(dir, "rejoin").await;
    let mut session = VoiceSession::connect(&url, &token)
        .await
        .expect("production rejoin");
    assert!(session.is_muted());
    assert!(session.unmute_with_permit(permit).await.is_err());
    wait_peer(&session, &other).await;
    assert!(session.available_screens().is_empty());
    mark(dir, &format!("{role}-rejoined"));
    wait_for(dir, "finish").await;
    session.disconnect().await.expect("clean final disconnect");
}
