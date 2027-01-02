//! OS adapters. Never capture without an explicitly approved target.
#[cfg(windows)]
mod invite_clipboard;
#[cfg(windows)]
pub mod microphone;
#[cfg(windows)]
pub use invite_clipboard::copy_member_invitation;
/// Current Windows clipboard sequence, queried only for a deliberate paste.
/// Zero means no station access; callers refuse unavailable snapshots.
#[cfg(windows)]
pub fn clipboard_sequence() -> u32 {
    // SAFETY: this Win32 query takes no pointers, grants no access and reads no contents.
    unsafe { windows_sys::Win32::System::DataExchange::GetClipboardSequenceNumber() }
}
use std::sync::{Arc, Mutex};

use std::time::{Duration, Instant};
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum CaptureTarget {
    Window(u64),
    Monitor(u64),
}
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct CaptureTargetInfo {
    pub target: CaptureTarget,
    pub name: String,
}
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum CaptureQuality {
    P480_15,
    P720_30,
    P1080_30,
    P1080_60,
}
impl CaptureQuality {
    pub const fn dimensions(self) -> (u32, u32, u32) {
        match self {
            Self::P480_15 => (854, 480, 15),
            Self::P720_30 => (1280, 720, 30),
            Self::P1080_30 => (1920, 1080, 30),
            Self::P1080_60 => (1920, 1080, 60),
        }
    }
}
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum CaptureStatus {
    Running,
    Stopped,
    Ended,
    Failed,
}
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum PlatformError {
    Unsupported,
    NotApproved,
    InvalidFrame,
    InvalidTarget,
    WindowScopeUnavailable,
    Os(String),
}
#[cfg(any(windows, test))]
impl CaptureTarget {
    fn require_window_scope(self, secondary_windows_supported: bool) -> Result<(), PlatformError> {
        if matches!(self, Self::Window(_)) && !secondary_windows_supported {
            Err(PlatformError::WindowScopeUnavailable)
        } else {
            Ok(())
        }
    }
}
#[cfg(test)]
#[test]
fn old_windows_never_widens_a_window_to_a_monitor() {
    assert_eq!(
        CaptureTarget::Window(7).require_window_scope(false),
        Err(PlatformError::WindowScopeUnavailable)
    );
    assert_eq!(CaptureTarget::Window(7).require_window_scope(true), Ok(()));
    assert_eq!(
        CaptureTarget::Monitor(9).require_window_scope(false),
        Ok(())
    );
}
impl std::fmt::Display for PlatformError {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            Self::Os(s) => write!(f, "OS operation failed: {s}"),
            e => write!(f, "{e:?}"),
        }
    }
}
impl std::error::Error for PlatformError {}

#[derive(Debug, Clone)]
pub struct Frame {
    pub width: u32,
    pub height: u32,
    pub bgra: Vec<u8>,
}
impl Frame {
    pub fn new(width: u32, height: u32, bgra: Vec<u8>) -> Result<Self, PlatformError> {
        if width == 0
            || height == 0
            || width > 1920
            || height > 1080
            || bgra.len() != width as usize * height as usize * 4
        {
            return Err(PlatformError::InvalidFrame);
        }
        Ok(Self {
            width,
            height,
            bgra,
        })
    }
}
#[derive(Debug)]
struct Slot {
    status: CaptureStatus,
    frame: Option<Frame>,
    interval: Duration,
    delivered: Option<Instant>,
}
/// A single, consuming, newest-frame slot. Closure and reads are linearized.
#[derive(Debug, Clone)]
pub struct FrameSource(Arc<Mutex<Slot>>);
impl Default for FrameSource {
    fn default() -> Self {
        Self::new()
    }
}
impl FrameSource {
    pub fn new() -> Self {
        Self::with_interval(Duration::ZERO)
    }
    fn with_interval(interval: Duration) -> Self {
        Self(Arc::new(Mutex::new(Slot {
            status: CaptureStatus::Running,
            frame: None,
            interval,
            delivered: None,
        })))
    }
    pub fn push(&self, frame: Frame) -> bool {
        let Ok(mut s) = self.0.lock() else {
            return false;
        };
        if s.status != CaptureStatus::Running {
            return false;
        }
        s.frame = Some(frame);
        true
    }
    pub fn latest(&self) -> Option<Frame> {
        self.take_at(Instant::now())
    }
    fn take_at(&self, now: Instant) -> Option<Frame> {
        let mut s = self.0.lock().ok()?;
        // Pace delivery rather than discarding WGC events. Static changes have no
        // guaranteed follow-up event. Leave the last eligible frame in the bounded slot.
        if s.status != CaptureStatus::Running
            || s.delivered
                .is_some_and(|time| now.saturating_duration_since(time) < s.interval)
        {
            return None;
        }
        let frame = s.frame.take()?;
        s.delivered = Some(now);
        Some(frame)
    }
    pub fn close(&self, status: CaptureStatus) {
        if let Ok(mut s) = self.0.lock()
            && s.status == CaptureStatus::Running
            && status != CaptureStatus::Running
        {
            s.status = status;
            s.frame = None;
        }
    }
    pub fn status(&self) -> CaptureStatus {
        self.0
            .lock()
            .map(|s| s.status)
            .unwrap_or(CaptureStatus::Failed)
    }
}
/// A released input arms the next press; unavailable input disarms it.
#[derive(Debug, Default)]
pub struct HoldKey {
    armed: bool,
}
impl HoldKey {
    pub fn update(&mut self, down: bool, available: bool) -> bool {
        if !available {
            self.armed = false;
            return false;
        }
        if !down {
            self.armed = true;
            return false;
        }
        self.armed
    }
}

