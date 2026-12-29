//! Private Linux harness only. Do not retain PCM, session identifiers or raw WebRTC reports.
use super::*;
use livekit::webrtc::stats::RtcStats;
use std::path::Path;
#[path = "../tests/support/participant_mix_source.rs"]
mod runner;
#[tokio::test]
#[ignore = "private Pulse, TEST-NET and two independently authenticated GPUI members are required"]
async fn synthetic_gui_stream_source() {
    runner::run().await
}

#[path = "gui_fixture_counts.rs"]
mod counters;
use counters::{Reading, delta};

async fn read(room: &Room, who: &str) -> Reading {
    let mut r = Reading::default();
    let Some((_, peer)) = room
        .remote_participants()
        .into_iter()
        .find(|(id, _)| id.as_str() == who)
    else {
        return r;
    };
    let pubs = peer.track_publications();
    let mut mics = pubs
        .values()
        .filter(|p| p.source() == TrackSource::Microphone && p.kind() == TrackKind::Audio);
    let Some(p) = mics.next() else { return r };
    if mics.next().is_some() {
        r.published = 2;
        return r;
    }
    r.published = 1;
    r.muted = p.is_muted().into();
    r.sub = p.is_subscribed().into();
    r.sid = p.sid().to_string();
    let Some(RemoteTrack::Audio(track)) = p.track() else {
        return r;
    };
    r.enabled = (p.is_enabled() && track.is_enabled()).into();
    if r.enabled != 1 || r.sub != 1 || r.muted == 1 {
        return r;
    }
    let Ok(Ok(stats)) =
        tokio::time::timeout(std::time::Duration::from_millis(450), track.get_stats()).await
    else {
        return r;
    };
    // This API is scoped to the track's own transceiver receiver, unlike room-wide stats.
    let mut inbound = stats.iter().filter_map(|stat| match stat {
        RtcStats::InboundRtp(x)
            if x.stream.kind == "audio" && !x.rtc.id.is_empty() && x.rtc.timestamp > 0 =>
        {
            Some(x)
        }
        _ => None,
    });
    let Some(x) = inbound.next() else { return r };
    if inbound.next().is_some() {
        return r;
    }
    r.stream = x.rtc.id.clone();
    r.stamp = x.rtc.timestamp;
    r.packets = x.received.packets_received;
    r.bytes = x.inbound.bytes_received;
    r.concealed = x.inbound.concealed_samples;
    r.seconds = x.inbound.total_samples_duration;
    r.energy = x.inbound.total_audio_energy;
    r
}
fn launch_witness(session: &VoiceSession, dir: &Path) {
    // Already in a private fixture that generated these members. No actor, grant,
    // address, raw stats ID, RTP payload, sample or PCM enters the output file.
    let member = |key| {
        std::env::var(key)
            .ok()
            .and_then(|raw| raw.parse::<u64>().ok())
            .filter(|n| *n > 0)
            .map(|n| format!("user-{n}"))
    };
    let (Some(a), Some(b)) = (member("RH_GUI_FIXTURE_A"), member("RH_GUI_FIXTURE_B")) else {
        return;
    };
    if a == b || !session.is_connected() || session.is_deafened() {
        return;
    }
    let dir = dir.to_path_buf();
    let room = session.room.clone();
    let guard = session.signals.clone();
    tokio::spawn(async move {
        let (a0, b0) = tokio::join!(read(&room, &a), read(&room, &b));
        tokio::time::sleep(std::time::Duration::from_millis(1150)).await;
        if guard.revoked() || guard.output.blocked() {
            return;
        }
        let (a1, b1) = tokio::join!(read(&room, &a), read(&room, &b));
        if guard.revoked() || guard.output.blocked() {
            return;
        }
        let values = serde_json::json!({"a":delta(&a0,&a1),"b":delta(&b0,&b1)});
        let tmp = dir.join("counter-pending");
        if std::fs::write(&tmp, values.to_string()).is_ok() {
            let _ = std::fs::rename(tmp, dir.join("remote-counter-summary"));
        }
    });
}
