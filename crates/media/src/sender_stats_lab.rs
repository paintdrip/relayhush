//! PRIVATE synthetic diagnostic feature, deliberately absent from normal and
//! stable builds. Read-only stats on this fixture's already published mic; no
//! capture, samples, media control, permission change, user identifier output,
//! or network/export from this observer.
use super::{Room, State};
use livekit::prelude::{LocalAudioTrack, LocalTrack, TrackKind, TrackSource};
use livekit::webrtc::stats::RtcStats;
use serde::Deserialize;
use std::fs::{self, OpenOptions};
use std::io::{Read, Write};
use std::os::unix::fs::{FileTypeExt, MetadataExt, OpenOptionsExt};
use std::path::{Path, PathBuf};
use std::sync::{Arc, Mutex, Weak, atomic::Ordering};
use std::time::{Duration, Instant};
#[path = "sender_stats_metric.rs"]
mod metric;
use metric::{Reading, Summary, reduce};

const MAX_SEQUENCE: u32 = 64;
const POLL: Duration = Duration::from_millis(20);

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Fixture {
    user_id: i64,
    room_id: i64,
    host_netns: u64,
    private_netns: u64,
}
struct Scope {
    directory: PathBuf,
    uid: u32,
    fixture: Fixture,
}
fn owned_dir(path: &Path, uid: u32) -> bool {
    fs::symlink_metadata(path).is_ok_and(|m| m.is_dir() && m.uid() == uid && m.mode() & 0o077 == 0)
}
fn bounded_file(path: &Path, uid: u32, max: u64) -> Option<Vec<u8>> {
    let m = fs::symlink_metadata(path).ok()?;
    if !m.is_file() || m.uid() != uid || m.mode() & 0o077 != 0 || m.len() > max {
        return None;
    }
    let file = fs::File::open(path).ok()?;
    let mut bytes = Vec::new();
    file.take(max + 1).read_to_end(&mut bytes).ok()?;
    (bytes.len() as u64 == m.len()).then_some(bytes)
}
impl Scope {
    fn load(endpoint: &str) -> Option<Self> {
        if endpoint != "ws://127.0.0.1:8080" {
            return None;
        }
        let directory = PathBuf::from(std::env::var_os("RH_SYNTHETIC_SENDER_DIR")?);
        let root = directory.parent()?;
        if root.parent() != Some(Path::new("/tmp"))
            || !root.file_name()?.to_str()?.starts_with("rhgui-")
            || !matches!(directory.file_name()?.to_str()?, "a" | "b")
        {
            return None;
        }
        let uid = fs::metadata("/proc/self").ok()?.uid();
        if uid == 0
            || !owned_dir(root, uid)
            || !owned_dir(&directory, uid)
            || directory.canonicalize().ok()? != directory
        {
            return None;
        }
        let socket = directory.join("pulse.sock");
        if !fs::symlink_metadata(&socket).is_ok_and(|m| m.file_type().is_socket() && m.uid() == uid)
            || std::env::var_os("PULSE_SERVER")?.to_str()? != format!("unix:{}", socket.display())
        {
            return None;
        }
        let fixture: Fixture = serde_json::from_slice(&bounded_file(
            &directory.join("sender-scope.json"),
            uid,
            512,
        )?)
        .ok()?;
        if fixture.user_id <= 0
            || fixture.room_id <= 0
            || fixture.host_netns == 0
            || fixture.host_netns == fixture.private_netns
            || fs::metadata("/proc/self/ns/net").ok()?.ino() != fixture.private_netns
        {
            return None;
        }
        // The parent fixture also independently validates exact kernel dummy
        // addresses/routes. Reject any additional interface here before stats.
        let dev = fs::read_to_string("/proc/net/dev").ok()?;
        let mut interfaces: Vec<_> = dev
            .lines()
            .skip(2)
            .filter_map(|line| line.split_once(':').map(|(name, _)| name.trim()))
            .collect();
        interfaces.sort_unstable();
        if interfaces != ["lo", "rh-lab0"] {
            return None;
        }
        Some(Self {
            directory,
            uid,
            fixture,
        })
    }
    fn matches_room(&self, room: &Room) -> bool {
        room.name() == format!("space-{}", self.fixture.room_id)
            && relayhush_core::sfu_member_identity(room.local_participant().identity().as_str())
                .is_some_and(|(id, lease)| id == self.fixture.user_id && lease.is_some())
    }
    fn marker(&self, seq: u32, part: &str) -> bool {
        bounded_file(
            &self.directory.join(format!("sender-{seq}-{part}")),
            self.uid,
            1,
        )
        .as_deref()
            == Some(b"1")
    }
    fn write(&self, seq: u32, part: &str, bytes: &[u8]) -> Option<()> {
        if bytes.len() > 512 || !owned_dir(&self.directory, self.uid) {
            return None;
        }
        let temporary = self.directory.join(format!("sender-{seq}-{part}-pending"));
        let target = self.directory.join(format!("sender-{seq}-{part}"));
        if target.exists() {
            return None;
        }
        let mut f = OpenOptions::new()
            .write(true)
            .create_new(true)
            .mode(0o600)
            .open(&temporary)
            .ok()?;
        if f.write_all(bytes).is_err() {
            let _ = fs::remove_file(temporary);
            return None;
        }
        drop(f);
        fs::rename(temporary, target).ok()
    }
}

