use relayhush_platform::call_cues::{CallState, Cue};

fn state(muted: bool, deafened: bool) -> CallState {
    CallState { muted, deafened }
}

#[test]
fn confirmed_delta_distinguishes_all_four_actions_and_prefers_deafen() {
    assert_eq!(
        Cue::between(state(false, false), state(true, false)),
        Some(Cue::Mute)
    );
    assert_eq!(
        Cue::between(state(true, false), state(false, false)),
        Some(Cue::Unmute)
    );
    assert_eq!(
        Cue::between(state(false, false), state(true, true)),
        Some(Cue::Deafen)
    );
    assert_eq!(
        Cue::between(state(true, true), state(true, false)),
        Some(Cue::Undeafen)
    );
    assert_eq!(
        Cue::between(state(true, true), state(false, false)),
        Some(Cue::Undeafen)
    );
    assert_eq!(Cue::between(state(true, false), state(true, false)), None);
    assert_eq!(Cue::between(state(true, true), state(true, true)), None);
}

#[test]
fn all_cues_have_distinct_bounded_non_tonal_waveforms() {
    let cues = [Cue::Mute, Cue::Unmute, Cue::Deafen, Cue::Undeafen];
    let waves = cues.map(Cue::wave);
    for (i, wave) in waves.iter().enumerate() {
        assert_eq!(&wave[..4], b"RIFF");
        assert_eq!(&wave[8..12], b"WAVE");
        assert_eq!(&wave[36..40], b"data");
        let sample_rate = u32::from_le_bytes(wave[24..28].try_into().unwrap());
        assert_eq!(sample_rate, 24_000);
        let sample_count = (wave.len() - 44) / 2;
        assert!((sample_rate as usize / 50..sample_rate as usize / 5).contains(&sample_count));
        let samples: Vec<i16> = wave[44..]
            .as_chunks::<2>()
            .0
            .iter()
            .map(|p| i16::from_le_bytes(*p))
            .collect();
        assert_eq!(samples[0], 0);
        assert_eq!(samples[samples.len() - 1], 0);
        assert!(samples.iter().map(|s| s.unsigned_abs()).max().unwrap() < 12_000);
        assert!(samples.iter().map(|s| s.unsigned_abs()).max().unwrap() > 2_000);
        assert!(
            samples
                .windows(2)
                .filter(|pair| (pair[0] < 0) != (pair[1] < 0))
                .count()
                > 25
        );
        assert_eq!(waves[..i].iter().filter(|w| *w == wave).count(), 0);
    }
}

#[test]
fn feedback_stays_quiet_without_an_abrupt_edge_or_a_harsh_sample_step() {
    for cue in [Cue::Mute, Cue::Unmute, Cue::Deafen, Cue::Undeafen] {
        let wave = cue.wave();
        let (pcm16, leftover) = wave[44..].as_chunks::<2>();
        assert!(leftover.is_empty(), "{cue:?}: incomplete PCM16 sample");
        let samples: Vec<i32> = pcm16
            .iter()
            .map(|&pair| i32::from(i16::from_le_bytes(pair)))
            .collect();
        let peak = samples.iter().map(|n| n.abs()).max().unwrap();
        let step = samples
            .windows(2)
            .map(|p| (p[1] - p[0]).abs())
            .max()
            .unwrap();
        let rms2 = samples.iter().map(|n| i64::from(*n).pow(2)).sum::<i64>() / samples.len() as i64;
        assert!(peak <= 3000, "{cue:?}: peak {peak}"); // below -20.7 dBFS
        assert!(step <= 1300, "{cue:?}: sharp edge {step}");
        assert!(rms2 < 850 * 850, "{cue:?}: sustained energy too large");
        assert!(samples[..48].iter().all(|n| n.abs() < 150)); // soft first 2 ms
        assert_eq!(
            (*samples.first().unwrap(), *samples.last().unwrap()),
            (0, 0)
        );
    }
}

#[test]
fn unsupported_build_never_claims_playback() {
    use relayhush_platform::call_cues::CallCues;
    if !CallCues::supported() {
        let cues = CallCues::new();
        cues.set_enabled(true);
        assert!(!cues.confirmed_change(true, state(false, false), state(true, false)));
    }
}

#[test]
fn confirmation_suppresses_failure_noncurrent_and_duplicate_without_sounding_on_observe() {
    use relayhush_platform::call_cues::Confirmation;
    let mut confirmed = Confirmation::default();
    let on = state(false, false);
    let muted = state(true, false);
    confirmed.observe(1, on);
    assert_eq!(confirmed.complete(1, on, muted, false, true), None);
    assert_eq!(confirmed.complete(1, on, muted, true, false), None);
    assert_eq!(
        confirmed.complete(1, on, muted, true, true),
        Some(Cue::Mute)
    );
    confirmed.observe(1, muted);
    assert_eq!(confirmed.complete(1, on, muted, true, true), None);
    confirmed.observe(1, on);
    assert_eq!(
        confirmed.complete(1, on, muted, true, true),
        Some(Cue::Mute)
    );
    confirmed.observe(2, on);
    assert_eq!(
        confirmed.complete(2, on, muted, true, true),
        Some(Cue::Mute)
    );
}

/// Only the dedicated private-sink harness may request actual audio. Never target a default user output in tests.
#[cfg(all(target_os = "linux", feature = "local-call-cues"))]
#[test]
#[ignore = "explicit isolated one-sink PulseAudio namespace required"]
fn isolated_linux_dispatcher() {
    use relayhush_platform::call_cues::CallCues;
    use std::{path::PathBuf, thread::sleep, time::Duration};
    assert_eq!(
        std::env::var("RELAYHUSH_ISOLATED_CUE_LAB").as_deref(),
        Ok("1")
    );
    let root = PathBuf::from(std::env::var_os("RH_CUE_FIXTURE").expect("private fixture root"));
    assert_eq!(
        std::env::var("PULSE_SERVER").unwrap(),
        format!("unix:{}", root.join("pulse.sock").display())
    );
    assert_eq!(
        std::env::var("PULSE_SINK").as_deref(),
        Ok("relayhush_private_cues")
    );
    assert!(
        CallCues::supported(),
        "native Linux playback backend unavailable"
    );
    let cues = CallCues::new();
    let on = state(false, false);
    let muted = state(true, false);
    let deaf = state(true, true);
    // Write only known reference buffers into this test's private directory, not captured audio.
    for (name, cue) in [
        ("mute", Cue::Mute),
        ("unmute", Cue::Unmute),
        ("deafen", Cue::Deafen),
        ("undeafen", Cue::Undeafen),
    ] {
        std::fs::write(root.join(format!("{name}.pcm")), &cue.wave()[44..]).unwrap();
    }
    cues.set_enabled(false);
    assert!(!cues.confirmed_change(true, on, muted));
    sleep(Duration::from_millis(400));
    cues.set_enabled(true);
    for (from, to) in [(on, muted), (muted, on), (on, deaf), (deaf, muted)] {
        assert!(cues.confirmed_change(true, from, to));
        sleep(Duration::from_millis(650));
    }
    cues.set_enabled(false);
    assert!(!cues.confirmed_change(true, muted, on));
    sleep(Duration::from_millis(200));
}

#[test]
#[cfg(all(target_os = "linux", feature = "local-call-cues"))]
fn linux_native_build_exposes_optional_local_audio_backend() {
    assert!(relayhush_platform::call_cues::CallCues::supported());
}
