#![cfg(all(feature = "sfu", target_os = "linux"))]
//! Actual signed member tokens, private LiveKit, separate native peer processes.
//! No physical device, real user, public uplink or exported token/PCM.
#[path = "../src/fixed_pcm.rs"]
mod fixed_pcm;
use futures_util::StreamExt;
use livekit::{
    prelude::*,
    webrtc::{audio_frame::AudioFrame, audio_stream::native::NativeAudioStream},
};
use std::{path::Path, time::Duration};
use tokio::time::{sleep, timeout};
const RATE: u32 = 48000;
fn mark(dir: &Path, s: &str) {
    std::fs::write(dir.join(s), b"ok").expect("private progress")
}
async fn wait(dir: &Path, s: &str, secs: u64) {
    timeout(Duration::from_secs(secs), async {
        while !dir.join(s).is_file() {
            sleep(Duration::from_millis(40)).await
        }
    })
    .await
    .expect("private phase deadline");
}
fn env(name: &str) -> String {
    std::env::var(name).expect("private fixture setting")
}
async fn connect(url: &str, token: &str) -> Room {
    let mut options = RoomOptions::default();
    options.auto_subscribe = true;
    options.join_retries = 0;
    options.connect_timeout = Duration::from_secs(8);
    timeout(Duration::from_secs(12), Room::connect(url, token, options))
        .await
        .ok()
        .and_then(Result::ok)
        .map(|(r, _)| r)
        .expect("private authenticated SFU connection")
}
async fn publish(room: &Room, hz: f64) -> tokio::task::JoinHandle<()> {
    let source = fixed_pcm::source::<1>();
    let track = LocalAudioTrack::create_audio_track(
        "revocation-fixture",
        RtcAudioSource::Native(source.clone()),
    );
    room.local_participant()
        .publish_track(
            LocalTrack::Audio(track),
            TrackPublishOptions {
                source: TrackSource::Microphone,
                dtx: false,
                red: false,
                ..Default::default()
            },
        )
        .await
        .expect("synthetic microphone");
    tokio::spawn(async move {
        let mut i = 0u32;
        loop {
            let frame = AudioFrame {
                data: (0..480)
                    .map(|j| {
                        ((std::f64::consts::TAU
                            * hz
                            * f64::from(i.wrapping_mul(480).wrapping_add(j))
                            / f64::from(RATE))
                        .sin()
                            * 8000.) as i16
                    })
                    .collect::<Vec<_>>()
                    .into(),
                sample_rate: RATE,
                num_channels: 1,
                samples_per_channel: 480,
            };
            if !matches!(
                timeout(Duration::from_secs(2), source.capture_frame(&frame)).await,
                Ok(Ok(()))
            ) {
                break;
            }
            i = i.wrapping_add(1);
            sleep(Duration::from_millis(10)).await;
        }
    })
}
async fn fresh_stream(room: &Room, who: &str) -> (NativeAudioStream, RemoteAudioTrack) {
    timeout(Duration::from_secs(16), async {
        loop {
            if let Some((_, p)) = room
                .remote_participants()
                .into_iter()
                .find(|(id, _)| id.as_str() == who)
            {
                for pubn in p.track_publications().values() {
                    if pubn.source() == TrackSource::Microphone
                        && let Some(RemoteTrack::Audio(track)) = pubn.track()
                    {
                        return (
                            NativeAudioStream::new(track.rtc_track(), RATE as i32, 1),
                            track,
                        );
                    }
                }
            }
            sleep(Duration::from_millis(25)).await;
        }
    })
    .await
    .expect("fresh authenticated receiver track")
}
async fn audible(room: &Room, who: &str, hz: f64) -> bool {
    let (mut stream, track) = fresh_stream(room, who).await;
    let before = track.get_stats().await.ok();
    let pcm = timeout(Duration::from_secs(10), async {
        let mut frames = Vec::new();
        while frames.len() < 24000 {
            let frame = stream.next().await.expect("decoded audio");
            if frames.is_empty() && frame.data.iter().all(|v| v.unsigned_abs() < 50) {
                continue;
            }
            frames.extend_from_slice(&frame.data);
        }
        frames
    })
    .await
    .expect("fresh decoded PCM");
    let (x, y) = pcm.iter().enumerate().fold((0., 0.), |(x, y), (i, v)| {
        let p = std::f64::consts::TAU * hz * i as f64 / f64::from(RATE);
        (x + f64::from(*v) * p.cos(), y + f64::from(*v) * p.sin())
    });
    let count = |rows: Option<Vec<livekit::webrtc::stats::RtcStats>>| {
        use livekit::webrtc::stats::RtcStats;
        rows.unwrap_or_default()
            .into_iter()
            .filter_map(|s| match s {
                RtcStats::InboundRtp(r) if r.stream.kind == "audio" => {
                    Some(r.received.packets_received)
                }
                _ => None,
            })
            .sum::<u64>()
    };
    (x * x + y * y) > 1e10 && count(track.get_stats().await.ok()) > count(before)
}
fn validate(url: &str, token: &str) -> u16 {
    let agent = ureq::Agent::new_with_config(
        ureq::config::Config::builder()
            .timeout_global(Some(Duration::from_secs(4)))
            .proxy(None)
            .max_redirects(0)
            .http_status_as_error(false)
            .build(),
    );
    agent
        .get(&format!(
            "{}/rtc/validate",
            url.replacen("ws://", "http://", 1)
        ))
        .header("Authorization", format!("Bearer {token}"))
        .call()
        .map(|r| r.status().as_u16())
        .unwrap_or(0)
}
async fn refreshed(room: &Room, initial: &str) -> String {
    timeout(Duration::from_secs(15), async {
        loop {
            let t = room.token();
            if !t.is_empty() && t != initial {
                return t;
            }
            sleep(Duration::from_millis(30)).await;
        }
    })
    .await
    .expect("actual refreshed token")
}
async fn denied(url: &str, old: &str, refresh: &str) {
    for token in [old, refresh] {
        assert_eq!(
            validate(url, token),
            403,
            "gateway must reject exact previously valid token"
        );
        let mut options = RoomOptions::default();
        options.join_retries = 0;
        options.connect_timeout = Duration::from_secs(3);
        assert!(
            matches!(
                timeout(Duration::from_secs(7), Room::connect(url, token, options)).await,
                Ok(Err(_))
            ),
            "old participant cannot reopen real LiveKit signaling"
        );
    }
}
async fn gone(room: &Room) {
    timeout(Duration::from_secs(12), async {
        while room.connection_state() != ConnectionState::Disconnected {
            sleep(Duration::from_millis(50)).await
        }
    })
    .await
    .expect("actual kicked peer disconnected");
}
async fn others_continue(room: &Room, sid: &ParticipantSid, peer: &str, hz: f64, old_c: &str) {
    assert_eq!(
        room.local_participant().sid(),
        *sid,
        "remaining participant must not reconnect"
    );
    assert_eq!(room.connection_state(), ConnectionState::Connected);
    timeout(Duration::from_secs(10), async {
        while room
            .remote_participants()
            .keys()
            .any(|id| id.as_str() == old_c)
        {
            sleep(Duration::from_millis(40)).await
        }
    })
    .await
    .expect("revoked peer gone from actual receiver");
    assert!(
        audible(room, peer, hz).await,
        "remaining peers exchange fresh decoded packets"
    );
    assert_eq!(room.local_participant().sid(), *sid);
}