struct LocalMic {
    participant: String,
    sid: String,
    rtc_track: String,
    microphone_epoch: u64,
    track: LocalAudioTrack,
}
impl LocalMic {
    fn same(&self, other: &Self) -> bool {
        self.participant == other.participant
            && self.sid == other.sid
            && self.rtc_track == other.rtc_track
            && self.microphone_epoch == other.microphone_epoch
    }
}
fn selected(scope: &Scope, room: &Room, state: &Arc<Mutex<State>>) -> Option<LocalMic> {
    if !scope.matches_room(room) {
        return None;
    }
    let selected = state.lock().ok()?;
    if selected.mic_muted() || selected.diagnostic_mic.is_some() || selected.signals.revoked() {
        return None;
    }
    let track = selected.track.as_ref()?.clone();
    let rtc_track = track.rtc_track().id();
    let sid = track.sid().to_string();
    let microphone_epoch = selected.signals.microphone.0.load(Ordering::SeqCst);
    let permit = crate::UnmutePermit(microphone_epoch);
    if rtc_track.is_empty()
        || sid.is_empty()
        || microphone_epoch == 0
        || !selected.gate.permit_is_current(permit)
        || !selected.signals.accepts_mic(permit)
    {
        return None;
    }
    // Require one local published microphone, same SDK track and current permit.
    let participant = room.local_participant();
    let pubs = participant.track_publications();
    let mut microphones = pubs
        .values()
        .filter(|p| p.source() == TrackSource::Microphone && p.kind() == TrackKind::Audio);
    let publication = microphones.next()?;
    if microphones.next().is_some()
        || publication.is_muted()
        || publication.sid().to_string() != sid
    {
        return None;
    }
    let Some(LocalTrack::Audio(published)) = publication.track() else {
        return None;
    };
    if published.rtc_track().id() != rtc_track || !published.is_enabled() || published.is_muted() {
        return None;
    }
    Some(LocalMic {
        participant: participant.identity().to_string(),
        sid,
        rtc_track,
        microphone_epoch,
        track,
    })
}
/// SDK stats are intentionally untrusted: require exactly one linked outbound
/// audio stream and a MediaSource row for the actual local RTC track.
fn linked(
    participant: &str,
    sid: &str,
    rtc_track: &str,
    epoch: u64,
    stats: &[RtcStats],
) -> Option<Reading> {
    let mut outbound = stats.iter().filter_map(|s| match s {
        RtcStats::OutboundRtp(v) if v.stream.kind == "audio" => Some(v),
        _ => None,
    });
    let out = outbound.next()?;
    if outbound.next().is_some()
        || out.rtc.id.is_empty()
        || out.outbound.media_source_id.is_empty()
        || out.rtc.timestamp <= 0
    {
        return None;
    }
    let mut sources = stats.iter().filter_map(|s| match s {
        RtcStats::MediaSource(v) if v.rtc.id == out.outbound.media_source_id => Some(v),
        _ => None,
    });
    let source = sources.next()?;
    if sources.next().is_some()
        || source.source.kind != "audio"
        || source.source.track_identifier != rtc_track
        || source.rtc.timestamp <= 0
    {
        return None;
    }
    Some(Reading {
        participant: participant.to_owned(),
        sid: sid.to_owned(),
        rtc_track: rtc_track.to_owned(),
        outbound: out.rtc.id.clone(),
        source: source.rtc.id.clone(),
        microphone_epoch: epoch,
        outbound_stamp: out.rtc.timestamp,
        source_stamp: source.rtc.timestamp,
        packets: out.sent.packets_sent,
        bytes: out.sent.bytes_sent,
        seconds: source.audio.total_samples_duration,
        energy: source.audio.total_audio_energy,
    })
}
async fn sample(scope: &Scope, room: &Weak<Room>, state: &Weak<Mutex<State>>) -> Option<Reading> {
    let r = room.upgrade()?;
    let s = state.upgrade()?;
    let mic = selected(scope, &r, &s)?;
    // No application mutex or device lock held during SDK stats query.
    let stats = tokio::time::timeout(Duration::from_millis(450), mic.track.get_stats())
        .await
        .ok()?
        .ok()?;
    if !mic.same(&selected(scope, &r, &s)?) {
        return None;
    }
    linked(
        &mic.participant,
        &mic.sid,
        &mic.rtc_track,
        mic.microphone_epoch,
        &stats,
    )
}
fn alive(room: &Weak<Room>, state: &Weak<Mutex<State>>) -> bool {
    room.strong_count() > 0
        && state
            .upgrade()
            .is_some_and(|s| s.lock().is_ok_and(|v| !v.signals.revoked()))
}
async fn wait(
    scope: &Scope,
    room: &Weak<Room>,
    state: &Weak<Mutex<State>>,
    seq: u32,
    part: &str,
    deadline: Instant,
) -> bool {
    while Instant::now() < deadline && alive(room, state) {
        if scope.marker(seq, part) {
            return true;
        }
        tokio::time::sleep(POLL).await;
    }
    false
}
fn response(seq: u32, summary: Option<Summary>) -> Vec<u8> {
    let v = if let Some(s) = summary {
        serde_json::json!({"seq":seq,"status":"known","elapsed_ms":s.elapsed_ms,
            "duration_ms":s.duration_ms,"rms_ppm":s.rms_ppm,"packets":s.packets,"bytes":s.bytes})
    } else {
        serde_json::json!({"seq":seq,"status":"unknown"})
    };
    v.to_string().into_bytes()
}
pub(super) fn spawn(endpoint: &str, room: &Arc<Room>, state: &Arc<Mutex<State>>) {
    let Some(scope) = Scope::load(endpoint) else {
        return;
    };
    if !scope.matches_room(room) {
        return;
    }
    let room = Arc::downgrade(room);
    let state = Arc::downgrade(state);
    tokio::spawn(async move {
        let deadline = Instant::now() + Duration::from_secs(650);
        for seq in 1..=MAX_SEQUENCE {
            if !wait(&scope, &room, &state, seq, "begin", deadline).await {
                return;
            }
            let before = if scope.marker(seq, "end") {
                None
            } else {
                sample(&scope, &room, &state).await
            };
            let before_at = Instant::now();
            let before = before.filter(|_| !scope.marker(seq, "end"));
            if before.is_some() {
                let _ = scope.write(seq, "ack", b"1");
            }
            let ended = wait(
                &scope,
                &room,
                &state,
                seq,
                "end",
                deadline.min(Instant::now() + Duration::from_secs(5)),
            )
            .await;
            let summary = if let (true, Some(before)) = (ended, before) {
                sample(&scope, &room, &state).await.and_then(|after| {
                    reduce(
                        &before,
                        &after,
                        u32::try_from(before_at.elapsed().as_millis()).ok()?,
                    )
                })
            } else {
                None
            };
            if !alive(&room, &state) {
                return;
            }
            let _ = scope.write(seq, "result", &response(seq, summary));
            if !ended {
                return;
            }
        }
    });
}

