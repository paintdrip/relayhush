//! Opt-in private native fixture only. Do not retain or print panic payloads,
//! thread names, raw paths, backtraces, addresses, identities or tokens.
use std::io::Write;
use std::sync::atomic::{AtomicBool, AtomicU8, Ordering};

static ENABLED: AtomicBool = AtomicBool::new(false);
static PHASE: AtomicU8 = AtomicU8::new(0);

#[derive(Copy, Clone)]
#[repr(u8)]
pub(crate) enum Phase {
    CallRequested = 1,
    PeerStart,
    Joining,
    Access,
    Worker,
    Audio,
    Signaling,
    Devices,
    Connected,
    Reconnecting,
    Closed,
}

pub(crate) fn set_phase(phase: Phase) {
    if ENABLED.load(Ordering::Relaxed) {
        PHASE.store(phase as u8, Ordering::Relaxed);
    }
}

fn phase_code(phase: u8) -> &'static str {
    match phase {
        1 => "CALL_REQUESTED",
        2 => "PEER_START",
        3 => "JOINING",
        4 => "ACCESS",
        5 => "WORKER",
        6 => "AUDIO",
        7 => "SIGNALING",
        8 => "DEVICES",
        9 => "CONNECTED",
        10 => "RECONNECTING",
        11 => "CLOSED",
        _ => "STARTUP",
    }
}

fn source_site(path: &str) -> &'static str {
    let normalized = path.replace('\\', "/");
    let local = [
        ("gpui_shell/surface/call.rs", "GPUI_CALL"),
        ("gpui_shell/surface/native_media.rs", "GPUI_NATIVE_MEDIA"),
        ("gpui_shell/surface/mic_panel.rs", "GPUI_MIC_PANEL"),
        ("gpui_shell/surface.rs", "GPUI_SURFACE"),
        ("gpui_shell/mod.rs", "GPUI_SHELL"),
        ("gpui_shell/input.rs", "GPUI_INPUT"),
        ("gpui_shell/microphone.rs", "GPUI_MICROPHONE"),
        ("voice_ui.rs", "DESKTOP_VOICE"),
        ("peer_ui.rs", "DESKTOP_PEER"),
        ("main.rs", "DESKTOP_MAIN"),
        ("diagnostics.rs", "DESKTOP_DIAGNOSTICS"),
        ("avatar_ui.rs", "DESKTOP_AVATAR"),
    ];
    for (suffix, code) in local {
        let at = format!("crates/desktop/src/{suffix}");
        if normalized == at || normalized.ends_with(&format!("/{at}")) {
            return code;
        }
    }
    if normalized.ends_with("crates/media/src/sfu.rs") {
        return "MEDIA_SFU";
    }
    if normalized.ends_with("crates/media/src/peer.rs") {
        return "MEDIA_PEER";
    }
    if normalized.contains("crates/media/src/") {
        return "MEDIA";
    }
    if normalized.contains("crates/platform/src/") {
        return "PLATFORM";
    }
    if !normalized.contains("/registry/src/") {
        return "UNKNOWN";
    }
    for segment in normalized.split('/') {
        if segment.starts_with("gpui-") {
            return match normalized.rsplit('/').next().unwrap_or_default() {
                "div.rs" => "GPUI_DIV",
                "window.rs" => "GPUI_WINDOW",
                "app.rs" => "GPUI_APP",
                "accessibility.rs" => "GPUI_ACCESSIBILITY",
                _ => "GPUI_LIBRARY",
            };
        }
        for (prefix, code) in [
            ("gpui_platform_linux-", "GPUI_PLATFORM_LINUX"),
            ("gpui_platform-", "GPUI_PLATFORM"),
            ("rustls-", "RUSTLS"),
            ("livekit-api-", "LIVEKIT_API"),
            ("livekit-protocol-", "LIVEKIT_PROTOCOL"),
            ("livekit-", "LIVEKIT"),
            ("webrtc-sys-", "WEBRTC_SYS"),
            ("libwebrtc-", "WEBRTC"),
            ("accesskit-", "ACCESSKIT"),
            ("accesskit_unix-", "ACCESSKIT"),
            ("tokio-", "TOKIO"),
            ("cpal-", "CPAL"),
        ] {
            if segment.starts_with(prefix) {
                return code;
            }
        }
    }
    "UNKNOWN"
}

fn source_line(site: &str, line: u32) -> u32 {
    if site != "UNKNOWN" && line <= 999999 {
        line
    } else {
        0
    }
}

pub(crate) fn install_from_env() {
    // The isolated native launcher alone opts in. Ordinary clients retain their
    // original default panic behavior; this does not change call state or recovery.
    if std::env::var_os("RELAYHUSH_PRIVATE_GUI_PANIC_RECEIPT").as_deref()
        != Some(std::ffi::OsStr::new("1"))
    {
        return;
    }
    ENABLED.store(true, Ordering::Relaxed);
    std::panic::set_hook(Box::new(|info| {
        let (site, line) = info.location().map_or(("UNKNOWN", 0), |loc| {
            let site = source_site(loc.file());
            (site, source_line(site, loc.line()))
        });
        let phase = phase_code(PHASE.load(Ordering::Relaxed));
        let _ = writeln!(
            std::io::stderr().lock(),
            "RELAYHUSH_PRIVATE_PANIC site={site} line={line} phase={phase}"
        );
    }));
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn source_sites_are_fixed_not_arbitrary_file_paths() {
        assert_eq!(
            source_site("crates/desktop/src/gpui_shell/surface/call.rs"),
            "GPUI_CALL"
        );
        assert_eq!(
            source_site(
                "/home/runner/.cargo/registry/src/index.crates.io-abc/gpui-0.3.0/src/elements/div.rs"
            ),
            "GPUI_DIV"
        );
        assert_eq!(
            source_site(
                "/home/runner/.cargo/registry/src/index.crates.io-abc/rustls-0.23.49/src/crypto/mod.rs"
            ),
            "RUSTLS"
        );
        assert_eq!(source_site("/some/secret/user-token.rs"), "UNKNOWN");
        assert_eq!(source_line("UNKNOWN", 123456), 0);
        assert_eq!(source_line("GPUI_CALL", 9999999), 0);
        assert_eq!(source_line("GPUI_CALL", 88), 88);
    }
    #[test]
    fn phase_values_are_fixed_and_bounded() {
        assert_eq!(phase_code(Phase::PeerStart as u8), "PEER_START");
        assert_eq!(phase_code(Phase::Signaling as u8), "SIGNALING");
        assert_eq!(phase_code(255), "STARTUP");
    }
}
