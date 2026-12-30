use relayhush_media::direct_policy::*;
#[test]
fn policy_requires_mutual_consent_and_two_members() {
    let members = [
        Member {
            id: 1,
            direct: true,
        },
        Member {
            id: 2,
            direct: true,
        },
    ];
    assert_eq!(
        Snapshot::new(1, "direct", "lease", "epoch", &members, true)
            .unwrap()
            .route(),
        Route::Direct
    );
    assert!(Snapshot::new(1, "direct", "lease", "epoch", &members, false).is_err());
    assert!(
        Snapshot::new(
            1,
            "direct",
            "lease",
            "epoch",
            &[
                members[0],
                Member {
                    id: 2,
                    direct: false
                }
            ],
            true
        )
        .is_err()
    );
    assert!(Snapshot::new(1, "sfu", "lease", "epoch", &members, true).is_err());
    assert_eq!(
        Snapshot::new(1, "relay", "lease", "epoch", &members, false)
            .unwrap()
            .route(),
        Route::Relay
    );
}
#[test]
fn offer_has_one_initiator_and_revocation_invalidates() {
    let m = [
        Member {
            id: 11,
            direct: true,
        },
        Member {
            id: 12,
            direct: true,
        },
    ];
    let a = Snapshot::new(11, "direct", "lease", "epoch", &m, true).unwrap();
    let b = Snapshot::new(12, "direct", "other", "epoch", &m, true).unwrap();
    assert!(a.initiator());
    assert!(!b.initiator());
    assert!(!a.still_authorized(&Snapshot::new(11, "relay", "lease", "epoch", &m, false).unwrap()));
    assert!(
        !a.still_authorized(&Snapshot::new(11, "direct", "new-lease", "epoch", &m, true).unwrap())
    );
}
#[test]
fn relay_candidate_never_leaks_related_address() {
    let candidate = "candidate:123 1 udp 123 203.0.113.1 5000 typ relay raddr 192.168.1.5 rport 1234 generation 0";
    assert_eq!(
        sanitize_candidate(Route::Relay, candidate).unwrap(),
        "candidate:123 1 udp 123 203.0.113.1 5000 typ relay raddr 0.0.0.0 rport 0 generation 0"
    );
    assert!(
        sanitize_candidate(
            Route::Relay,
            "candidate:123 1 udp 123 192.168.1.5 5000 typ host"
        )
        .is_err()
    );
    assert!(
        sanitize_candidate(
            Route::Relay,
            "candidate:123 1 udp 123 203.0.113.1 5000 typ relay x-leak 192.168.1.5"
        )
        .is_err()
    );
}
#[test]
fn stale_unmute_permits_are_rejected_after_mute_or_stop() {
    let intent = IntentEpoch::default();
    let first = intent.advance();
    assert!(intent.current(first));
    let next = intent.advance();
    assert!(!intent.current(first));
    assert!(intent.current(next));
    intent.stop();
    assert!(!intent.current(next));
    assert!(!intent.current(intent.advance()));
}
#[test]
fn audio_only_sdp_removes_relay_ip_bearing_attributes() {
    let good = "v=0\r\no=- 1 1 IN IP4 0.0.0.0\r\ns=-\r\nt=0 0\r\nm=audio 9 UDP/TLS/RTP/SAVPF 111\r\nc=IN IP4 0.0.0.0\r\na=mid:0\r\na=rtcp:9 IN IP4 192.168.0.5\r\na=rtcp-mux\r\n";
    assert!(
        !sanitize_sdp(Route::Relay, good)
            .unwrap()
            .contains("192.168.0.5")
    );
    assert!(
        sanitize_sdp(
            Route::Relay,
            &good.replace("c=IN IP4 0.0.0.0", "c=IN IP4 192.168.0.5")
        )
        .is_err()
    );
    assert!(
        sanitize_sdp(
            Route::Relay,
            &format!("{good}m=video 9 UDP/TLS/RTP/SAVPF 100\r\n")
        )
        .is_err()
    );
}
#[test]
fn expired_route_authorization_cannot_be_revived_by_late_heartbeat() {
    use std::time::{Duration, Instant};
    let t = Instant::now();
    let w = AuthorizationWindow::default();
    assert!(w.refresh(t));
    assert!(!w.expired(t + Duration::from_secs(4)));
    assert!(w.refresh(t + Duration::from_secs(4)));
    assert!(!w.expired(t + Duration::from_secs(8)));
    assert!(w.expired(t + Duration::from_secs(9)));
    assert!(!w.refresh(t + Duration::from_secs(10)));
}
#[test]
fn membership_epoch_change_invalidates_even_same_relay_and_lease() {
    let m = [
        Member {
            id: 1,
            direct: false,
        },
        Member {
            id: 2,
            direct: false,
        },
    ];
    let a = Snapshot::new(1, "relay", "same-lease", "old", &m, false).unwrap();
    let b = Snapshot::new(1, "relay", "same-lease", "new", &m, false).unwrap();
    assert!(!a.still_authorized(&b));
}
#[test]
fn new_transport_preserves_worker_deafen_intent() {
    let mut new = fresh_voice_gate(true);
    new.connected();
    assert!(new.is_deafened());
    assert!(!new.can_receive());
    assert!(!new.request_unmute());
    let mut other = fresh_voice_gate(false);
    other.connected();
    assert!(other.can_receive());
    assert!(!other.can_transmit());
}
#[test]
fn a_queued_consent_from_old_display_cannot_apply_after_peer_or_epoch_change() {
    let mut g = ConsentGeneration::default();
    assert!(!g.matches(0));
    let old_display = g.activate().unwrap();
    assert!(g.matches(old_display));
    g.invalidate();
    assert_eq!(g.displayed(), None);
    assert!(!g.matches(old_display));
    let new_display = g.activate().unwrap();
    assert_ne!(old_display, new_display);
    assert!(!g.matches(old_display));
    assert!(g.matches(new_display));
    g.invalidate();
    assert!(!g.matches(new_display));
}