#[cfg(test)]
mod tests {
    use super::*;
    fn rows() -> Vec<serde_json::Value> {
        vec![
            serde_json::json!({"type":"outbound-rtp","id":"out","timestamp":10,"kind":"audio",
                "mediaSourceId":"src","packetsSent":100,"bytesSent":25000}),
            serde_json::json!({"type":"media-source","id":"src","timestamp":10,"kind":"audio",
                "trackIdentifier":"rtc","totalAudioEnergy":0.5,"totalSamplesDuration":12.}),
        ]
    }
    fn read(rows: Vec<serde_json::Value>) -> Option<Reading> {
        let stats = rows
            .into_iter()
            .map(serde_json::from_value)
            .collect::<Result<Vec<RtcStats>, _>>()
            .unwrap();
        linked("fixture-participant", "fixture-sid", "rtc", 7, &stats)
    }
    #[test]
    fn exact_sdk_media_source_link_is_required_and_no_identity_is_serialized() {
        let v = read(rows()).unwrap();
        assert_eq!(v.packets, 100);
        assert_eq!(v.seconds, 12.);
        let mut missing = rows();
        missing.pop();
        assert!(read(missing).is_none());
        for (index, key, value) in [
            (0, "mediaSourceId", serde_json::json!("unrelated")),
            (0, "mediaSourceId", serde_json::json!("")),
            (1, "trackIdentifier", serde_json::json!("different track")),
            (1, "kind", serde_json::json!("video")),
            (1, "timestamp", serde_json::json!(0)),
        ] {
            let mut r = rows();
            r[index][key] = value;
            assert!(read(r).is_none());
        }
        let mut duplicate = rows();
        duplicate.push(duplicate[0].clone());
        assert!(read(duplicate).is_none());
        let mut duplicate = rows();
        duplicate.push(duplicate[1].clone());
        assert!(read(duplicate).is_none());
        assert_eq!(
            serde_json::from_slice::<serde_json::Value>(&response(1, None)).unwrap(),
            serde_json::json!({"seq":1,"status":"unknown"})
        );
    }
}