#[cfg(windows)]
mod native;
#[cfg(not(windows))]
mod native {
    use super::*;
    pub struct NativeCapture;
    pub fn list_targets() -> Result<Vec<CaptureTargetInfo>, PlatformError> {
        Err(PlatformError::Unsupported)
    }
    impl NativeCapture {
        pub fn start(
            _: CaptureTarget,
            _: CaptureQuality,
            _: FrameSource,
        ) -> Result<Self, PlatformError> {
            Err(PlatformError::Unsupported)
        }
        pub fn stop(&mut self) {}
        pub fn ended(&self) -> bool {
            true
        }
    }
    pub fn key_down(_: u16) -> Result<bool, PlatformError> {
        Err(PlatformError::Unsupported)
    }
}
pub use native::{key_down, list_targets};
/// Native acquisition only; consumers must separately authorize transmission.
pub struct CaptureSession {
    source: FrameSource,
    native: native::NativeCapture,
}
impl CaptureSession {
    pub fn start(
        target: CaptureTarget,
        approved: bool,
        quality: CaptureQuality,
    ) -> Result<Self, PlatformError> {
        if !approved {
            return Err(PlatformError::NotApproved);
        }
        let source = FrameSource::with_interval(Duration::from_secs_f64(
            1.0 / f64::from(quality.dimensions().2),
        ));
        let native = native::NativeCapture::start(target, quality, source.clone())?;
        Ok(Self { source, native })
    }
    pub fn latest_frame(&self) -> Option<Frame> {
        self.status();
        self.source.latest()
    }
    pub fn status(&self) -> CaptureStatus {
        if self.native.ended() {
            self.source.close(CaptureStatus::Failed);
        }
        self.source.status()
    }
    pub fn stop(&mut self) {
        self.source.close(CaptureStatus::Stopped);
        self.native.stop();
    }
}
impl Drop for CaptureSession {
    fn drop(&mut self) {
        self.stop();
    }
}
/// CPU nearest-neighbor downscale of BGRA8 from an explicit captured texture.
/// Source row padding is skipped; aspect ratio is preserved and never upscaled.
pub fn scale_bgra(
    raw: &[u8],
    w: u32,
    h: u32,
    pitch: usize,
    quality: CaptureQuality,
) -> Result<Frame, PlatformError> {
    if w == 0
        || h == 0
        || w > 8192
        || h > 8192
        || pitch < w as usize * 4
        || pitch.checked_mul(h as usize).is_none_or(|n| n > raw.len())
    {
        return Err(PlatformError::InvalidFrame);
    }
    let (mw, mh, _) = quality.dimensions();
    let (ow, oh) = if w <= mw && h <= mh {
        (w, h)
    } else if u64::from(w) * u64::from(mh) > u64::from(h) * u64::from(mw) {
        (mw, (h * mw / w).max(1))
    } else {
        ((w * mh / h).max(1), mh)
    };
    let mut out = vec![0; ow as usize * oh as usize * 4];
    for y in 0..oh as usize {
        let sy = y * h as usize / oh as usize;
        for x in 0..ow as usize {
            let sx = x * w as usize / ow as usize;
            let src = sy * pitch + sx * 4;
            let dest = (y * ow as usize + x) * 4;
            out[dest..dest + 4].copy_from_slice(&raw[src..src + 4]);
        }
    }
    Frame::new(ow, oh, out)
}
/// No chat, participant names, or other sensitive information are shown.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum OverlayStatus {
    Muted,
    Deafened,
    Listening,
    Talking,
    Sharing,
    SharingDeafened,
}
#[derive(Debug, Default, Clone, Copy, PartialEq, Eq)]
pub enum OverlayLanguage {
    #[default]
    English,
    Russian,
}
impl OverlayStatus {
    /// Map only acknowledged media state; no control action or media access.
    pub fn from_receipt(call: call_cues::CallState, talking: bool, sharing: bool) -> Self {
        if sharing && call.deafened {
            Self::SharingDeafened
        } else if sharing {
            Self::Sharing
        } else if call.deafened {
            Self::Deafened
        } else if call.muted {
            Self::Muted
        } else if talking {
            Self::Talking
        } else {
            Self::Listening
        }
    }

