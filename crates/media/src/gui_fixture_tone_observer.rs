//! Optional, PRIVATE synthetic rerun only. No raw samples retained or exported.
//! This is a contemporaneous delivery window, not a shared sender sample clock.
use super::super::{Room, Signals, eligible_microphone};
use futures_util::StreamExt;
use livekit::webrtc::audio_stream::native::NativeAudioStream;
use std::{
    path::Path,
    sync::{Arc, atomic::Ordering},
    time::Duration,
};

#[path = "gui_fixture_tone_interval.rs"]
mod interval;

async fn window(
    room: &Room,
    guard: &Signals,
    who: &str,
    hz: u16,
    base: &Path,
    finish: &Path,
) -> Option<Vec<[u32; 2]>> {
    let stamp = guard.output.0.load(Ordering::SeqCst);
    let valid = || {
        stamp & 1 == 0
            && !guard.revoked()
            && guard.output.0.load(Ordering::SeqCst) == stamp
            && !finish.is_file()
    };
    if !valid() {
        return None;
    }
    let start = base.with_file_name(format!("{}-core-start", base.file_name()?.to_str()?));
    let end = base.with_file_name(format!("{}-core-stop", base.file_name()?.to_str()?));
    if start.exists() || end.exists() {
        return None;
    }
    let (sid, track) = eligible_microphone(room, who)?;
    // No access to a mic device, subscription/gain mutation or playback API. Only a
    // decoded output of C's already open, explicitly granted synthetic microphone.
    let mut sink = NativeAudioStream::new(track.rtc_track(), 48000, 1);
    let mut tone = interval::ReducedTone::new(hz)?;
    let mut started = false;
    let mut bins = Vec::with_capacity(12);
    while valid() && eligible_microphone(room, who)?.0 == sid {
        if end.is_file() {
            return (started && (5..=16).contains(&bins.len())).then_some(bins);
        }
        let frame = tokio::time::timeout(Duration::from_millis(300), sink.next())
            .await
            .ok()??;
        if !valid()
            || !track.is_enabled()
            || frame.sample_rate != 48000
            || frame.num_channels != 1
            || frame.data.is_empty()
            || frame.data.len() > 4800
            || frame.samples_per_channel as usize != frame.data.len()
        {
            return None;
        }
        // Drop the boundary-straddling frames. A missing marker or long gap is not silence.
        if end.is_file() {
            continue;
        }
        if !started {
            started = start.is_file();
            continue;
        }
        for &sample in frame.data.as_ref() {
            if let Some(bin) = tone.push(sample) {
                if bins.len() == 16 {
                    return None;
                }
                bins.push(bin)
            }
        }
    }
    None
}

pub(super) fn launch(
    room: Arc<Room>,
    guard: Arc<Signals>,
    dir: &Path,
    seq: u32,
    a: String,
    b: String,
) {
    if !matches!(
        std::fs::read(dir.join("enable-private-decoder-overlap")).as_deref(),
        Ok(b"1")
    ) {
        return;
    }
    let base = dir.join(format!("rtc-{seq}"));
    let output = dir.join(format!("rtc-{seq}-decoded-tenths"));
    let pending = dir.join(format!("rtc-{seq}-decoded-pending"));
    let finish = dir.join("finish-stream");
    let stamp = guard.output.0.load(Ordering::SeqCst);
    tokio::spawn(async move {
        let measured = tokio::time::timeout(Duration::from_secs(5), async {
            tokio::join!(
                window(&room, &guard, &a, 400, &base, &finish),
                window(&room, &guard, &b, 700, &base, &finish)
            )
        })
        .await;
        if stamp & 1 != 0
            || guard.revoked()
            || guard.output.0.load(Ordering::SeqCst) != stamp
            || finish.is_file()
        {
            return;
        }
        let Ok((a, b)) = measured else { return };
        if std::fs::write(&pending, serde_json::json!({"a":a,"b":b}).to_string()).is_ok() {
            let _ = std::fs::rename(pending, output);
        }
    });
}