#[test]
fn relay_sdp_normalizes_only_the_standard_sdk_origin_placeholder() {
    // Chromium/libwebrtc generates this loopback origin placeholder independently
    // of ICE transport addresses. Relay signaling still rejects arbitrary addresses.
    let input = "v=0\r\no=- 1 1 IN IP4 127.0.0.1\r\ns=-\r\nt=0 0\r\nm=audio 9 UDP/TLS/RTP/SAVPF 111\r\nc=IN IP4 0.0.0.0\r\na=mid:0\r\na=rtcp:9 IN IP4 0.0.0.0\r\na=rtcp-mux\r\n";
    let output = sanitize_sdp(Route::Relay, input)
        .expect("ordinary SDK origin placeholder accepted and redacted");
    assert!(output.contains("o=- 1 1 IN IP4 0.0.0.0\r\n"));
    assert!(!output.contains("127.0.0.1"));
    assert!(sanitize_sdp(Route::Relay, &input.replace("127.0.0.1", "192.0.2.2")).is_err());
    assert!(sanitize_sdp(Route::Relay, &input.replace("127.0.0.1", "127.0.0.2")).is_err());
    assert!(
        sanitize_sdp(
            Route::Relay,
            &input.replace("c=IN IP4 0.0.0.0", "c=IN IP4 127.0.0.1")
        )
        .is_err()
    );
    assert!(sanitize_sdp(Route::Relay, &input.replace("o=- 1 1", "o=unexpected 1 1")).is_err());
    assert!(
        sanitize_sdp(Route::Direct, input)
            .unwrap()
            .contains("127.0.0.1")
    );
}

#[test]
fn hide_output_is_immediate_but_resume_checks_a_fresh_current_membership() {
    let not_called = || -> Result<(), &str> { panic!("no request expected") };
    assert_eq!(authorize_playout_change(true, false, not_called), Ok(true));
    assert_eq!(
        authorize_playout_change(false, false, not_called),
        Ok(false)
    );
    assert_eq!(
        authorize_playout_change(false, true, || Err("expired membership")),
        Err("expired membership")
    );
    assert_eq!(
        authorize_playout_change(false, true, || Ok::<(), &str>(())),
        Ok(true)
    );
}

#[test]
fn priority_deafen_is_latched_before_worker_and_old_restore_cannot_reopen() {
    let epochs = IntentEpoch::default();
    let safety = PriorityDeafen::default();
    let microphone = epochs.advance();
    assert!(!safety.blocked(&epochs));
    let blocked = safety.request(&epochs);
    assert!(safety.blocked(&epochs));
    assert!(!epochs.current(microphone));
    assert!(epochs.current(blocked));
    let stale_restore = epochs.advance();
    safety.request(&epochs);
    assert!(!safety.restore_current(&epochs, stale_restore));
    assert!(safety.blocked(&epochs));
    let fresh_restore = epochs.advance();
    assert!(safety.restore_current(&epochs, fresh_restore));
    assert!(!safety.blocked(&epochs));
    assert!(!epochs.current(microphone));
    epochs.stop();
    assert!(safety.blocked(&epochs));
    assert!(!safety.restore_current(&epochs, fresh_restore));
}
