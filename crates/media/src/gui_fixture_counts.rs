//! A private test-only reduction; unknown or incomparable RTC counters are never zeros.
#[derive(Default)]
pub(super) struct Reading {
    pub(super) published: i64,
    pub(super) sub: i64,
    pub(super) muted: i64,
    pub(super) enabled: i64,
    pub(super) sid: String,
    pub(super) stream: String,
    pub(super) stamp: i64,
    pub(super) packets: u64,
    pub(super) bytes: u64,
    pub(super) concealed: u64,
    pub(super) inserted: u64,
    pub(super) removed: u64,
    pub(super) emitted: u64,
    pub(super) seconds: f64,
    pub(super) energy: f64,
}

pub(super) fn delta(before: &Reading, after: &Reading) -> serde_json::Value {
    let same = !before.sid.is_empty()
        && before.sid == after.sid
        && !before.stream.is_empty()
        && before.stream == after.stream
        && after.stamp > before.stamp;
    let count = |a: u64, b: u64| {
        if same {
            b.checked_sub(a)
                .and_then(|v| i64::try_from(v).ok())
                .filter(|v| *v <= 100_000_000)
                .unwrap_or(-1)
        } else {
            -1
        }
    };
    let seconds = after.seconds - before.seconds;
    let energy = after.energy - before.energy;
    let time = same && seconds.is_finite() && (0.0..=4.0).contains(&seconds);
    let rms = if time && seconds > 0.0 && energy.is_finite() && energy >= 0.0 {
        let v = (energy / seconds).sqrt() * 1_000_000.0;
        if v.is_finite() && v <= 1_000_000.0 {
            v.round() as i64
        } else {
            -1
        }
    } else {
        -1
    };
    serde_json::json!({"pub":after.published,"sub":after.sub,"muted":after.muted,"enabled":after.enabled,
        "same":i64::from(same),"packets":count(before.packets,after.packets),"bytes":count(before.bytes,after.bytes),
        "inserted":count(before.inserted,after.inserted),"removed":count(before.removed,after.removed),
        "emitted":count(before.emitted,after.emitted),"concealed":count(before.concealed,after.concealed),"duration_ms":if time {(seconds*1000.0).round() as i64} else {-1},"rms_ppm":rms})
}

#[test]
fn receiver_delta_requires_newer_exact_track_and_never_treats_no_duration_as_silence() {
    let reading = |sid: &str, stamp, packets, bytes, seconds, energy| Reading {
        sid: sid.into(),
        stream: "own".into(),
        stamp,
        packets,
        bytes,
        seconds,
        energy,
        ..Default::default()
    };
    let (a, b) = (
        reading("A", 1, 100, 1000, 7., 0.4),
        reading("A", 2, 151, 7200, 8., 0.44),
    );
    let v = delta(&a, &b);
    assert_eq!(v["packets"], 51);
    assert_eq!(v["duration_ms"], 1000);
    assert_eq!(v["rms_ppm"], 200000);
    assert_eq!(
        delta(&a, &reading("B", 2, 151, 7200, 8., 0.44))["packets"],
        -1
    );
    assert_eq!(delta(&a, &reading("A", 1, 151, 7200, 8., 0.44))["same"], 0);
    assert_eq!(
        delta(&a, &reading("A", 2, 151, 7200, 7., 0.4))["rms_ppm"],
        -1
    );
    assert_eq!(
        delta(&a, &reading("A", 2, 151, 7200, 8., 0.4))["rms_ppm"],
        0
    );
}

#[test]
fn same_rtp_stream_timing_counters_reject_reset_or_another_source() {
    fn reading(id: &str, t: i64, n: u64) -> Reading {
        Reading {
            sid: "private".into(),
            stream: id.into(),
            stamp: t,
            inserted: n,
            removed: n + 1,
            emitted: n * 100,
            ..Default::default()
        }
    }
    let base = reading("x", 2, 4);
    let ok = delta(&base, &reading("x", 3, 11));
    assert_eq!(ok["inserted"], 7);
    assert_eq!(ok["removed"], 7);
    assert_eq!(ok["emitted"], 700);
    assert_eq!(delta(&base, &reading("y", 3, 11))["inserted"], -1);
    assert_eq!(delta(&base, &reading("x", 3, 1))["removed"], -1);
}
