//! Opt-in Windows Graphics Capture acceptance using ONLY this test's own window.
//! No screenshots, files, media transmission, desktop capture or fake source.
use relayhush_platform::Frame;

const WIDTH: u32 = 512;
const HEIGHT: u32 = 320;
const PHASE_A: [[u8; 3]; 4] = [[240, 16, 16], [16, 240, 16], [16, 16, 240], [240, 240, 16]];
const PHASE_B: [[u8; 3]; 4] = [
    [16, 240, 240],
    [240, 16, 240],
    [240, 240, 16],
    [16, 16, 240],
];

// RGB expectations are evaluated against actual BGRA bytes. Interior patches
// avoid the cursor, border and quadrant edges; every quadrant must agree.
fn matches_pattern(frame: &Frame, expected_size: (u32, u32), pattern: [[u8; 3]; 4]) -> bool {
    if frame.width.abs_diff(expected_size.0) > 4
        || frame.height.abs_diff(expected_size.1) > 4
        || frame.width < 32
        || frame.height < 32
        || frame.bgra.len() != (frame.width * frame.height * 4) as usize
    {
        return false;
    }
    for (index, rgb) in pattern.iter().enumerate() {
        let cx = frame.width * (1 + 2 * (index as u32 % 2)) / 4;
        let cy = frame.height * (1 + 2 * (index as u32 / 2)) / 4;
        let mut matched = 0;
        for dy in [-8_i32, -4, 0, 4, 8] {
            for dx in [-8_i32, -4, 0, 4, 8] {
                let x = (cx as i32 + dx) as u32;
                let y = (cy as i32 + dy) as u32;
                let offset = ((y * frame.width + x) * 4) as usize;
                let p = &frame.bgra[offset..offset + 3];
                if p[0].abs_diff(rgb[2]) <= 35
                    && p[1].abs_diff(rgb[1]) <= 35
                    && p[2].abs_diff(rgb[0]) <= 35
                {
                    matched += 1;
                }
            }
        }
        if matched < 22 {
            return false;
        }
    }
    true
}

#[test]
fn pixel_oracle_rejects_stale_blank_swapped_and_wrong_geometry() {
    // These are ONLY verifier fixtures, never used as a capture input.
    let mut bytes = vec![0; (WIDTH * HEIGHT * 4) as usize];
    assert!(!matches_pattern(
        &Frame::new(WIDTH, HEIGHT, bytes.clone()).unwrap(),
        (WIDTH, HEIGHT),
        PHASE_A
    ));
    for y in 0..HEIGHT {
        for x in 0..WIDTH {
            let i = (x >= WIDTH / 2) as usize + 2 * (y >= HEIGHT / 2) as usize;
            let [r, g, b] = PHASE_A[i];
            let j = ((y * WIDTH + x) * 4) as usize;
            bytes[j..j + 4].copy_from_slice(&[b, g, r, 255]);
        }
    }
    let frame = Frame::new(WIDTH, HEIGHT, bytes).unwrap();
    assert!(matches_pattern(&frame, (WIDTH, HEIGHT), PHASE_A));
    assert!(!matches_pattern(&frame, (WIDTH, HEIGHT), PHASE_B));
    assert!(!matches_pattern(&frame, (WIDTH + 16, HEIGHT), PHASE_A));
    let mut swapped = frame;
    for pixel in swapped.bgra.as_chunks_mut::<4>().0 {
        pixel.swap(0, 2);
    }
    assert!(!matches_pattern(&swapped, (WIDTH, HEIGHT), PHASE_A));
}

#[cfg(windows)]
mod native {
    use super::*;
    use relayhush_platform::{
        CaptureQuality, CaptureSession, CaptureStatus, CaptureTarget, list_targets,
    };
    use std::{
        ptr::{null, null_mut},
        sync::atomic::{AtomicBool, Ordering},
        time::{Duration, Instant, SystemTime, UNIX_EPOCH},
    };
    use windows_sys::Win32::{
        Foundation::{HWND, LPARAM, LRESULT, RECT, WPARAM},
        Graphics::Gdi::{
            BeginPaint, CreateSolidBrush, DeleteObject, EndPaint, FillRect, InvalidateRect,
            PAINTSTRUCT, UpdateWindow,
        },
        System::LibraryLoader::GetModuleHandleW,
        UI::WindowsAndMessaging::*,
    };

    static SECOND_PHASE: AtomicBool = AtomicBool::new(false);
    fn wide(s: &str) -> Vec<u16> {
        s.encode_utf16().chain([0]).collect()
    }