    pub fn visible_with(self, enabled: bool, hide_while_sharing: bool) -> bool {
        enabled && !(hide_while_sharing && matches!(self, Self::Sharing | Self::SharingDeafened))
    }

    pub fn label(self, language: OverlayLanguage) -> &'static str {
        match (self, language) {
            (Self::Deafened, OverlayLanguage::English) => "Relayhush | Sound off",
            (Self::Deafened, OverlayLanguage::Russian) => "Relayhush | Звук выкл.",
            (Self::SharingDeafened, OverlayLanguage::English) => "Relayhush | Sharing · sound off",
            (Self::SharingDeafened, OverlayLanguage::Russian) => "Relayhush | Экран · звук выкл.",
            (Self::Muted, OverlayLanguage::English) => "Relayhush | Mic muted",
            (Self::Listening, OverlayLanguage::English) => "Relayhush | Listening",
            (Self::Talking, OverlayLanguage::English) => "Relayhush | Talking",
            (Self::Sharing, OverlayLanguage::English) => "Relayhush | Sharing",
            (Self::Muted, OverlayLanguage::Russian) => "Relayhush | Микрофон выкл.",
            (Self::Listening, OverlayLanguage::Russian) => "Relayhush | Слушаю",
            (Self::Talking, OverlayLanguage::Russian) => "Relayhush | Говорю",
            (Self::Sharing, OverlayLanguage::Russian) => "Relayhush | Демонстрация",
        }
    }
    pub fn wide_label(self, language: OverlayLanguage) -> Vec<u16> {
        self.label(language)
            .encode_utf16()
            .chain(std::iter::once(0))
            .collect()
    }
}
#[cfg(windows)]
pub use native::OverlayWindow;
#[cfg(not(windows))]
pub struct OverlayWindow;
#[cfg(not(windows))]
impl OverlayWindow {
    pub fn new(x: i32, y: i32, status: OverlayStatus) -> Result<Self, PlatformError> {
        Self::new_localized(x, y, status, OverlayLanguage::English)
    }
    pub fn new_localized(
        _: i32,
        _: i32,
        _: OverlayStatus,
        _: OverlayLanguage,
    ) -> Result<Self, PlatformError> {
        Err(PlatformError::Unsupported)
    }
    pub fn set_status(&self, status: OverlayStatus) -> Result<(), PlatformError> {
        self.set_status_localized(status, OverlayLanguage::English)
    }
    pub fn set_status_localized(
        &self,
        _: OverlayStatus,
        _: OverlayLanguage,
    ) -> Result<(), PlatformError> {
        Err(PlatformError::Unsupported)
    }
}

mod encoder_probe;
pub use encoder_probe::*;

/// Resolve the Windows shell executable from the shared OS system directory,
/// never from process environment variables or PATH. Call on an I/O worker.
#[cfg(windows)]
pub fn system_explorer_path() -> Result<std::path::PathBuf, PlatformError> {
    use std::{
        ffi::OsString,
        os::windows::{ffi::OsStringExt, fs::MetadataExt},
        path::PathBuf,
    };
    use windows_sys::Win32::System::SystemInformation::GetSystemWindowsDirectoryW;

    // GetSystemWindowsDirectoryW is preferable to a per-user Windows directory
    // under Terminal Services. 32K UTF-16 code units bounds the OS query.
    // https://learn.microsoft.com/windows/win32/api/sysinfoapi/nf-sysinfoapi-getsystemwindowsdirectoryw
    let mut buffer = vec![0u16; 32768];
    // SAFETY: the writable buffer has the advertised capacity.
    let len =
        unsafe { GetSystemWindowsDirectoryW(buffer.as_mut_ptr(), buffer.len() as u32) } as usize;
    if len == 0 || len >= buffer.len() {
        return Err(PlatformError::Os(
            "Windows system directory unavailable".into(),
        ));
    }
    let directory = PathBuf::from(OsString::from_wide(&buffer[..len]));
    if !directory.is_absolute() {
        return Err(PlatformError::Os("Invalid Windows system directory".into()));
    }
    let path = directory.join("explorer.exe");
    let metadata =
        std::fs::symlink_metadata(&path).map_err(|error| PlatformError::Os(error.to_string()))?;
    // FILE_ATTRIBUTE_REPARSE_POINT: reject a replacement symlink or reparse file.
    if !metadata.is_file() || metadata.file_attributes() & 0x400 != 0 {
        return Err(PlatformError::Os("Windows Explorer unavailable".into()));
    }
    Ok(path)
}

