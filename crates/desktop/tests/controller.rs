use relayhush_desktop::{Controller, Endpoint, Request};
#[test]
fn endpoint_allows_only_loopback_http_or_https() {
    assert!(Endpoint::parse("http://127.0.0.1:8787").is_ok());
    assert!(Endpoint::parse("http://localhost:8787").is_ok());
    assert!(Endpoint::parse("http://[::1]:8787").is_ok());
    assert!(Endpoint::parse("https://voice.example.org").is_ok());
    assert!(Endpoint::parse("http://voice.example.org").is_err());
    assert!(Endpoint::parse("https://user:pass@voice.example.org").is_err());
    assert!(Endpoint::parse("https://voice.example.org/path?secret=1").is_err());
}
#[test]
fn stale_response_does_not_replace_current_space() {
    let mut controller = Controller::default();
    let first = controller.begin(Request::Messages(1)).unwrap();
    controller.select_space(2);
    assert!(!controller.accept(first));
    let second = controller.begin(Request::Messages(2)).unwrap();
    assert!(controller.accept(second));
    assert!(!controller.accept(second));
}
#[test]
fn request_rate_is_bounded() {
    let mut controller = Controller::default();
    assert!(controller.begin(Request::Me).is_some());
    assert!(controller.begin(Request::Me).is_none());
}
#[test]
fn capture_epoch_invalidates_queued_start_and_old_frames() {
    let epoch = relayhush_desktop::CaptureEpoch::default();
    let first = epoch.next();
    assert!(epoch.current(first));
    epoch.cancel();
    assert!(!epoch.current(first));
    let second = epoch.next();
    assert!(epoch.current(second));
    assert!(!epoch.current(first));
}
#[test]
fn hotkey_bindings_reject_duplicates_and_unapproved_keys() {
    use relayhush_desktop::{HotkeyAction, HotkeyBindings};
    let mut keys = HotkeyBindings::default();
    assert_eq!(keys.key(HotkeyAction::Talk), 0x77);
    assert!(!keys.set(HotkeyAction::Mute, 0x77));
    assert!(!keys.set(HotkeyAction::Talk, 0x41));
    assert!(keys.set(HotkeyAction::Talk, 0x76));
    assert_eq!(keys.key(HotkeyAction::Talk), 0x76);
    assert!(keys.valid());
}
#[test]
fn hotkey_edge_requires_release_after_binding_change_or_unavailability() {
    use relayhush_desktop::KeyEdge;
    let mut edge = KeyEdge::default();
    assert!(!edge.update(true, true).pressed);
    assert!(!edge.update(false, true).held);
    assert!(edge.update(true, true).pressed);
    assert!(edge.update(true, true).held);
    let lost = edge.update(true, false);
    assert!(lost.released && !lost.held);
    assert!(!edge.update(true, true).pressed);
    edge.update(false, true);
    assert!(edge.update(true, true).pressed);
}
#[test]
fn rebinding_active_ptt_disarms_old_hold_and_requires_new_release() {
    use relayhush_desktop::{HotkeyAction, HotkeyBindings, HotkeyPoller};
    let mut keys = HotkeyBindings::default();
    let mut poll = HotkeyPoller::default();
    poll.sample(keys, true, |_| Some(false));
    let events = poll.sample(keys, true, |key| Some(key == 0x77));
    assert!(events[0].pressed && events[0].held);
    assert!(keys.set(HotkeyAction::Talk, 0x76));
    let changed = poll.sample(keys, true, |_| Some(true));
    assert!(changed[0].released && !changed[0].held);
    assert!(!poll.sample(keys, true, |_| Some(true))[0].pressed);
    poll.sample(keys, true, |_| Some(false));
    assert!(poll.sample(keys, true, |key| Some(key == 0x76))[0].pressed);
}
#[test]
fn video_fit_preserves_source_aspect_without_upscaling_or_extra_pixels() {
    let input = relayhush_platform::Frame::new(
        2,
        2,
        vec![
            10, 20, 30, 255, 40, 50, 60, 255, 70, 80, 90, 255, 100, 110, 120, 255,
        ],
    )
    .unwrap();
    let output = relayhush_desktop::letterbox_bgra(&input, 4, 2).unwrap();
    assert_eq!(output.bgra.len(), 32);
    assert_eq!(&output.bgra[0..4], &[0, 0, 0, 255]);
    assert_eq!(&output.bgra[4..12], &input.bgra[0..8]);
    assert_eq!(&output.bgra[12..16], &[0, 0, 0, 255]);
    assert!(relayhush_desktop::letterbox_bgra(&input, 0, 720).is_err());
}
#[test]
fn either_ptt_mode_transition_requires_microphone_revocation() {
    assert!(relayhush_desktop::ptt_transition_requires_mute(false, true));
    assert!(relayhush_desktop::ptt_transition_requires_mute(true, false));
    assert!(!relayhush_desktop::ptt_transition_requires_mute(
        false, false
    ));
    assert!(!relayhush_desktop::ptt_transition_requires_mute(true, true));
}

#[test]
fn ultrawide_source_fits_the_720p_call_without_cropping_or_stretching() {
    use relayhush_platform::{CaptureQuality, scale_bgra};
    let (width, height) = (3440u32, 1440u32);
    let pitch = width as usize * 4 + 32;
    let mut raw = vec![0u8; pitch * height as usize];
    for row in raw.chunks_exact_mut(pitch) {
        row[..width as usize * 4].fill(77);
        row[width as usize * 4..].fill(201);
    }
    let source = scale_bgra(&raw, width, height, pitch, CaptureQuality::P720_30).unwrap();
    assert_eq!((source.width, source.height), (1280, 535));
    let frame = relayhush_desktop::letterbox_bgra(&source, 1280, 720).unwrap();
    let pixel = |x: usize, y: usize| &frame.bgra[(y * 1280 + x) * 4..][..3];
    assert_eq!(pixel(640, 0), [0, 0, 0]);
    assert_eq!(pixel(0, 92), [77, 77, 77]);
    assert_eq!(pixel(1279, 626), [77, 77, 77]);
    assert_eq!(pixel(640, 719), [0, 0, 0]);
}
