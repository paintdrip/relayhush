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