#[cfg(test)]
mod overlay_language_tests {
    use super::*;

    #[test]
    fn confirmed_output_mute_is_not_a_microphone_only_mute_in_the_game_hud() {
        use call_cues::CallState;
        let off = CallState {
            muted: true,
            deafened: true,
        };
        let listening = CallState {
            muted: true,
            deafened: false,
        };
        let status = OverlayStatus::from_receipt(off, false, false);
        assert_eq!(
            status.label(OverlayLanguage::Russian),
            "Relayhush | Звук выкл."
        );
        assert_eq!(
            status.label(OverlayLanguage::English),
            "Relayhush | Sound off"
        );
        assert_ne!(status, OverlayStatus::from_receipt(listening, false, false));
        // A stale local level cannot turn an actual hearing stop into Talking.
        assert_eq!(OverlayStatus::from_receipt(off, true, false), status);
        let shared = OverlayStatus::from_receipt(off, false, true);
        assert_eq!(
            shared.label(OverlayLanguage::English),
            "Relayhush | Sharing · sound off"
        );
        assert_eq!(
            shared.label(OverlayLanguage::Russian),
            "Relayhush | Экран · звук выкл."
        );
        assert!(!shared.visible_with(true, true));
        assert!(shared.visible_with(true, false));
        assert!(!shared.visible_with(false, false));
        assert!(status.visible_with(true, true));
        let open = CallState {
            muted: false,
            deafened: false,
        };
        assert_eq!(
            OverlayStatus::from_receipt(listening, true, false),
            OverlayStatus::Muted
        );
        assert_eq!(
            OverlayStatus::from_receipt(open, true, false),
            OverlayStatus::Talking
        );
        assert_eq!(
            OverlayStatus::from_receipt(open, false, false),
            OverlayStatus::Listening
        );
        let ordinary_share = OverlayStatus::from_receipt(listening, false, true);
        assert_eq!(ordinary_share, OverlayStatus::Sharing);
        assert!(!ordinary_share.visible_with(true, true));
    }

    #[test]
    fn overlay_status_labels_are_localized_and_safe_for_utf16() {
        let statuses = [
            OverlayStatus::Muted,
            OverlayStatus::Listening,
            OverlayStatus::Talking,
            OverlayStatus::Sharing,
        ];
        for (status, english, russian) in [
            (
                statuses[0],
                "Relayhush | Mic muted",
                "Relayhush | Микрофон выкл.",
            ),
            (statuses[1], "Relayhush | Listening", "Relayhush | Слушаю"),
            (statuses[2], "Relayhush | Talking", "Relayhush | Говорю"),
            (
                statuses[3],
                "Relayhush | Sharing",
                "Relayhush | Демонстрация",
            ),
        ] {
            assert_eq!(status.label(OverlayLanguage::English), english);
            assert_eq!(status.label(OverlayLanguage::Russian), russian);
            let wide = status.wide_label(OverlayLanguage::Russian);
            assert_eq!(wide.last(), Some(&0));
            assert!(!wide[..wide.len() - 1].contains(&0));
            assert_eq!(
                String::from_utf16(&wide[..wide.len() - 1]).unwrap(),
                russian
            );
        }
        assert_eq!(OverlayLanguage::default(), OverlayLanguage::English);
    }
}

#[cfg(test)]
mod paced_source_tests {
    use super::*;
    use std::time::{Duration, Instant};

    #[test]
    fn paced_read_keeps_final_change_and_never_resurrects_closed_frame() {
        let interval = Duration::from_millis(32);
        let source = FrameSource::with_interval(interval);
        let t = Instant::now();
        let draw = |v| Frame {
            width: 1,
            height: 1,
            bgra: vec![v; 4],
        };
        assert!(source.push(draw(1)));
        assert_eq!(source.take_at(t).unwrap().bgra[0], 1);
        assert!(source.push(draw(2)));
        assert!(source.take_at(t + interval / 4).is_none());
        assert!(source.push(draw(3)));
        assert!(source.take_at(t + interval / 2).is_none());
        assert_eq!(source.take_at(t + interval).unwrap().bgra[0], 3);
        assert!(source.take_at(t + interval * 2).is_none());
        // A poll without a frame must not advance the delivery clock.
        assert!(source.push(draw(4)));
        assert_eq!(source.take_at(t + interval * 2).unwrap().bgra[0], 4);
        assert!(source.push(draw(5)));
        source.close(CaptureStatus::Ended);
        assert!(!source.push(draw(6)));
        assert!(source.take_at(t + interval * 4).is_none());
    }
}

pub mod call_cues;

#[cfg(windows)]
pub mod avatar_picker;

pub mod credentials;
