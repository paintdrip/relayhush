use super::*;
use std::collections::HashMap;
use std::os::windows::io::{AsRawHandle, FromRawHandle, OwnedHandle};
use std::sync::atomic::{AtomicBool, AtomicU64, Ordering};
use std::time::{Duration, Instant};
use windows_capture::{
    capture::{CaptureControl, Context, GraphicsCaptureApiHandler},
    frame::Frame as WgcFrame,
    graphics_capture_api::{GraphicsCaptureApi, InternalCaptureControl},
    monitor::Monitor,
    settings::{
        ColorFormat, CursorCaptureSettings, DirtyRegionSettings, DrawBorderSettings,
        GraphicsCaptureItemType, MinimumUpdateIntervalSettings, SecondaryWindowSettings, Settings,
    },
    window::Window,
};

fn os(e: impl std::fmt::Display) -> PlatformError {
    PlatformError::Os(e.to_string())
}
use windows::{
    Foundation::TypedEventHandler,
    Graphics::Capture::GraphicsCaptureItem,
    Win32::System::Com::{CO_MTA_USAGE_COOKIE, CoDecrementMTAUsage, CoIncrementMTAUsage},
};

// Microsoft documents the opaque usage cookie may be released on a different
// thread. Keep COM's MTA alive while the agile capture item exists.
struct MtaUsage(usize);
impl MtaUsage {
    fn new() -> Result<Self, PlatformError> {
        // SAFETY: increments process COM MTA usage; paired by Drop.
        unsafe { CoIncrementMTAUsage() }
            .map(|cookie| Self(cookie.0 as usize))
            .map_err(os)
    }
}
impl Drop for MtaUsage {
    fn drop(&mut self) {
        // SAFETY: cookie was obtained from the successful increment.
        let _ = unsafe { CoDecrementMTAUsage(CO_MTA_USAGE_COOKIE(self.0 as *mut _)) };
    }
}
#[derive(Clone, Copy)]
enum Detail {
    Window(Window),
    Monitor(Monitor),
}
/// Snapshot for validation only. Capture always uses the original bound
/// GraphicsCaptureItem, never this numeric HWND to acquire a new target.
#[derive(Clone, Copy, PartialEq, Eq)]
struct WindowOwner {
    hwnd: usize,
    pid: u32,
    thread: u32,
}
impl WindowOwner {
    fn observe(hwnd: usize) -> Option<Self> {
        if hwnd == 0 {
            return None;
        }
        let mut pid = 0;
        // SAFETY: this reads the owner of the input HWND into our stack only.
        // On invalid/destroyed handles the documented return value is zero.
        let thread = unsafe {
            windows_sys::Win32::UI::WindowsAndMessaging::GetWindowThreadProcessId(
                hwnd as _, &mut pid,
            )
        };
        (thread != 0 && pid != 0).then_some(Self { hwnd, pid, thread })
    }
}