    unsafe extern "system" fn window_proc(hwnd: HWND, msg: u32, wp: WPARAM, lp: LPARAM) -> LRESULT {
        // SAFETY: this callback runs on the fixture's owner thread and uses
        // live HWND and valid GDI handles scoped to one WM_PAINT.
        unsafe {
            match msg {
                WM_ERASEBKGND => 1,
                WM_PAINT => {
                    let mut ps: PAINTSTRUCT = std::mem::zeroed();
                    let dc = BeginPaint(hwnd, &mut ps);
                    let mut rect: RECT = std::mem::zeroed();
                    if !dc.is_null() && GetClientRect(hwnd, &mut rect) != 0 {
                        let pattern = if SECOND_PHASE.load(Ordering::Acquire) {
                            PHASE_B
                        } else {
                            PHASE_A
                        };
                        let midx = rect.right / 2;
                        let midy = rect.bottom / 2;
                        for (i, [r, g, b]) in pattern.into_iter().enumerate() {
                            let cell = RECT {
                                left: if i % 2 == 0 { 0 } else { midx },
                                right: if i % 2 == 0 { midx } else { rect.right },
                                top: if i < 2 { 0 } else { midy },
                                bottom: if i < 2 { midy } else { rect.bottom },
                            };
                            let brush = CreateSolidBrush(
                                u32::from(r) | (u32::from(g) << 8) | (u32::from(b) << 16),
                            );
                            if !brush.is_null() {
                                FillRect(dc, &cell, brush);
                                DeleteObject(brush);
                            }
                        }
                    }
                    EndPaint(hwnd, &ps);
                    0
                }
                _ => DefWindowProcW(hwnd, msg, wp, lp),
            }
        }
    }

    struct Fixture(HWND);
    impl Fixture {
        fn open(class: &[u16], title: &str) -> Self {
            let title = wide(title);
            // SAFETY: class registered on this thread, and both strings are
            // NUL terminated. This creates only our own plain GDI window.
            unsafe {
                let hwnd = CreateWindowExW(
                    WS_EX_APPWINDOW,
                    class.as_ptr(),
                    title.as_ptr(),
                    WS_POPUP | WS_VISIBLE,
                    40,
                    40,
                    WIDTH as i32,
                    HEIGHT as i32,
                    null_mut(),
                    null_mut(),
                    GetModuleHandleW(null()),
                    null(),
                );
                assert!(
                    !hwnd.is_null(),
                    "fixture create: {}",
                    std::io::Error::last_os_error()
                );
                ShowWindow(hwnd, SW_SHOWNORMAL);
                UpdateWindow(hwnd);
                Self(hwnd)
            }
        }

        fn repaint(&self) {
            // SAFETY: only called for this live fixture on its owner thread.
            unsafe {
                assert_ne!(InvalidateRect(self.0, null(), 0), 0);
                assert_ne!(UpdateWindow(self.0), 0);
            }
        }

        fn size(&self) -> (u32, u32) {
            let mut r: RECT = unsafe { std::mem::zeroed() };
            // SAFETY: output rect is valid; HWND is our live fixture.
            assert_ne!(unsafe { GetWindowRect(self.0, &mut r) }, 0);
            ((r.right - r.left) as u32, (r.bottom - r.top) as u32)
        }
    }
    impl Drop for Fixture {
        fn drop(&mut self) {
            // SAFETY: the fixture is not sent to another thread.
            unsafe { DestroyWindow(self.0) };
        }
    }

    fn pump() {
        // SAFETY: process messages on the fixture creation thread.
        unsafe {
            let mut msg: MSG = std::mem::zeroed();
            while PeekMessageW(&mut msg, null_mut(), 0, 0, PM_REMOVE) != 0 {
                TranslateMessage(&msg);
                DispatchMessageW(&msg);
            }
        }
        std::thread::sleep(Duration::from_millis(8));
    }

    fn selected(title: &str) -> CaptureTarget {
        let until = Instant::now() + Duration::from_secs(8);
        loop {
            pump();
            let matches: Vec<_> = list_targets()
                .unwrap_or_else(|e| panic!("production target enumeration failed: {e}"))
                .into_iter()
                .filter(|t| t.name == title && matches!(t.target, CaptureTarget::Window(_)))
                .collect();
            assert!(
                matches.len() <= 1,
                "ambiguous fixture selection; refusing capture"
            );
            if let Some(t) = matches.first() {
                return t.target;
            }
            assert!(
                Instant::now() < until,
                "fixture absent from production target list; interactive compositor/session may be unavailable"
            );
        }
    }

