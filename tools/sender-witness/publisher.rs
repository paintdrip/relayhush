//! Ephemeral Linux instrument, never added to the ordinary member repository or a release.
//! Only reads stats from the already transmitting current microphone; no new track or device.
use super::{LocalAudioTrack, State, UnmutePermit};
use livekit::webrtc::stats::RtcStats;
use std::{
    fs,
    io::{Read, Write},
    os::unix::fs::{MetadataExt, OpenOptionsExt},
    path::{Path, PathBuf},
    sync::{Mutex, Weak},
    time::{Duration, Instant},
};
#[path = "fixture_publisher_math.rs"]
mod math;
use math::{Point, interval};
type StateRef = Weak<Mutex<State>>;
type Key = (u64, String, String);

fn owned(p: &Path, uid: u32, directory: bool) -> bool {
    fs::symlink_metadata(p).is_ok_and(|m| {
        !m.file_type().is_symlink()
            && m.uid() == uid
            && m.mode() & 0o077 == 0
            && if directory { m.is_dir() } else { m.is_file() }
    })
}
fn marker(p: &Path, uid: u32) -> bool {
    if !owned(p, uid, false) {
        return false;
    }
    let Ok(a) = fs::symlink_metadata(p) else {
        return false;
    };
    if a.len() != 1 {
        return false;
    }
    let Ok(f) = fs::File::open(p) else {
        return false;
    };
    if !f.metadata().is_ok_and(|b| {
        b.ino() == a.ino() && b.dev() == a.dev() && b.uid() == uid && b.is_file() && b.len() == 1
    }) {
        return false;
    }
    let mut b = Vec::new();
    f.take(2).read_to_end(&mut b).is_ok() && b == b"1"
}
fn private() -> Option<(PathBuf, PathBuf, u32)> {
    let uid = fs::metadata("/proc/self").ok()?.uid();
    if uid == 0 {
        return None;
    }
    let d = std::env::current_dir().ok()?;
    if !matches!(d.file_name()?.to_str()?, "a" | "b")
        || d.canonicalize().ok()? != d
        || !owned(&d, uid, true)
    {
        return None;
    }
    let root = d.parent()?;
    let tag = root.file_name()?.to_str()?.strip_prefix("rhgui-")?;
    if root.parent() != Some(Path::new("/tmp"))
        || tag.len() != 8
        || !tag
            .bytes()
            .all(|c| c.is_ascii_lowercase() || c.is_ascii_digit() || c == b'_')
        || !owned(root, uid, true)
        || !marker(&d.join("enable-private-publisher-witness"), uid)
    {
        return None;
    }
    let c = root.join("c");
    Some((d, c, uid))
}
fn current(w: &StateRef) -> Option<(Key, LocalAudioTrack)> {
    let state = w.upgrade()?;
    let s = state.lock().ok()?;
    let t = s.track.as_ref()?;
    let epoch = s.gate.epoch;
    if s.mic_muted() || !s.signals.accepts_mic(UnmutePermit(epoch)) || s.signals.revoked() {
        return None;
    }
    Some(((epoch, t.sid().to_string(), t.rtc_track().id()), t.clone()))
}
async fn sample(w: &StateRef) -> Result<(Point, u64), &'static str> {
    let (key, track) = current(w).ok_or("INACTIVE")?;
    let start = Instant::now();
    let stats = tokio::time::timeout(Duration::from_millis(220), track.get_stats())
        .await
        .map_err(|_| "CALLBACK")?
        .map_err(|_| "NO_STATS")?;
    if current(w).map(|p| p.0).as_ref() != Some(&key) {
        return Err("SCOPE");
    }
    let mut outputs = stats.iter().filter_map(|s| match s {
        RtcStats::OutboundRtp(v) if v.stream.kind == "audio" => Some(v),
        _ => None,
    });
    let o = outputs.next().ok_or("NO_OUTBOUND")?;
    if outputs.next().is_some() || o.rtc.id.is_empty() || o.outbound.media_source_id.is_empty() {
        return Err("NO_OUTBOUND");
    }
    let mut sources = stats.iter().filter_map(|s| match s {
        RtcStats::MediaSource(v)
            if v.source.kind == "audio"
                && v.rtc.id == o.outbound.media_source_id
                && v.source.track_identifier == key.2 =>
        {
            Some(v)
        }
        _ => None,
    });
    let a = sources.next().ok_or("NO_SOURCE")?;
    if sources.next().is_some() {
        return Err("NO_SOURCE");
    }
    Ok((
        Point {
            epoch: key.0,
            ids: [key.1, key.2, o.rtc.id.clone(), a.rtc.id.clone()],
            stamps: [o.rtc.timestamp, a.rtc.timestamp],
            energy: a.audio.total_audio_energy,
            seconds: a.audio.total_samples_duration,
            packets: o.sent.packets_sent,
            bytes: o.sent.bytes_sent,
        },
        start.elapsed().as_millis() as u64,
    ))
}
enum Edge {
    Seen,
    Missed,
    Stop,
}
async fn wait(w: &StateRef, c: &Path, uid: u32, n: u32, first: bool) -> Edge {
    let start = c.join(format!("rtc-{n}-core-start"));
    let stop = c.join(format!("rtc-{n}-core-stop"));
    let end = c.join(format!("rtc-{n}-end"));
    let done = c.join("finish-stream");
    let flag = c.join("enable-private-decoder-overlap");
    loop {
        let live = w
            .upgrade()
            .is_some_and(|s| s.lock().is_ok_and(|v| !v.signals.revoked()));
        if !live || done.exists() {
            return Edge::Stop;
        }
        if owned(c, uid, true) && marker(&flag, uid) {
            if marker(&stop, uid) {
                return if first { Edge::Missed } else { Edge::Seen };
            }
            if marker(&end, uid) {
                return Edge::Missed;
            }
            if first && marker(&start, uid) {
                return Edge::Seen;
            }
        }
        tokio::time::sleep(Duration::from_millis(10)).await;
    }
}
pub(super) fn spawn(w: StateRef) {
    let Some((dir, c, uid)) = private() else {
        return;
    };
    tokio::spawn(async move {
        let _ = tokio::time::timeout(Duration::from_secs(475), async {
            for n in 1..=64 {
                let value = match wait(&w, &c, uid, n, true).await {
                    Edge::Stop => break,
                    Edge::Missed => Err("TIMING"),
                    Edge::Seen => {
                        let edge = Instant::now();
                        let a = sample(&w).await;
                        match wait(&w, &c, uid, n, false).await {
                            Edge::Stop => break,
                            Edge::Missed => Err("TIMING"),
                            Edge::Seen => {
                                let span = edge.elapsed().as_millis() as u64;
                                match (a, sample(&w).await) {
                                    (Ok((start, ac)), Ok((end, bc))) => {
                                        interval(&start, &end, span, ac.max(bc))
                                    }
                                    (Err(e), _) | (_, Err(e)) => Err(e),
                                }
                            }
                        }
                    }
                };
                if !owned(&dir, uid, true)
                    || !marker(&dir.join("enable-private-publisher-witness"), uid)
                {
                    break;
                }
                let msg = match value {
                    Ok(row) => row.iter().map(u64::to_string).collect::<Vec<_>>().join(" "),
                    Err(e) => e.to_string(),
                };
                let tmp = dir.join(format!("publisher-{n}-pending"));
                let dest = dir.join(format!("publisher-{n}-result"));
                if dest.exists() {
                    break;
                }
                let Ok(mut f) = fs::OpenOptions::new()
                    .create_new(true)
                    .write(true)
                    .mode(0o600)
                    .open(&tmp)
                else {
                    break;
                };
                if f.write_all(msg.as_bytes()).is_err() {
                    break;
                }
                drop(f);
                if fs::rename(tmp, dest).is_err() {
                    break;
                }
            }
        })
        .await;
    });
}
