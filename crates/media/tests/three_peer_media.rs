#![cfg(all(feature = "sfu", target_os = "linux"))]
//! Production SFU adapter group test, each client in a different private network namespace.
use relayhush_media::{ScreenGeometry, VoiceSession};
use std::{path::Path, time::Duration};
use tokio::time::{Instant, sleep, timeout};

fn mark(dir: &Path, name: &str) {
    std::fs::write(dir.join(name), b"ok").expect("group marker");
}
async fn wait(dir: &Path, name: &str) {
    timeout(Duration::from_secs(30), async {
        while !dir.join(name).is_file() {
            sleep(Duration::from_millis(50)).await;
        }
    })
    .await
    .expect("group phase deadline");
}

#[tokio::test]
#[ignore = "requires isolated three-namespace SFU group lab and private virtual audio devices"]
async fn production_group_peer() {
    let role = std::env::var("RH_LAB_ROLE").expect("role");
    assert!(matches!(role.as_str(), "a" | "b" | "c"));
    let marker_dir = std::env::var("RH_LAB_MARKERS").expect("markers");
    let dir = Path::new(&marker_dir);
    let mut peers: Vec<_> = std::env::var("RH_LAB_OTHER")
        .expect("other identities")
        .split(',')
        .map(str::to_string)
        .collect();
    peers.sort();
    assert_eq!(peers.len(), 2);
    let url = std::env::var("RH_LAB_URL").expect("lab URL");
    let token = std::env::var("RH_LAB_TOKEN").expect("own token");
    let mut session = VoiceSession::connect(&url, &token)
        .await
        .expect("group production connect");
    assert!(session.is_muted());
    let output = session
        .playout_devices()
        .into_iter()
        .find(|dev| dev.name == "RH_LAB_OUT")
        .expect("group virtual output");
    session
        .select_playout_device(&output.id)
        .expect("group select output");
    if role != "c" {
        let mic = session
            .recording_devices()
            .into_iter()
            .find(|dev| dev.name == "RH_LAB_MIC")
            .expect("group virtual input");
        session
            .select_recording_device(&mic.id)
            .await
            .expect("group select input");
    }
    timeout(Duration::from_secs(20), async {
        while session.participants() != peers {
            sleep(Duration::from_millis(50)).await;
        }
    })
    .await
    .expect("both expected remote identities");
    mark(dir, &format!("{role}-joined"));
    wait(dir, "start-group").await;
    if role != "c" {
        session.set_muted(false).await.expect("group mic publish");
        assert!(!session.is_muted());
    } else {
        assert!(session.is_muted());
    }
    mark(dir, &format!("{role}-ready"));
    wait(dir, "group-voice-verified").await;
    if role == "a" {
        let geometry = ScreenGeometry::new(320, 240, 10).expect("group frame geometry");
        let permit = session
            .start_screen_share(geometry)
            .await
            .expect("group publish screen");
        mark(dir, "a-screen-started");
        let start = Instant::now();
        while !dir.join("c-screen-verified").is_file() {
            assert!(start.elapsed() < Duration::from_secs(25));
            let color = if (start.elapsed().as_millis() / 700).is_multiple_of(2) {
                [16, 230, 16, 255]
            } else {
                [16, 16, 230, 255]
            };
            session
                .push_screen_bgra(permit, &color.repeat(320 * 240), 320 * 4)
                .expect("group frame push");
            sleep(Duration::from_millis(125)).await;
        }
        let health = session.media_health().await.screen;
        assert_eq!(health.encoded_width, Some(320));
        assert_eq!(health.encoded_height, Some(240));
        assert!(health.bytes_sent.unwrap_or(0) > 0);
        assert!(health.packets_sent.unwrap_or(0) > 0);
        session
            .stop_screen_share()
            .await
            .expect("group stop screen");
        mark(dir, "a-screen-stopped");
    } else if role == "c" {
        wait(dir, "a-screen-started").await;
        let publisher = std::env::var("RH_LAB_PUBLISHER").expect("publisher identity");
        let screen = timeout(Duration::from_secs(10), async {
            loop {
                if let Some(screen) = session
                    .available_screens()
                    .into_iter()
                    .find(|s| s.participant == publisher)
                {
                    return screen;
                }
                sleep(Duration::from_millis(50)).await;
            }
        })
        .await
        .expect("group remote screen");
        let mut receiver = session
            .open_screen_receiver(&screen.track_sid)
            .await
            .expect("group explicit selection");
        timeout(Duration::from_secs(15), async {
            let (mut green, mut red) = (false, false);
            while !(green && red) {
                let Ok(Some(frame)) = receiver.next_frame().await else {
                    continue;
                };
                assert_eq!((frame.width, frame.height), (320, 240));
                let px = &frame.bgra[(120 * 320 + 160) * 4..];
                green |= px[1] > 170 && px[2] < 60 && px[0] < 60;
                red |= px[2] > 170 && px[1] < 60 && px[0] < 60;
            }
        })
        .await
        .expect("group changing decoded screen");
        drop(receiver);
        mark(dir, "c-screen-verified");
    }
    wait(dir, "a-screen-stopped").await;
    session.disconnect().await.expect("group clean disconnect");
}