    fn wait_for_pattern(
        session: &CaptureSession,
        size: (u32, u32),
        pattern: [[u8; 3]; 4],
        phase: &str,
    ) {
        let until = Instant::now() + Duration::from_secs(10);
        let mut count = 0;
        let mut dimensions = None;
        while Instant::now() < until {
            pump();
            assert_eq!(
                session.status(),
                CaptureStatus::Running,
                "capture ended before phase {phase}"
            );
            if let Some(frame) = session.latest_frame() {
                count += 1;
                dimensions = Some((frame.width, frame.height));
                if matches_pattern(&frame, size, pattern) {
                    println!(
                        "WGC_PHASE_{phase}_PASS dimensions={}x{} observed_frames={count} quadrant_patches=4",
                        frame.width, frame.height
                    );
                    return;
                }
            }
        }
        panic!(
            "no actual matching WGC frame for phase {phase}; observed={count}, last geometry={dimensions:?}, expected={size:?}"
        );
    }

    #[test]
    #[ignore = "explicitly opt in to capture the test-owned window on an interactive Windows desktop"]
    fn native_wgc_fast_selected_window_pixels_and_closed() {
        run_lifecycle(Duration::ZERO, CaptureQuality::P480_15, "FAST");
    }

    #[test]
    #[ignore = "explicitly opt in to capture the test-owned window on an interactive Windows desktop"]
    fn native_wgc_slow_selected_window_pixels_and_closed() {
        run_lifecycle(Duration::from_millis(250), CaptureQuality::P720_30, "SLOW");
    }

    fn run_lifecycle(delay: Duration, quality: CaptureQuality, cadence: &str) {
        assert_eq!(
            std::env::var("RELAYHUSH_WGC_OWN_WINDOW").as_deref(),
            Ok("1"),
            "requires explicit fixture-only capture consent"
        );
        SECOND_PHASE.store(false, Ordering::Release);
        println!(
            "WGC_CASE_{cadence} requested_delay_ms={}",
            delay.as_millis()
        );
        let suffix = format!(
            "{}-{}",
            std::process::id(),
            SystemTime::now()
                .duration_since(UNIX_EPOCH)
                .unwrap()
                .as_nanos()
        );
        let title = format!("Relayhush WGC LAB {suffix}");
        let class = wide(&format!("RelayhushFixture{suffix}"));
        // SAFETY: register an ordinary class with a static callback. Calling
        // SetProcessDPIAware is confined to this opt-in integration-test process.
        unsafe {
            SetProcessDPIAware();
            let wc = WNDCLASSW {
                lpfnWndProc: Some(window_proc),
                hInstance: GetModuleHandleW(null()),
                lpszClassName: class.as_ptr(),
                ..std::mem::zeroed()
            };
            assert_ne!(RegisterClassW(&wc), 0);
        }
        let fixture = Fixture::open(&class, &title);
        let size = fixture.size();
        assert_eq!(
            size,
            (WIDTH, HEIGHT),
            "use a standard 100% SDR desktop for this lab"
        );
        println!("WGC_OWN_WINDOW_CREATED dimensions={}x{}", size.0, size.1);
        let target = selected(&title);
        assert!(matches!(
            CaptureSession::start(target, false, quality),
            Err(relayhush_platform::PlatformError::NotApproved)
        ));
        let mut session = CaptureSession::start(target, true, quality)
            .unwrap_or_else(|e| panic!("production WGC startup failed: {e}"));
        println!("WGC_PRODUCTION_SESSION_STARTED");
        wait_for_pattern(&session, size, PHASE_A, "A");
        // The fast case intentionally repaints once immediately; the slow
        // control waits beyond either delivery interval. Do not repaint again
        // to rescue a single lost update: a static final window must converge.
        let phase_a_read = Instant::now();
        let next_phase_at = phase_a_read + delay;
        while Instant::now() < next_phase_at {
            pump();
        }
        SECOND_PHASE.store(true, Ordering::Release);
        fixture.repaint();
        println!(
            "WGC_PHASE_B_FIXTURE_REPAINTED ms_since_a={}",
            phase_a_read.elapsed().as_millis()
        );
        wait_for_pattern(&session, size, PHASE_B, "B");
        // Recreate the same title after destroying the original. The old
        // session must terminate, rather than re-resolve by name or handle.
        let closed_at = Instant::now();
        drop(fixture);
        let replacement = Fixture::open(&class, &title);
        let until = Instant::now() + Duration::from_secs(5);
        while session.status() == CaptureStatus::Running && Instant::now() < until {
            pump();
        }
        assert_eq!(
            session.status(),
            CaptureStatus::Ended,
            "source closure must be Ended"
        );
        println!("WGC_SOURCE_ENDED ms={}", closed_at.elapsed().as_millis());
        let quiet_until = Instant::now() + Duration::from_secs(1);
        while Instant::now() < quiet_until {
            pump();
            assert_eq!(session.status(), CaptureStatus::Ended);
            assert!(
                session.latest_frame().is_none(),
                "stale or replacement pixels leaked"
            );
        }
        session.stop();
        assert!(session.latest_frame().is_none());
        drop(replacement);
        println!("WGC_OWN_WINDOW_ACCEPTANCE_PASS no_stale_frames=true no_reselection=true");
    }
}
