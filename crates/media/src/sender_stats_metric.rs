//! Test-only sender statistic math. Identity strings remain in memory; no
//! printable identifier, audio/frame data or arbitrary SDK payload is emitted.

pub(super) struct Reading {
    pub(super) participant: String,
    pub(super) sid: String,
    pub(super) rtc_track: String,
    pub(super) outbound: String,
    pub(super) source: String,
    pub(super) microphone_epoch: u64,
    pub(super) outbound_stamp: i64,
    pub(super) source_stamp: i64,
    pub(super) packets: u64,
    pub(super) bytes: u64,
    pub(super) seconds: f64,
    pub(super) energy: f64,
}

pub(super) struct Summary {
    pub(super) rms_ppm: u32,
    pub(super) duration_ms: u32,
    pub(super) packets: u32,
    pub(super) bytes: u32,
    pub(super) elapsed_ms: u32,
}

pub(super) fn reduce(a: &Reading, b: &Reading, elapsed_ms: u32) -> Option<Summary> {
    if ![&a.participant, &a.sid, &a.rtc_track, &a.outbound, &a.source]
        .into_iter()
        .zip([&b.participant, &b.sid, &b.rtc_track, &b.outbound, &b.source])
        .all(|(first, last)| !first.is_empty() && first == last)
        || a.microphone_epoch == 0
        || a.microphone_epoch != b.microphone_epoch
        || a.outbound_stamp <= 0
        || a.source_stamp <= 0
        || b.outbound_stamp <= a.outbound_stamp
        || b.source_stamp <= a.source_stamp
        || !(1000..=4000).contains(&elapsed_ms)
        // The SDK's serde-defaulted absent counters can appear as zero.
        // Our active invented source must have positive prior cumulative evidence.
        || a.seconds <= 0. || a.energy <= 0. || a.packets == 0 || a.bytes == 0
        || ![a.seconds, b.seconds, a.energy, b.energy]
            .into_iter()
            .all(|v| v.is_finite() && v >= 0.)
    {
        return None;
    }
    let duration = b.seconds - a.seconds;
    let energy = b.energy - a.energy;
    if !(0.5..=4.0).contains(&duration)
        || energy < 0.
        || energy > duration
        || (duration * 1000. - f64::from(elapsed_ms)).abs() > 500.
    {
        return None;
    }
    let packets = b
        .packets
        .checked_sub(a.packets)
        .filter(|v| (1..=1000).contains(v))?;
    let bytes = b
        .bytes
        .checked_sub(a.bytes)
        .filter(|v| (1..=10_000_000).contains(v))?;
    Some(Summary {
        rms_ppm: ((energy / duration).sqrt() * 1_000_000.).round() as u32,
        duration_ms: (duration * 1000.).round() as u32,
        packets: packets as u32,
        bytes: bytes as u32,
        elapsed_ms,
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    fn sample() -> Reading {
        Reading {
            participant: "fixture-lease".into(),
            sid: "fixture-publication".into(),
            rtc_track: "fixture-track".into(),
            outbound: "fixture-outbound".into(),
            source: "fixture-source".into(),
            microphone_epoch: 7,
            outbound_stamp: 100,
            source_stamp: 100,
            packets: 300,
            bytes: 90000,
            seconds: 12.0,
            energy: 0.5,
        }
    }
    fn later() -> Reading {
        Reading {
            outbound_stamp: 200,
            source_stamp: 200,
            packets: 400,
            bytes: 115000,
            seconds: 14.0,
            energy: 0.625,
            ..sample()
        }
    }
    #[test]
    fn exact_linked_source_energy_is_reduced_to_bounded_typed_metrics() {
        let v = reduce(&sample(), &later(), 2010).unwrap();
        assert_eq!(v.rms_ppm, 250000);
        assert_eq!(v.duration_ms, 2000);
        assert_eq!(v.packets, 100);
        assert_eq!(v.bytes, 25000);
        assert_eq!(v.elapsed_ms, 2010);
        let mut quiet = later();
        quiet.energy = sample().energy;
        assert_eq!(reduce(&sample(), &quiet, 2010).unwrap().rms_ppm, 0);
    }
    #[test]
    fn missing_link_changed_track_or_epoch_and_reused_timestamps_are_unknown() {
        let a = sample();
        for bad in [
            Reading {
                source: String::new(),
                ..later()
            },
            Reading {
                participant: "new-lease".into(),
                ..later()
            },
            Reading {
                sid: "other-pub".into(),
                ..later()
            },
            Reading {
                rtc_track: "other-track".into(),
                ..later()
            },
            Reading {
                outbound: "other-ssrc".into(),
                ..later()
            },
            Reading {
                source: "other-source".into(),
                ..later()
            },
            Reading {
                microphone_epoch: 8,
                ..later()
            },
            Reading {
                source_stamp: 100,
                ..later()
            },
            Reading {
                outbound_stamp: 99,
                ..later()
            },
        ] {
            assert!(reduce(&a, &bad, 2010).is_none());
        }
    }
    #[test]
    fn resets_missing_duration_and_nonfinite_or_nonoverlapping_brackets_are_unknown() {
        let a = sample();
        for bad in [
            Reading {
                seconds: a.seconds,
                ..later()
            },
            Reading {
                seconds: a.seconds - 1.0,
                ..later()
            },
            Reading {
                energy: a.energy - 0.1,
                ..later()
            },
            Reading {
                energy: f64::NAN,
                ..later()
            },
            Reading {
                energy: 20.0,
                ..later()
            },
            Reading {
                seconds: f64::INFINITY,
                ..later()
            },
            Reading {
                packets: 1,
                ..later()
            },
            Reading {
                bytes: 1,
                ..later()
            },
            Reading {
                packets: a.packets,
                ..later()
            },
            Reading {
                seconds: a.seconds + 0.1,
                ..later()
            },
        ] {
            assert!(reduce(&a, &bad, 2010).is_none());
        }
        assert!(reduce(&a, &later(), 50).is_none());
        assert!(reduce(&a, &later(), 5000).is_none());
        let missing_energy = Reading {
            energy: 0.,
            ..sample()
        };
        let missing_later = Reading {
            energy: 0.,
            ..later()
        };
        assert!(reduce(&missing_energy, &missing_later, 2010).is_none());
        let missing_packets = Reading {
            packets: 0,
            ..sample()
        };
        assert!(reduce(&missing_packets, &later(), 2010).is_none());
    }
}
