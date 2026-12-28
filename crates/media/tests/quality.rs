use relayhush_media::{
    MediaHealth, QualityLevel, ScreenEncoder, ScreenPlan, ScreenProfile, ScreenQualityController,
    TrackHealth,
};

fn good(bps: u64) -> MediaHealth {
    MediaHealth {
        available_outgoing_bps: Some(bps),
        audio: TrackHealth {
            loss_fraction: Some(0.01),
            rtt_ms: Some(80.),
            ..Default::default()
        },
        screen: TrackHealth {
            encoder_hardware: Some(true),
            ..Default::default()
        },
        ..Default::default()
    }
}
fn bad() -> MediaHealth {
    MediaHealth {
        available_outgoing_bps: Some(500_000),
        audio: TrackHealth {
            loss_fraction: Some(0.08),
            rtt_ms: Some(350.),
            ..Default::default()
        },
        ..Default::default()
    }
}

#[test]
fn profiles_have_distinct_geometry_bitrate_and_software_ceiling() {
    let small = ScreenPlan::resolve(ScreenProfile::P480_15, false);
    let middle = ScreenPlan::resolve(ScreenProfile::P720_30, false);
    let fallback = ScreenPlan::resolve(ScreenProfile::P1080_30, false);
    let high = ScreenPlan::resolve(ScreenProfile::P1080_30, true);
    assert_eq!(small.geometry().height(), 480);
    assert_eq!(small.geometry().fps(), 15);
    assert_eq!(middle.geometry().height(), 720);
    assert_eq!(fallback.geometry(), middle.geometry());
    assert!(!fallback.hardware_preferred());
    #[cfg(not(feature = "vp8-only-screen"))]
    {
        assert_eq!(high.geometry().height(), 1080);
        assert!(high.hardware_preferred());
        assert_eq!(
            high.publication_encoder(true),
            Some(ScreenEncoder::HardwareH264)
        );
        assert!(middle.bitrate_bps() < high.bitrate_bps());
    }
    #[cfg(feature = "vp8-only-screen")]
    {
        assert_eq!(high.geometry(), middle.geometry());
        assert!(!high.hardware_preferred());
        assert_eq!(
            high.publication_encoder(true),
            Some(ScreenEncoder::SoftwareVp8)
        );
    }
    assert!(small.bitrate_bps() < middle.bitrate_bps());
}

#[test]
fn auto_degrades_after_confirmed_poor_samples_and_upgrade_requires_sustained_good_samples() {
    let mut quality = ScreenQualityController::new(ScreenProfile::Auto, true);
    assert_eq!(quality.current().level(), QualityLevel::P720_30);
    assert!(quality.observe(&bad()).is_none());
    let down = quality
        .observe(&bad())
        .expect("two bad samples should recommend downgrade");
    assert_eq!(down.level(), QualityLevel::P480_15);
    assert_eq!(
        quality.current().level(),
        QualityLevel::P720_30,
        "not applied until actual transition succeeds"
    );
    assert!(
        quality.observe(&bad()).is_none(),
        "do not queue another transition while pending"
    );
    assert!(quality.commit_transition(down));
    for _ in 0..4 {
        assert!(quality.observe(&good(8_000_000)).is_none());
    }
    let up = quality
        .observe(&good(8_000_000))
        .expect("five good samples should recommend one rung up");
    assert_eq!(up.level(), QualityLevel::P720_30);
    assert!(quality.commit_transition(up));
}

#[test]
fn unknown_samples_do_not_fake_good_network_or_accumulate_hysteresis() {
    let mut quality = ScreenQualityController::new(ScreenProfile::Auto, true);
    assert!(quality.observe(&bad()).is_none());
    assert!(quality.observe(&MediaHealth::default()).is_none());
    assert!(quality.observe(&bad()).is_none());
    for _ in 0..20 {
        assert!(quality.observe(&MediaHealth::default()).is_none());
    }
    assert_eq!(quality.current().level(), QualityLevel::P720_30);
}

#[cfg(not(feature = "vp8-only-screen"))]
#[test]
fn software_encoder_observation_caps_high_profile_and_manual_low_never_upgrades() {
    let mut quality = ScreenQualityController::new(ScreenProfile::P1080_30, true);
    let actual_software = MediaHealth {
        screen: TrackHealth {
            encoder_hardware: Some(false),
            ..Default::default()
        },
        ..Default::default()
    };
    let down = quality
        .observe(&actual_software)
        .expect("software fallback forces <=720p immediately");
    assert_eq!(down.level(), QualityLevel::P720_30);
    assert!(!down.hardware_preferred());
    assert!(quality.commit_transition(down));
    for _ in 0..10 {
        assert!(quality.observe(&good(20_000_000)).is_none());
    }
    let mut low = ScreenQualityController::new(ScreenProfile::P480_15, true);
    for _ in 0..10 {
        assert!(low.observe(&good(20_000_000)).is_none());
    }
}

#[cfg(feature = "vp8-only-screen")]
#[test]
fn vp8_policy_never_requests_hardware_or_upgrades_past_720_even_if_reported_available() {
    for p in [
        ScreenProfile::Auto,
        ScreenProfile::P480_15,
        ScreenProfile::P720_30,
        ScreenProfile::P1080_30,
    ] {
        let plan = ScreenPlan::resolve(p, true);
        assert!(!plan.hardware_preferred());
        assert!(
            plan.geometry().width() <= 1280
                && plan.geometry().height() <= 720
                && plan.geometry().fps() <= 30
        );
        assert_eq!(
            plan.publication_encoder(true),
            Some(ScreenEncoder::SoftwareVp8)
        );
        let mut controller = ScreenQualityController::new(p, true);
        for _ in 0..20 {
            if let Some(next) = controller.observe(&good(20_000_000)) {
                assert!(next.level() <= QualityLevel::P720_30);
                assert!(!next.hardware_preferred());
                assert!(controller.commit_transition(next));
            }
        }
        assert!(controller.current().level() <= QualityLevel::P720_30);
    }
}
