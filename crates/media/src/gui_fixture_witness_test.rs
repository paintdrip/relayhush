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

fn fixture_peer(room: &Room, who: &str) -> Option<RemoteParticipant> {
    let target = relayhush_core::sfu_member_identity(who)?.0;
    let mut peers = room.remote_participants().into_iter().filter(|(id, _)| {
        relayhush_core::sfu_member_identity(id.as_str()).is_some_and(|(u, _)| u == target)
    });
    let (_, peer) = peers.next()?;
    peers.next().is_none().then_some(peer)
}

async fn read(room: &Room, who: &str) -> Reading {
    let mut r = Reading::default();
    let Some(peer) = fixture_peer(room, who) else {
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
    r.inserted = x.inbound.inserted_samples_for_deceleration;
    r.removed = x.inbound.removed_samples_for_acceleration;
    r.emitted = x.inbound.jitter_buffer_emitted_count;
    r.seconds = x.inbound.total_samples_duration;
    r.energy = x.inbound.total_audio_energy;
    r
}
#[path = "gui_fixture_pcm_bands.rs"]
mod bands;

fn eligible_microphone(room: &Room, who: &str) -> Option<(String, RemoteAudioTrack)> {
    let peer = fixture_peer(room, who)?;
    let pubs = peer.track_publications();
    let mut mics = pubs
        .values()
        .filter(|p| p.source() == TrackSource::Microphone && p.kind() == TrackKind::Audio);
    let p = mics.next()?;
    if mics.next().is_some() || !p.is_subscribed() || !p.is_enabled() || p.is_muted() {
        return None;
    }
    match p.track()? {
        RemoteTrack::Audio(t) if t.is_enabled() => Some((p.sid().to_string(), t)),
        _ => None,
    }
}

async fn heard_bands(room: &Room, guard: &Signals, who: &str) -> Option<[i64; 7]> {
    use livekit::webrtc::audio_stream::native::NativeAudioStream;
    if guard.revoked() || guard.output.blocked() {
        return None;
    }
    let (sid, t) = eligible_microphone(room, who)?;
    // No set_subscribed, enable, volume, track replacement or device access:
    // attach a temporary passive sink only to C's existing authorized receiver.
    let mut sink = NativeAudioStream::new(t.rtc_track(), 48000, 1);
    let mut pcm = Vec::with_capacity(48000);
    tokio::time::timeout(std::time::Duration::from_secs(2), async {
        while pcm.len() < 48000 {
            let frame = sink.next().await?;
            if guard.revoked()
                || guard.output.blocked()
                || !t.is_enabled()
                || frame.sample_rate != 48000
                || frame.num_channels != 1
                || frame.data.is_empty()
                || frame.data.len() > 4800
                || frame.samples_per_channel as usize != frame.data.len()
            {
                return None;
            }
            let n = (48000 - pcm.len()).min(frame.data.len());
            pcm.extend_from_slice(&frame.data[..n]);
        }
        Some(())
    })
    .await
    .ok()??;
    drop(sink);
    if guard.revoked() || guard.output.blocked() || eligible_microphone(room, who)?.0 != sid {
        return None;
    }
    // Bounded raw buffer lives only inside this private test process. No PCM is written.
    tokio::task::spawn_blocking(move || bands::reduce(&pcm))
        .await
        .ok()?
}

fn fixture_members() -> Option<(String, String)> {
    // Already in a private fixture that generated these members. No actor, grant,
    // address, raw stats ID, RTP payload, sample or PCM enters the output file.
    let member = |key| {
        std::env::var(key)
            .ok()
            .and_then(|raw| raw.parse::<u64>().ok())
            .filter(|n| *n > 0)
            .map(|n| format!("user-{n}"))
    };
    let a = member("RH_GUI_FIXTURE_A")?;
    let b = member("RH_GUI_FIXTURE_B")?;
    (a != b).then_some((a, b))
}

#[path = "gui_fixture_bracket_test.rs"]
mod brackets;

fn launch_bracket_observer(session: &VoiceSession, dir: &Path) {
    if let Some((a, b)) = fixture_members()
        && session.is_connected()
        && !session.is_deafened()
    {
        brackets::listen(
            session.room.clone(),
            session.signals.clone(),
            dir.to_path_buf(),
            a,
            b,
        );
    }
}

fn launch_witness(session: &VoiceSession, dir: &Path) {
    let Some((a, b)) = fixture_members() else {
        return;
    };
    if !session.is_connected() || session.is_deafened() {
        return;
    }
    let dir = dir.to_path_buf();
    let room = session.room.clone();
    let guard = session.signals.clone();
    let band_room = room.clone();
    let band_guard = guard.clone();
    let band_dir = dir.clone();
    let band_a = a.clone();
    let band_b = b.clone();
    tokio::spawn(async move {
        let (ai, bi) = tokio::join!(
            heard_bands(&band_room, &band_guard, &band_a),
            heard_bands(&band_room, &band_guard, &band_b)
        );
        if band_guard.revoked() || band_guard.output.blocked() {
            return;
        }
        let tmp = band_dir.join("band-pending");
        let value = serde_json::json!({"a":ai,"b":bi});
        if std::fs::write(&tmp, value.to_string()).is_ok() {
            let _ = std::fs::rename(tmp, band_dir.join("active-decoder-bands"));
        }
    });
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
