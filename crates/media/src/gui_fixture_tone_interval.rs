//! Only a private artificial-tone fixture uses these aggregate-only reducer tests.
/// One rectangular 100-ms quadrature magnitude plus RMS. No PCM buffer:
/// each synthetic sample is incorporated and forgotten immediately.
pub(crate) struct ReducedTone {
    step_s: f64,
    step_c: f64,
    sine: f64,
    cosine: f64,
    a: f64,
    b: f64,
    energy: f64,
    n: u32,
}
impl ReducedTone {
    pub(crate) fn new(hz: u16) -> Option<Self> {
        if !matches!(hz, 400 | 700) {
            return None;
        }
        let (step_s, step_c) = (std::f64::consts::TAU * f64::from(hz) / 48000.).sin_cos();
        Some(Self {
            step_s,
            step_c,
            sine: 0.,
            cosine: 1.,
            a: 0.,
            b: 0.,
            energy: 0.,
            n: 0,
        })
    }
    pub(crate) fn push(&mut self, sample: i16) -> Option<[u32; 2]> {
        let x = f64::from(sample);
        self.a += x * self.cosine;
        self.b += x * self.sine;
        self.energy += x * x;
        (self.sine, self.cosine) = (
            self.sine * self.step_c + self.cosine * self.step_s,
            self.cosine * self.step_c - self.sine * self.step_s,
        );
        self.n += 1;
        if self.n != 4800 {
            return None;
        }
        let result = [
            (self.energy / 4800.).sqrt().round() as u32,
            (2. * self.a.hypot(self.b) / 4800.).round() as u32,
        ];
        self.n = 0;
        self.a = 0.;
        self.b = 0.;
        self.energy = 0.;
        self.sine = 0.;
        self.cosine = 1.;
        Some(result)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::f64::consts::TAU;

    #[test]
    fn exact_tenth_requires_all_samples_and_separates_the_two_synthetic_tracks() {
        let mut a = 1000.;
        let mut values = Vec::new();
        for frequency in [400, 700] {
            let mut probe = ReducedTone::new(700).unwrap();
            for n in 0..4799 {
                let v = (a * (TAU * frequency as f64 * n as f64 / 48000.).sin()) as i16;
                assert_eq!(probe.push(v), None);
            }
            values.push(
                probe
                    .push((a * (TAU * frequency as f64 * 4799. / 48000.).sin()) as i16)
                    .unwrap(),
            );
            a = 1200.;
        }
        assert!((700..=710).contains(&values[0][0]) && values[0][1] <= 1);
        assert!((845..=850).contains(&values[1][0]) && (1197..=1201).contains(&values[1][1]));
        assert!(ReducedTone::new(1300).is_none());
    }
}