#[tokio::test]
#[ignore = "requires explicit private gateway, isolated veth namespace and generated credentials"]
async fn real_gateway_revocation_peer() {
    let role = env("RH_REVOKE_ROLE");
    let dir_env = env("RH_REVOKE_DIR");
    let dir = Path::new(&dir_env);
    let url = env("RH_REVOKE_URL");
    let original = env("RH_REVOKE_TOKEN");
    assert!(matches!(role.as_str(), "a" | "b" | "c") && url.starts_with("ws://127.0.0.1:"));
    // The host's signaling address is deliberately inaccessible from this
    // separate veth client namespace even with the signed token.
    let upstream = env("RH_REVOKE_DIRECT");
    assert!(upstream.starts_with("192.0.2.1:"));
    assert!(
        std::net::TcpStream::connect_timeout(
            &upstream.parse().expect("private test address"),
            Duration::from_secs(2)
        )
        .is_err(),
        "direct upstream exposed to client network"
    );
    let a = env("RH_REVOKE_A");
    let b = env("RH_REVOKE_B");
    let c = env("RH_REVOKE_C");
    let room = connect(&url, &original).await;
    let me = room.local_participant().identity().to_string();
    let (own, other, other_hz) = match role.as_str() {
        "a" => (400., b.as_str(), 700.),
        "b" => (700., a.as_str(), 400.),
        _ => (900., a.as_str(), 400.),
    };
    assert_eq!(
        me,
        match role.as_str() {
            "a" => &a,
            "b" => &b,
            _ => &c,
        }
        .as_str()
    );
    let sid = room.local_participant().sid();
    let feed = publish(&room, own).await;
    mark(dir, &format!("{role}-joined"));
    assert!(audible(&room, other, other_hz).await);
    if role == "a" {
        assert!(audible(&room, &c, 900.).await);
    }
    let refresh = refreshed(&room, &original).await;
    assert_eq!(
        validate(&url, &refresh),
        200,
        "genuine refreshed JWT accepted for live lease"
    );
    mark(dir, &format!("{role}-baseline"));
    if role == "c" {
        gone(&room).await; // No voluntary close or shutdown before server eviction.
        denied(&url, &original, &refresh).await;
        feed.abort();
        mark(dir, "c-revoked");
        wait(dir, "c2-ready", 25).await;
        let new_token = std::fs::read_to_string(dir.join("c2-token")).expect("private new grant");
        let second = connect(&url, &new_token).await;
        let new_identity = second.local_participant().identity().to_string();
        assert_ne!(new_identity, c);
        assert_eq!(
            relayhush_core::sfu_member_identity(&new_identity).map(|(id, _)| id),
            relayhush_core::sfu_member_identity(&c).map(|(id, _)| id)
        );
        let feed = publish(&second, 900.).await;
        assert!(audible(&second, &a, 400.).await);
        let fresh = refreshed(&second, &new_token).await;
        assert_eq!(validate(&url, &fresh), 200);
        mark(dir, "c2-connected");
        // No C2 heartbeat. Expiry must evict from active media.
        timeout(Duration::from_secs(110), async {
            while second.connection_state() != ConnectionState::Disconnected {
                sleep(Duration::from_millis(80)).await
            }
        })
        .await
        .expect("expired lease disconnected by server");
        denied(&url, &new_token, &fresh).await;
        feed.abort();
        mark(dir, "c2-expired");
        return;
    }
    wait(dir, "left-c", 35).await;
    others_continue(&room, &sid, other, other_hz, &c).await;
    mark(dir, &format!("{role}-after-leave"));
    wait(dir, "c2-connected", 35).await;
    let new_id =
        std::fs::read_to_string(dir.join("c2-identity")).expect("new private session identity");
    assert!(audible(&room, &new_id, 900.).await);
    assert_eq!(room.local_participant().sid(), sid);
    mark(dir, &format!("{role}-new-c"));
    wait(dir, "c2-expired", 115).await;
    others_continue(&room, &sid, other, other_hz, &new_id).await;
    mark(dir, &format!("{role}-after-expiry"));
    wait(dir, "restart-control", 30).await;
    gone(&room).await; // server startup invalidates all ephemeral call leases
    denied(&url, &original, &refresh).await;
    feed.abort();
    mark(dir, &format!("{role}-after-restart"));
}
