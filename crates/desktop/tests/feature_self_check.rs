#[test]
fn self_check_reports_the_compiled_media_and_windows_renderer_independently() {
    let output = std::process::Command::new(env!("CARGO_BIN_EXE_relayhush-desktop"))
        .arg("--self-check")
        .output()
        .expect("start the normal desktop self-check");
    assert!(output.status.success());
    let text = std::str::from_utf8(&output.stdout).unwrap();
    #[cfg(feature = "voice")]
    let gain = relayhush_media::participant_gain_supported();
    #[cfg(not(feature = "voice"))]
    let gain = false;
    for marker in [
        format!("Subscriber-local voice/stream gain compiled: {gain}"),
        format!("GPUI workbench compiled: {}", cfg!(feature = "gpui-shell")),
        format!(
            "Windows GPUI D3D11 renderer selected: {}",
            cfg!(all(windows, feature = "gpui-shell"))
        ),
        format!(
            "Windows native DX12 renderer compiled: {}",
            cfg!(all(
                target_os = "windows",
                feature = "windows-native-renderer",
                not(feature = "gpui-shell")
            ))
        ),
    ] {
        assert_eq!(
            text.lines().filter(|line| **line == marker).count(),
            1,
            "{marker}"
        );
    }
}