/// A non-inheritable SYNCHRONIZE-only handle is acquired only for the one
/// explicitly approved window, not for all enumerated sources. No process
/// memory, executable path, injection, system input, or replacement lookup.
struct SelectedWindow {
    identity: WindowOwner,
    process: OwnedHandle,
}
impl SelectedWindow {
    fn bind(identity: WindowOwner) -> Result<Self, PlatformError> {
        use windows_sys::Win32::System::Threading::{OpenProcess, PROCESS_SYNCHRONIZE};
        // SAFETY: no elevated rights; the successful handle is immediately
        // transferred exactly once to Rust's OwnedHandle and not inherited.
        let raw = unsafe { OpenProcess(PROCESS_SYNCHRONIZE, 0, identity.pid) };
        if raw.is_null() {
            return Err(PlatformError::InvalidTarget);
        }
        let bound = Self {
            identity,
            process: unsafe { OwnedHandle::from_raw_handle(raw) },
        };
        if !bound.alive() {
            return Err(PlatformError::InvalidTarget);
        }
        Ok(bound)
    }
    fn alive(&self) -> bool {
        use windows_sys::Win32::{
            Foundation::WAIT_TIMEOUT, System::Threading::WaitForSingleObject,
        };
        // SAFETY: this is our own valid synchronization handle, never closed
        // while in use, and a zero-duration wait; failure is fail-closed.
        let state = unsafe { WaitForSingleObject(self.process.as_raw_handle(), 0) };
        state == WAIT_TIMEOUT && WindowOwner::observe(self.identity.hwnd) == Some(self.identity)
    }
}
struct CaptureLifetime {
    closed: Arc<AtomicBool>,
    window: Option<SelectedWindow>,
}
impl CaptureLifetime {
    fn alive(&self) -> bool {
        if self.closed.load(Ordering::Acquire) {
            return false;
        }
        if self.window.as_ref().is_some_and(|window| !window.alive()) {
            self.closed.store(true, Ordering::Release);
            return false;
        }
        true
    }
}
struct BoundInput {
    item: GraphicsCaptureItem,
    detail: Detail,
}
impl TryFrom<BoundInput> for GraphicsCaptureItemType {
    type Error = PlatformError;
    fn try_from(input: BoundInput) -> Result<Self, Self::Error> {
        Ok(match input.detail {
            Detail::Window(w) => Self::Window((input.item, w)),
            Detail::Monitor(m) => Self::Monitor((input.item, m)),
        })
    }
}
struct BoundSelection {
    item: GraphicsCaptureItem,
    detail: Detail,
    owner: Option<WindowOwner>,
    closed: Arc<AtomicBool>,
    event_token: i64,
    created: Instant,
    _mta: Arc<MtaUsage>,
}
impl BoundSelection {
    fn new(detail: Detail, mta: Arc<MtaUsage>) -> Result<Self, PlatformError> {
        let owner = match detail {
            Detail::Window(w) => Some(
                WindowOwner::observe(w.as_raw_hwnd() as usize)
                    .ok_or(PlatformError::InvalidTarget)?,
            ),
            Detail::Monitor(_) => None,
        };
        let converted: GraphicsCaptureItemType = match detail {
            Detail::Window(w) => w.try_into().map_err(os)?,
            Detail::Monitor(m) => m.try_into().map_err(os)?,
        };
        let item = match converted {
            GraphicsCaptureItemType::Window((i, _)) | GraphicsCaptureItemType::Monitor((i, _)) => i,
            _ => return Err(PlatformError::InvalidTarget),
        };
        let closed = Arc::new(AtomicBool::new(false));
        let signal = closed.clone();
        let event_token = item
            .Closed(&TypedEventHandler::new(move |_, _| {
                signal.store(true, Ordering::Release);
                Ok(())
            }))
            .map_err(os)?;
        Ok(Self {
            item,
            detail,
            owner,
            closed,
            event_token,
            created: Instant::now(),
            _mta: mta,
        })
    }
    fn input(&self) -> BoundInput {
        BoundInput {
            item: self.item.clone(),
            detail: self.detail,
        }
    }
    fn available(&self) -> bool {
        !self.closed.load(Ordering::Acquire)
            && self
                .owner
                .is_none_or(|owner| WindowOwner::observe(owner.hwnd) == Some(owner))
            && self.created.elapsed() <= Duration::from_secs(60)
    }
}
impl Drop for BoundSelection {
    fn drop(&mut self) {
        let _ = self.item.RemoveClosed(self.event_token);
    }
}
static TARGETS: std::sync::LazyLock<Mutex<HashMap<u64, BoundSelection>>> =
    std::sync::LazyLock::new(|| Mutex::new(HashMap::new()));
