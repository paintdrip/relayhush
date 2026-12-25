use relayhush_platform::*;
#[test]
fn rejects_odd_dimensions_and_unbounded_configs() {
    assert!(EncoderConfig::new(853, 480, 15, 600_000).is_err());
    assert!(EncoderConfig::new(1922, 1080, 30, 4_000_000).is_err());
    assert!(EncoderConfig::new(1280, 720, 75, 1_800_000).is_err());
    assert!(EncoderConfig::new(1280, 720, 30, 0).is_err());
    assert!(EncoderConfig::new(1280, 720, 30, 1_800_000).is_ok());
}
#[test]
fn a_negotiated_candidate_never_means_active_hardware_encoding() {
    let report = HardwareProbe {
        candidates: vec![HardwareCandidate {
            name: "example".into(),
            configuration: CandidateConfiguration::Accepted,
        }],
    };
    assert!(report.has_accepted_candidate());
    assert!(!report.hardware_encoding_active());
}
#[cfg(not(windows))]
#[test]
fn hardware_probe_reports_unsupported_on_linux() {
    let config = EncoderConfig::new(1280, 720, 30, 1_800_000).unwrap();
    assert!(matches!(
        probe_h264_hardware(config),
        Err(PlatformError::Unsupported)
    ));
}
