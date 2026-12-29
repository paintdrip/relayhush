//! Numeric W3C audio-source reduction for this disposable fixture. No raw samples.
#[derive(Clone, Default)]
pub(crate) struct Point {
    pub epoch: u64,
    pub ids: [String; 4],
    pub stamps: [i64; 2],
    pub energy: f64,
    pub seconds: f64,
    pub packets: u64,
    pub bytes: u64,
}

pub(crate) fn interval(
    a: &Point,
    b: &Point,
    span: u64,
    callback: u64,
) -> Result<[u64; 6], &'static str> {
    if a.epoch != b.epoch
        || a.ids != b.ids
        || a.ids.iter().any(|id| id.is_empty() || id.len() > 512)
        || a.stamps
            .iter()
            .zip(b.stamps)
            .any(|(&before, after)| before <= 0 || after <= before)
    {
        return Err("SCOPE");
    }
    if !(600..=1600).contains(&span) || callback > 220 {
        return Err("TIMING");
    }
    if [a.energy, b.energy, a.seconds, b.seconds]
        .into_iter()
        .any(|v| !v.is_finite() || v < 0.)
    {
        return Err("COUNTERS");
    }
    let seconds = b.seconds - a.seconds;
    let energy = b.energy - a.energy;
    if !(0.35..=1.85).contains(&seconds)
        || energy < 0.
        || energy > seconds
        || (seconds * 1000. - span as f64).abs() > 280.
    {
        return Err("COUNTERS");
    }
    let pk = b.packets.checked_sub(a.packets).ok_or("COUNTERS")?;
    let bytes = b.bytes.checked_sub(a.bytes).ok_or("COUNTERS")?;
    if pk > 500 || bytes > 500000 || (pk == 0) != (bytes == 0) {
        return Err("COUNTERS");
    }
    Ok([
        span,
        (seconds * 1000.).round() as u64,
        ((energy / seconds).sqrt() * 1_000_000.).round() as u64,
        pk,
        bytes,
        callback,
    ])
}

#[cfg(test)]
mod tests {
    use super::*;
    fn pair() -> (Point, Point) {
        let a = Point {
            epoch: 3,
            ids: ["publication", "track", "outgoing", "source"].map(str::to_owned),
            stamps: [381, 515],
            energy: 0.11,
            seconds: 10.,
            packets: 40,
            bytes: 1020,
        };
        let b = Point {
            stamps: [562, 632],
            energy: 0.15,
            seconds: 11.,
            packets: 90,
            bytes: 13520,
            ..a.clone()
        };
        (a, b)
    }
    #[test]
    fn exact_interval_reports_rms_not_energy_or_an_instantaneous_level() {
        let (a, b) = pair();
        assert_eq!(
            interval(&a, &b, 1000, 90),
            Ok([1000, 1000, 200000, 50, 12500, 90])
        );
    }
    #[test]
    fn source_scope_reset_unknown_duration_and_unmatched_clock_never_equal_silence() {
        let (a, b) = pair();
        for bad in [
            Point {
                epoch: 5,
                ..b.clone()
            },
            Point {
                ids: ["publication", "other", "outgoing", "source"].map(str::to_owned),
                ..b.clone()
            },
            Point {
                stamps: [500, 500],
                ..b.clone()
            },
            Point {
                seconds: 10.,
                ..b.clone()
            },
            Point {
                energy: f64::NAN,
                ..b.clone()
            },
            Point {
                energy: 2.,
                ..b.clone()
            },
            Point {
                packets: 1,
                ..b.clone()
            },
            Point {
                seconds: 10.1,
                ..b.clone()
            },
        ] {
            assert!(interval(&a, &bad, 1000, 0).is_err());
        }
        assert!(interval(&a, &b, 1400, 0).is_err());
        assert!(interval(&a, &b, 1000, 221).is_err());
        assert_eq!(
            interval(
                &a,
                &Point {
                    energy: a.energy,
                    ..b
                },
                1000,
                0
            )
            .unwrap()[2],
            0
        );
    }
}
