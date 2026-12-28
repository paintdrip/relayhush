//! Test-owned, separate Win32 process. Only GDI colors and a private stdin command pipe.
#[cfg(not(windows))]
fn main() {
    panic!("Windows-only fixture");
}

#[cfg(windows)]
fn main() {
    native::run();
}

#[cfg(windows)]
mod native {
    use relayhush_wgc_native_sink_lab::{HEIGHT, PHASE_A, PHASE_B, WIDTH};
    use std::{
        io::{self, BufRead},
        ptr::{null, null_mut},
        sync::{
            atomic::{AtomicBool, Ordering},
            mpsc,
        },
        time::Duration,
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
        // SAFETY: this callback only touches its own HWND and WM_PAINT handles.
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
                        let (midx, midy) = (rect.right / 2, rect.bottom / 2);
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
    impl Drop for Fixture {
        fn drop(&mut self) {
            // SAFETY: fixture is owned by this UI thread.
            unsafe { DestroyWindow(self.0) };
        }
    }

    impl Fixture {
        fn open(class: &[u16], title: &str, x: i32, y: i32) -> Self {
            let title = wide(title);
            // SAFETY: this thread registered class and owns the created HWND.
            unsafe {
                let hwnd = CreateWindowExW(
                    WS_EX_APPWINDOW,
                    class.as_ptr(),
                    title.as_ptr(),
                    WS_POPUP | WS_VISIBLE,
                    x,
                    y,
                    WIDTH as i32,
                    HEIGHT as i32,
                    null_mut(),
                    null_mut(),
                    GetModuleHandleW(null()),
                    null(),
                );
                assert!(!hwnd.is_null(), "fixture HWND creation");
                let fixture = Fixture(hwnd);
                ShowWindow(hwnd, SW_SHOWNORMAL);
                UpdateWindow(hwnd);
                let mut r: RECT = std::mem::zeroed();
                assert_ne!(GetWindowRect(hwnd, &mut r), 0);
                assert_eq!(
                    (r.right - r.left, r.bottom - r.top),
                    (WIDTH as i32, HEIGHT as i32)
                );
                fixture
            }
        }
        fn repaint(&self) {
            // SAFETY: only repaint this own live HWND on its owner thread.
            unsafe {
                assert_ne!(InvalidateRect(self.0, null(), 0), 0);
                assert_ne!(UpdateWindow(self.0), 0);
            }
        }
    }

    pub fn run() {
        assert_eq!(
            std::env::var("RELAYHUSH_WGC_OWN_WINDOW").as_deref(),
            Ok("1")
        );
        let title = std::env::args().nth(1).expect("fixture title");
        assert!(title.starts_with("Relayhush WGC Sink LAB ") && title.len() < 160);
        let class = wide("RelayhushNativeSinkFixture");
        // SAFETY: class specifies the static fixture window procedure.
        unsafe {
            SetProcessDPIAware();
            let wc = WNDCLASSW {
                lpfnWndProc: Some(window_proc),
                hInstance: GetModuleHandleW(null()),
                lpszClassName: class.as_ptr(),
                ..std::mem::zeroed()
            };
            assert_ne!(RegisterClassW(&wc), 0, "fixture class registration");
        }
        let mut primary = Some(Fixture::open(&class, &title, 40, 40));
        let _other = Fixture::open(&class, &format!("{title} Other"), 40, 380);
        let (tx, rx) = mpsc::channel::<String>();
        std::thread::spawn(move || {
            for line in io::stdin().lock().lines().map_while(Result::ok) {
                if tx.send(line).is_err() {
                    return;
                }
            }
        });
        loop {
            let msg = rx.try_recv();
            match msg {
                Ok(command) if command == "phase-b" => {
                    assert!(
                        !SECOND_PHASE.swap(true, Ordering::AcqRel),
                        "one B repaint only"
                    );
                    primary.as_ref().expect("own source alive").repaint();
                }
                Ok(command) if command == "close-source" => {
                    drop(primary.take().expect("own primary still alive"));
                    // The distinct other HWND and this process remain alive.
                }
                Ok(command) if command == "close" => break,
                Ok(_) => panic!("unexpected fixture command"),
                Err(mpsc::TryRecvError::Disconnected) => break,
                Err(mpsc::TryRecvError::Empty) => {}
            }
            // SAFETY: process messages on the fixture's owner thread.
            unsafe {
                let mut msg: MSG = std::mem::zeroed();
                while PeekMessageW(&mut msg, null_mut(), 0, 0, PM_REMOVE) != 0 {
                    TranslateMessage(&msg);
                    DispatchMessageW(&msg);
                }
            }
            std::thread::sleep(Duration::from_millis(8));
        }
    }
}