static NEXT_ID: AtomicU64 = AtomicU64::new(1);
pub fn list_targets() -> Result<Vec<CaptureTargetInfo>, PlatformError> {
    let mut store = TARGETS.lock().map_err(|_| PlatformError::InvalidTarget)?;
    store.clear();
    let mta = Arc::new(MtaUsage::new()?);
    let details = Window::enumerate()
        .map_err(os)?
        .into_iter()
        .map(Detail::Window)
        .chain(
            Monitor::enumerate()
                .map_err(os)?
                .into_iter()
                .map(Detail::Monitor),
        );
    let mut result = Vec::new();
    for detail in details.take(512) {
        let Ok(selection) = BoundSelection::new(detail, mta.clone()) else {
            continue;
        };
        // Use the display label from the already bound Windows object, not a
        // later title/handle lookup. No new GraphicsCaptureItem is made at start.
        let Ok(name) = selection.item.DisplayName() else {
            continue;
        };
        let name = name.to_string_lossy();
        if name.trim().is_empty() || !selection.available() {
            continue;
        }
        let id = NEXT_ID.fetch_add(1, Ordering::Relaxed);
        let target = match detail {
            Detail::Window(_) => CaptureTarget::Window(id),
            Detail::Monitor(_) => CaptureTarget::Monitor(id),
        };
        store.insert(id, selection);
        result.push(CaptureTargetInfo { target, name });
    }
    Ok(result)
}
struct Handler {
    source: FrameSource,
    quality: CaptureQuality,
    lifetime: Arc<CaptureLifetime>,
}
impl GraphicsCaptureApiHandler for Handler {
    type Flags = (FrameSource, CaptureQuality, Arc<CaptureLifetime>);
    type Error = PlatformError;
    fn new(ctx: Context<Self::Flags>) -> Result<Self, Self::Error> {
        let (source, quality, lifetime) = ctx.flags;
        Ok(Self {
            source,
            quality,
            lifetime,
        })
    }
    fn on_frame_arrived(
        &mut self,
        frame: &mut WgcFrame,
        control: InternalCaptureControl,
    ) -> Result<(), Self::Error> {
        if !self.lifetime.alive() {
            self.source.close(CaptureStatus::Ended);
        }
        if self.source.status() != CaptureStatus::Running {
            control.stop();
            return Ok(());
        }
        let result = copy_frame(frame, self.quality);
        match result {
            Ok(frame) => {
                if !self.lifetime.alive() {
                    self.source.close(CaptureStatus::Ended);
                    control.stop();
                } else {
                    self.source.push(frame);
                }
                Ok(())
            }
            Err(e) => {
                self.source.close(CaptureStatus::Failed);
                control.stop();
                Err(e)
            }
        }
    }
    fn on_closed(&mut self) -> Result<(), Self::Error> {
        self.source.close(CaptureStatus::Ended);
        Ok(())
    }
}
fn copy_frame(frame: &mut WgcFrame, quality: CaptureQuality) -> Result<Frame, PlatformError> {
    let (w, h) = (frame.width(), frame.height());
    // Cap the staging readback to reasonable WGC surfaces, regardless of desktop configuration.
    if w == 0 || h == 0 || w > 8192 || h > 8192 || u64::from(w) * u64::from(h) > 33_177_600 {
        return Err(PlatformError::InvalidFrame);
    }
    let mut buffer = frame.buffer().map_err(os)?;
    let pitch = buffer.row_pitch() as usize;
    super::scale_bgra(buffer.as_raw_buffer(), w, h, pitch, quality)
}
pub struct NativeCapture {
    control: Option<CaptureControl<Handler, PlatformError>>,
    _selection: BoundSelection, // owns the original WinRT item + Closed subscription
    lifetime: Arc<CaptureLifetime>,
    source: FrameSource,
}
impl NativeCapture {
    pub fn start(
        target: CaptureTarget,
        quality: CaptureQuality,
        source: FrameSource,
    ) -> Result<Self, PlatformError> {
        let id = match target {
            CaptureTarget::Window(id) | CaptureTarget::Monitor(id) => id,
        };
        let selection = {
            let mut store = TARGETS.lock().map_err(|_| PlatformError::InvalidTarget)?;
            let selection = store.remove(&id).ok_or(PlatformError::InvalidTarget)?;
            store.clear();
            selection
        };
        if !selection.available() {
            return Err(PlatformError::InvalidTarget);
        }
        // A selected window never turns into a monitor or wider capture on an old Windows host.
        // Query the actual WinRT contract; version numbers are not a production capability check.
        if matches!(target, CaptureTarget::Window(_)) {
            target.require_window_scope(
                GraphicsCaptureApi::is_secondary_windows_supported().unwrap_or(false),
            )?;
        }
        let secondary = match (target, selection.detail) {
            (CaptureTarget::Window(_), Detail::Window(_)) => SecondaryWindowSettings::Exclude,
            (CaptureTarget::Monitor(_), Detail::Monitor(_)) => SecondaryWindowSettings::Default,
            _ => return Err(PlatformError::InvalidTarget),
        };
        // Win11 (24H2+) can pace acquisition before the expensive texture readback.
        // Older systems retain the default capture cadence and coalesce the newest
        // frame in FrameSource. Do not retry an invalid target with a wider source.
        let interval =
            if GraphicsCaptureApi::is_minimum_update_interval_supported().unwrap_or(false) {
                MinimumUpdateIntervalSettings::Custom(Duration::from_secs_f64(
                    1.0 / f64::from(quality.dimensions().2),
                ))
            } else {
                MinimumUpdateIntervalSettings::Default
            };
        let lifetime = Arc::new(CaptureLifetime {
            closed: selection.closed.clone(),
            window: selection.owner.map(SelectedWindow::bind).transpose()?,
        });
        let control = Handler::start_free_threaded(Settings::new(
            selection.input(),
            CursorCaptureSettings::Default,
            DrawBorderSettings::Default,
            secondary,
            interval,
            DirtyRegionSettings::Default,
            ColorFormat::Bgra8,
            (source.clone(), quality, lifetime.clone()),
        ))
        .map_err(os)?;
        if !lifetime.alive() {
            source.close(CaptureStatus::Ended);
            let _ = control.stop();
            return Err(PlatformError::InvalidTarget);
        }
        Ok(Self {
            control: Some(control),
            _selection: selection,
            lifetime,
            source,
        })
    }
    pub fn ended(&self) -> bool {
        if !self.lifetime.alive() {
            self.source.close(CaptureStatus::Ended);
            return true;
        }
        self.control.as_ref().is_none_or(|c| c.is_finished())
    }
    pub fn stop(&mut self) {
        if let Some(c) = self.control.take() {
            let _ = c.stop();
        }
    }
}
pub fn key_down(key: u16) -> Result<bool, PlatformError> {
    if !(1..=254).contains(&key) {
        return Err(PlatformError::InvalidTarget);
    }
    // SAFETY: a single documented virtual-key query, no hook/injection.
    let down = unsafe {
        windows_sys::Win32::UI::Input::KeyboardAndMouse::GetAsyncKeyState(i32::from(key))
    };
    Ok(down < 0)
}

