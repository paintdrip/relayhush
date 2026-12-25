use relayhush_core::*;

#[test]
fn route_requires_consent() {
    assert_eq!(
        CallPolicy::for_members(2, false, false).unwrap().route(),
        Route::Relay
    );
    assert_eq!(
        CallPolicy::for_members(2, true, false).unwrap().route(),
        Route::Relay
    );
    assert_eq!(
        CallPolicy::for_members(2, true, true).unwrap().route(),
        Route::Direct
    );
    assert_eq!(
        CallPolicy::for_members(3, true, true).unwrap().route(),
        Route::Sfu
    );
    assert!(CallPolicy::for_members(0, true, true).is_none());
}
#[test]
fn group_does_not_downgrade_to_direct() {
    let mut policy = CallPolicy::for_members(3, true, true).unwrap();
    policy.update_members(2, true, true);
    assert_eq!(policy.route(), Route::Sfu);
}
#[test]
fn capture_does_not_widen() {
    let mut session = CaptureSession::default();
    assert!(session.start(CaptureTarget::Window(7), true));
    let first = session.generation();
    assert!(session.accepts_frame(first));
    session.ended_by_os();
    assert!(!session.accepts_frame(first));
    assert!(!session.start(CaptureTarget::Monitor(1), false));
    assert_eq!(session.target(), None);
    assert!(session.start(CaptureTarget::Window(7), true));
    assert!(!session.accepts_frame(first));
}
#[test]
fn ptt_fails_closed() {
    let mut gate = VoiceGate::default();
    gate.set_connected(true);
    gate.set_muted(false);
    assert!(!gate.can_send());
    gate.set_pressed(true);
    assert!(gate.can_send());
    gate.set_connected(false);
    gate.set_connected(true);
    assert!(!gate.can_send());
    gate.set_pressed(true);
    gate.set_deafened(true);
    gate.set_deafened(false);
    assert!(!gate.can_send());
}
#[test]
fn quality_preserves_audio() {
    let q = QualityProfile::P1080_60;
    assert_eq!(q.adapt(150, false, true), None);
    assert_eq!(q.adapt(3000, true, false), Some(QualityProfile::P720_30));
    assert_eq!(q.adapt(10000, true, true), Some(q));
}
