//! Known private synthetic inputs only; reduce a bounded transient buffer to numbers, never export samples.
const N: usize = 4096;
const RATE: f64 = 48000.;
const TARGETS: [f64; 4] = [400., 700., 900., 1300.];

// Ten 100-ms frames, each using its central 4096 samples. Hann windowed,
// one-sided FFT; energy outside all four original fixture bands is kept.
pub(super) fn reduce(samples: &[i16]) -> Option<[i64; 7]> {
    if samples.len() != 48000 {
        return None;
    }
    let mut frames = Vec::with_capacity(10);
    for chunk in samples.as_chunks::<4800>().0 {
        let start = (4800 - N) / 2;
        let mut re = Vec::with_capacity(N);
        let mut norm = 0.;
        let mut im = vec![0.; N];
        for (i, &sample) in chunk[start..start + N].iter().enumerate() {
            let w = 0.5 - 0.5 * (std::f64::consts::TAU * i as f64 / N as f64).cos();
            re.push(f64::from(sample) * w);
            norm += w * w;
        }
        let mut j = 0;
        for i in 1..N {
            let mut bit = N / 2;
            while j & bit != 0 {
                j ^= bit;
                bit >>= 1;
            }
            j ^= bit;
            if i < j {
                re.swap(i, j);
                im.swap(i, j);
            }
        }
        let mut size = 2;
        while size <= N {
            let ang = -std::f64::consts::TAU / size as f64;
            let (si, co) = ang.sin_cos();
            for offset in (0..N).step_by(size) {
                let (mut wr, mut wi) = (1., 0.);
                for i in offset..offset + size / 2 {
                    let k = i + size / 2;
                    let (tr, ti) = (re[k] * wr - im[k] * wi, re[k] * wi + im[k] * wr);
                    re[k] = re[i] - tr;
                    im[k] = im[i] - ti;
                    re[i] += tr;
                    im[i] += ti;
                    (wr, wi) = (wr * co - wi * si, wr * si + wi * co);
                }
            }
            size *= 2;
        }
        let mut powers = [0.; 6];
        let mut strongest = (0., 0.);
        for k in 0..=N / 2 {
            let hz = k as f64 * RATE / N as f64;
            let factor = if k == 0 || k == N / 2 { 1. } else { 2. };
            let power = factor * (re[k] * re[k] + im[k] * im[k]) / (N as f64 * norm);
            powers[0] += power;
            if let Some(ix) = TARGETS.iter().position(|target| (hz - target).abs() <= 45.) {
                powers[ix + 1] += power;
            } else {
                powers[5] += power;
                if (80. ..=6000.).contains(&hz) && power > strongest.0 {
                    strongest = (power, hz);
                }
            }
        }
        let mut row = [0i64; 7];
        for (out, power) in row.iter_mut().zip(powers) {
            *out = power.sqrt().round() as i64;
        }
        // No "pitch" for silence or for a spectrum without a dominant extra bin.
        if strongest.0 >= 64. && strongest.0 >= powers[5] * 0.15 {
            row[6] = strongest.1.round() as i64;
        }
        frames.push(row);
    }
    let mut out = [0; 7];
    for (i, v) in out.iter_mut().enumerate() {
        let mut levels = frames.iter().map(|r| r[i]).collect::<Vec<_>>();
        levels.sort_unstable();
        *v = if i == 6 {
            levels[5]
        } else {
            (levels[4] + levels[5]) / 2
        };
    }
    Some(out)
}
#[cfg(test)]
mod tests {
    #[test]
    fn distinguishes_expected_mic_from_unexpected_noncarrier_energy() {
        let signal = (0..48000)
            .map(|i| {
                let t = f64::from(i) * std::f64::consts::TAU / 48000.;
                (2500. * (400. * t).sin() + 6000. * (1750. * t).sin()) as i16
            })
            .collect::<Vec<_>>();
        let row = super::reduce(&signal).unwrap();
        assert!(
            (row[1] - 1768).abs() < 45 && row[2] < 12 && row[3] < 12 && row[4] < 12,
            "{row:?}"
        );
        assert!(
            (row[5] - 4243).abs() < 50 && (row[6] - 1750).abs() < 15,
            "{row:?}"
        );
        assert!(super::reduce(&signal[..47000]).is_none());
    }
    #[test]
    fn genuine_silence_is_zero_and_never_a_known_pitched_source() {
        assert_eq!(super::reduce(&vec![0; 48000]), Some([0; 7]));
    }
}
