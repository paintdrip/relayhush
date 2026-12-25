use relayhush_platform::*;
#[test]
fn a_closed_source_discards_pending_frames() {
    let source = FrameSource::new();
    let frame = Frame::new(1, 1, vec![1, 2, 3, 4]).unwrap();
    source.push(frame);
    assert!(source.latest().is_some());
    source.push(Frame::new(1, 1, vec![1, 2, 3, 4]).unwrap());
    source.close(CaptureStatus::Ended);
    assert!(source.latest().is_none());
    assert!(!source.push(Frame::new(1, 1, vec![1, 2, 3, 4]).unwrap()));
}
#[test]
fn newest_frame_replaces_old_without_a_queue() {
    let source = FrameSource::new();
    assert!(source.push(Frame::new(1, 1, vec![1, 2, 3, 4]).unwrap()));
    assert!(source.push(Frame::new(1, 1, vec![5, 6, 7, 8]).unwrap()));
    assert_eq!(source.latest().unwrap().bgra, vec![5, 6, 7, 8]);
    assert!(source.latest().is_none());
}
#[test]
fn invalid_frame_size_rejected() {
    assert!(Frame::new(0, 1, vec![]).is_err());
    assert!(Frame::new(1, 1, vec![1, 2, 3]).is_err());
}
#[test]
fn hotkey_after_focus_loss_requires_new_press() {
    let mut gate = HoldKey::default();
    assert!(!gate.update(true, true)); // a held key at startup is not consent
    assert!(!gate.update(false, true));
    assert!(gate.update(true, true));
    assert!(!gate.update(true, false));
    assert!(!gate.update(true, true));
    assert!(!gate.update(false, true));
    assert!(gate.update(true, true));
    assert!(!gate.update(false, true));
}
#[test]
fn denied_capture_never_touches_backend() {
    assert!(matches!(
        CaptureSession::start(CaptureTarget::Window(1), false, CaptureQuality::P480_15),
        Err(PlatformError::NotApproved)
    ));
}
#[test]
fn scale_honors_pitch_and_aspect_without_upscaling() {
    let raw = [1, 2, 3, 4, 5, 6, 7, 8, 90, 90, 90, 90];
    let frame = scale_bgra(&raw, 2, 1, 12, CaptureQuality::P480_15).unwrap();
    assert_eq!((frame.width, frame.height), (2, 1));
    assert_eq!(frame.bgra, raw[..8]);
    assert!(scale_bgra(&raw, 2, 2, 12, CaptureQuality::P480_15).is_err());
}
#[cfg(not(windows))]
#[test]
fn unsupported_os_never_simulates_native_features() {
    assert!(matches!(list_targets(), Err(PlatformError::Unsupported)));
    assert!(matches!(key_down(0x56), Err(PlatformError::Unsupported)));
    assert!(matches!(
        OverlayWindow::new(0, 0, OverlayStatus::Muted),
        Err(PlatformError::Unsupported)
    ));
}
