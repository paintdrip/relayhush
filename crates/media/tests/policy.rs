use relayhush_media::{VoiceGate, validate_credentials};

#[test]
fn rejects_cleartext_remote_endpoints_and_url_credentials() {
    assert!(validate_credentials("ws://example.org", "token").is_err());
    assert!(validate_credentials("ws://localhost.evil.org", "token").is_err());
    assert!(validate_credentials("wss://user:pass@example.org", "token").is_err());
    assert!(validate_credentials("wss://example.org", "").is_err());
    assert!(validate_credentials("wss://example.org/#secret", "token").is_err());
    assert!(validate_credentials("wss://example.org", "token").is_ok());
    assert!(validate_credentials("ws://127.0.0.1:7880", "token").is_ok());
    assert!(validate_credentials("ws://[::1]:7880", "token").is_ok());
}

#[test]
fn deafen_and_disconnect_never_automatically_reopen_mic() {
    let mut gate = VoiceGate::default();
    assert!(!gate.can_transmit());
    assert!(!gate.request_unmute());
    gate.connected();
    assert!(!gate.can_transmit());
    assert!(gate.request_unmute());
    assert!(gate.can_transmit());
    gate.set_deafened(true);
    assert!(!gate.can_transmit());
    assert!(!gate.request_unmute());
    gate.set_deafened(false);
    assert!(!gate.can_transmit());
    assert!(gate.request_unmute());
    gate.disconnected();
    assert!(!gate.can_transmit());
    gate.connected();
    assert!(!gate.can_transmit());
}

#[test]
fn a_queued_unmute_permit_is_revoked_by_mute_and_reconnect() {
    let mut gate = VoiceGate::default();
    gate.connected();
    let stale = gate.issue_unmute_permit();
    gate.mute();
    assert!(!gate.activate_permit(stale));
    let stale = gate.issue_unmute_permit();
    gate.disconnected();
    gate.connected();
    assert!(!gate.activate_permit(stale));
    let valid = gate.issue_unmute_permit();
    assert!(gate.activate_permit(valid));
    assert!(gate.can_transmit());
}

#[test]
fn raw_screen_frames_are_bounded_and_match_the_selected_geometry() {
    use relayhush_media::ScreenGeometry;
    assert!(ScreenGeometry::new(0, 720, 30).is_err());
    assert!(ScreenGeometry::new(3840, 2160, 30).is_err());
    assert!(ScreenGeometry::new(1281, 720, 30).is_err());
    assert!(ScreenGeometry::new(1280, 720, 120).is_err());
    let screen = ScreenGeometry::new(1280, 720, 30).unwrap();
    assert!(screen.validate_bgra(5120, 5120 * 720).is_ok());
    assert!(screen.validate_bgra(5124, 5124 * 720).is_ok());
    assert!(screen.validate_bgra(5119, 5120 * 720).is_err());
    assert!(screen.validate_bgra(5120, 5120 * 720 - 1).is_err());
    assert!(screen.validate_bgra(u32::MAX, usize::MAX).is_err());
}

#[test]
fn a_stopped_screen_share_rejects_queued_and_previous_source_frames() {
    use relayhush_media::ScreenIntent;
    let mut intent = ScreenIntent::default();
    let previous = intent.request();
    assert!(intent.accepts(previous));
    intent.stop();
    assert!(!intent.accepts(previous));
    let current = intent.request();
    assert!(!intent.accepts(previous));
    assert!(intent.accepts(current));
}

#[test]
fn app_audio_intent_is_independent_and_stale_pcm_frames_are_rejected() {
    use relayhush_media::{AppAudioIntent, validate_app_audio_pcm};
    let mut audio = AppAudioIntent::default();
    let old = audio.request();
    assert!(audio.accepts(old));
    assert!(validate_app_audio_pcm(&[0; 960]).is_ok());
    assert!(validate_app_audio_pcm(&[0; 480]).is_err());
    assert!(validate_app_audio_pcm(&[0; 1920]).is_err());
    audio.stop();
    assert!(!audio.accepts(old));
    let new = audio.request();
    assert!(!audio.accepts(old));
    assert!(audio.accepts(new));
}

#[test]
fn finishing_an_old_process_never_retires_a_new_audio_choice() {
    let mut intent = relayhush_media::AppAudioIntent::default();
    let former = intent.request();
    let current = intent.request();
    assert!(!intent.stop_if_current(former));
    assert!(intent.accepts(current));
    assert!(intent.stop_if_current(current));
    assert!(!intent.accepts(current));
    assert!(!intent.stop_if_current(current));
}