/// Private, windowed-desktop overlay. Create and destroy on a thread with a Win32
/// message pump (normally the app UI thread). Never injects into a target app.
pub struct OverlayWindow {
    hwnd: windows_sys::Win32::Foundation::HWND,
    _thread: std::marker::PhantomData<std::rc::Rc<()>>,
}
impl OverlayWindow {
    pub fn new(x: i32, y: i32, status: OverlayStatus) -> Result<Self, PlatformError> {
        Self::new_localized(x, y, status, OverlayLanguage::English)
    }
    pub fn new_localized(
        x: i32,
        y: i32,
        status: OverlayStatus,
        language: OverlayLanguage,
    ) -> Result<Self, PlatformError> {
        use windows_sys::Win32::UI::WindowsAndMessaging::*;
        let class: Vec<u16> = "STATIC\0".encode_utf16().collect();
        let title = status.wide_label(language);
        // SAFETY: class/title are terminated, valid until the call returns; only
        // creates an independent native window owned by the calling thread.
        let hwnd = unsafe {
            CreateWindowExW(
                WS_EX_LAYERED
                    | WS_EX_TRANSPARENT
                    | WS_EX_NOACTIVATE
                    | WS_EX_TOOLWINDOW
                    | WS_EX_TOPMOST,
                class.as_ptr(),
                title.as_ptr(),
                WS_POPUP | 1,
                x,
                y,
                220,
                32,
                std::ptr::null_mut(),
                std::ptr::null_mut(),
                std::ptr::null_mut(),
                std::ptr::null(),
            )
        };
        if hwnd.is_null() {
            return Err(os(std::io::Error::last_os_error()));
        }
        let own = Self {
            hwnd,
            _thread: std::marker::PhantomData,
        };
        // SAFETY: own is a live HWND on this thread. Layered+transparent passes
        // mouse input through; never take foreground focus.
        if unsafe { SetLayeredWindowAttributes(hwnd, 0, 220, LWA_ALPHA) } == 0
            || unsafe {
                SetWindowPos(
                    hwnd,
                    HWND_TOPMOST,
                    x,
                    y,
                    220,
                    32,
                    SWP_SHOWWINDOW | SWP_NOACTIVATE,
                )
            } == 0
        {
            return Err(os(std::io::Error::last_os_error()));
        }
        Ok(own)
    }
    pub fn set_status(&self, status: OverlayStatus) -> Result<(), PlatformError> {
        self.set_status_localized(status, OverlayLanguage::English)
    }
    pub fn set_status_localized(
        &self,
        status: OverlayStatus,
        language: OverlayLanguage,
    ) -> Result<(), PlatformError> {
        let title = status.wide_label(language);
        // SAFETY: self owns HWND, text is terminated and borrowed for the call.
        if unsafe {
            windows_sys::Win32::UI::WindowsAndMessaging::SetWindowTextW(self.hwnd, title.as_ptr())
        } == 0
        {
            Err(os(std::io::Error::last_os_error()))
        } else {
            Ok(())
        }
    }
}
impl Drop for OverlayWindow {
    fn drop(&mut self) {
        // SAFETY: not Send/Sync, owns HWND and drops on its creation thread.
        unsafe { windows_sys::Win32::UI::WindowsAndMessaging::DestroyWindow(self.hwnd) };
    }
}

#[cfg(test)]
mod owned_hud_tests {
    use super::*;
    use crate::call_cues::CallState;
    use windows_sys::Win32::System::Threading::{GetCurrentProcessId, GetCurrentThreadId};
    use windows_sys::Win32::UI::WindowsAndMessaging::*;

    /// Dedicated hosted Windows only. Touch one HWND created here, never game
    /// windows, keyboard state, microphones, screenshots or a network endpoint.
    #[test]
    #[ignore = "opens a private HWND on an explicitly enabled hosted Windows desktop"]
    fn owned_hwnd_confirms_local_mute_and_deafen_without_activation() {
        assert_eq!(std::env::var("GITHUB_ACTIONS").as_deref(), Ok("true"));
        assert_eq!(
            std::env::var("RELAYHUSH_HOSTED_HUD_CHECK").as_deref(),
            Ok("1")
        );
        let mute = CallState {
            muted: true,
            deafened: false,
        };
        let deaf = CallState {
            muted: true,
            deafened: true,
        };
        let window = OverlayWindow::new_localized(
            12,
            12,
            OverlayStatus::from_receipt(mute, false, false),
            OverlayLanguage::Russian,
        )
        .unwrap();
        let h = window.hwnd;
        let mut pid = 0;
        // SAFETY: this test is on the creator thread with an original live HWND.
        unsafe {
            assert_eq!(GetWindowThreadProcessId(h, &mut pid), GetCurrentThreadId());
            assert_eq!(pid, GetCurrentProcessId());
            assert_ne!(IsWindowVisible(h), 0);
            let required = WS_EX_TOPMOST
                | WS_EX_NOACTIVATE
                | WS_EX_TOOLWINDOW
                | WS_EX_LAYERED
                | WS_EX_TRANSPARENT;
            assert_eq!(GetWindowLongW(h, GWL_EXSTYLE) as u32 & required, required);
            assert_ne!(GetForegroundWindow(), h);
        }
        let text = || {
            let mut buf = [0u16; 128];
            // SAFETY: this positive buffer length is in UTF-16 slots and h is our live HWND.
            let n = unsafe { GetWindowTextW(h, buf.as_mut_ptr(), buf.len() as i32) };
            assert!(n > 0 && (n as usize) < buf.len() - 1);
            String::from_utf16(&buf[..n as usize]).unwrap()
        };
        assert_eq!(text(), "Relayhush | Микрофон выкл.");
        for (call, share, language, expected) in [
            (
                deaf,
                false,
                OverlayLanguage::Russian,
                "Relayhush | Звук выкл.",
            ),
            (
                mute,
                false,
                OverlayLanguage::English,
                "Relayhush | Mic muted",
            ),
            (
                deaf,
                true,
                OverlayLanguage::English,
                "Relayhush | Sharing · sound off",
            ),
        ] {
            window
                .set_status_localized(OverlayStatus::from_receipt(call, false, share), language)
                .unwrap();
            assert_eq!(text(), expected);
            // SAFETY: reading only the numeric active HWND to ensure we did not activate ours.
            assert_ne!(unsafe { GetForegroundWindow() }, h);
        }
        drop(window);
        // SAFETY: IsWindow checks existence without dereferencing a destroyed handle.
        assert_eq!(unsafe { IsWindow(h) }, 0);
        println!(
            "WINDOWS_OWNED_HUD_MIC_ONLY_DEAFEN_AND_SHARING_DISTINCT_NO_ACTIVATION no_game_or_device_claim"
        );
    }
}
