//! Opt-in hosted Windows acceptance using only two test-owned HWNDs.
//! No hooks, external windows, real key recording, gameplay, or hardware/media claims.
#[cfg(windows)]
mod native {
    use relayhush_desktop::{
        HotkeyAction, HotkeyBindings, HotkeyChord, HotkeyPoller, hotkey_commands,
    };
    use std::{
        ffi::c_void,
        ptr::{null, null_mut},
        sync::{
            Arc, Mutex,
            atomic::{AtomicBool, Ordering},
            mpsc,
        },
        time::{Duration, Instant},
    };
    type Hwnd = *mut c_void;
    #[repr(C)]
    #[derive(Copy, Clone)]
    struct KeyInput {
        vk: u16,
        scan: u16,
        flags: u32,
        time: u32,
        extra: usize,
    }
    #[repr(C)]
    #[derive(Copy, Clone)]
    struct MouseInput {
        dx: i32,
        dy: i32,
        data: u32,
        flags: u32,
        time: u32,
        extra: usize,
    }
    #[repr(C)]
    union InputPayload {
        key: KeyInput,
        mouse: MouseInput,
    }
    #[repr(C)]
    struct Input {
        kind: u32,
        payload: InputPayload,
    }
    #[repr(C)]
    struct Message {
        hwnd: Hwnd,
        message: u32,
        wparam: usize,
        lparam: isize,
        time: u32,
        x: i32,
        y: i32,
        private: u32,
    }
    #[link(name = "user32")]
    unsafe extern "system" {
        fn CreateWindowExW(
            ex: u32,
            class: *const u16,
            title: *const u16,
            style: u32,
            x: i32,
            y: i32,
            width: i32,
            height: i32,
            parent: Hwnd,
            menu: Hwnd,
            instance: Hwnd,
            param: *const c_void,
        ) -> Hwnd;
        fn DestroyWindow(hwnd: Hwnd) -> i32;
        fn ShowWindow(hwnd: Hwnd, command: i32) -> i32;
        fn SetForegroundWindow(hwnd: Hwnd) -> i32;
        fn SetActiveWindow(hwnd: Hwnd) -> Hwnd;
        fn SetFocus(hwnd: Hwnd) -> Hwnd;
        fn GetForegroundWindow() -> Hwnd;
        fn GetWindowThreadProcessId(hwnd: Hwnd, pid: *mut u32) -> u32;
        fn SendInput(count: u32, inputs: *const Input, size: i32) -> u32;
        fn PeekMessageW(msg: *mut Message, hwnd: Hwnd, min: u32, max: u32, remove: u32) -> i32;
        fn TranslateMessage(msg: *const Message) -> i32;
        fn DispatchMessageW(msg: *const Message) -> isize;
    }
    fn wide(s: &str) -> Vec<u16> {
        s.encode_utf16().chain([0]).collect()
    }
    struct Window(Hwnd, std::cell::RefCell<Vec<u16>>);
    impl Window {
        fn new(title: &str, x: i32) -> Self {
            let class = wide("STATIC");
            let title = wide(title);
            // SAFETY: built-in STATIC class and two exclusively test-owned HWNDs.
            let hwnd = unsafe {
                CreateWindowExW(
                    0,
                    class.as_ptr(),
                    title.as_ptr(),
                    0x00cf0000 | 0x10000000,
                    x,
                    100,
                    300,
                    150,
                    null_mut(),
                    null_mut(),
                    null_mut(),
                    null(),
                )
            };
            assert!(!hwnd.is_null(), "could not create fixture window");
            Self(hwnd, std::cell::RefCell::new(Vec::new()))
        }
        fn focus(&self) {
            // SAFETY: operates only on the owned HWND, no foreign foreground manipulation.
            unsafe {
                ShowWindow(self.0, 5);
                SetActiveWindow(self.0);
                SetForegroundWindow(self.0);
                SetFocus(self.0);
            }
            let deadline = Instant::now() + Duration::from_secs(2);
            while Instant::now() < deadline {
                pump();
                if self.is_foreground() {
                    return;
                }
                std::thread::sleep(Duration::from_millis(20));
            }
            panic!("test-owned foreground window unavailable; no synthetic input sent");
        }
        fn is_foreground(&self) -> bool {
            let mut pid = 0;
            // SAFETY: GetForegroundWindow is only compared to a known owned
            // HWND; do not enumerate or inspect other process windows.
            unsafe {
                GetForegroundWindow() == self.0
                    && GetWindowThreadProcessId(self.0, &mut pid) != 0
                    && pid == std::process::id()
            }
        }
        fn send(&self, keys: &[(u16, bool)]) {
            assert!(self.is_foreground(), "test foreground lost; refusing input");
            let inputs: Vec<Input> = keys
                .iter()
                .map(|(vk, down)| {
                    assert!([0x11, 0x10, b'M' as u16, b'D' as u16, b'N' as u16].contains(vk));
                    Input {
                        kind: 1,
                        payload: InputPayload {
                            key: KeyInput {
                                vk: *vk,
                                scan: 0,
                                flags: if *down { 0 } else { 2 },
                                time: 0,
                                extra: 0,
                            },
                        },
                    }
                })
                .collect();
            // SAFETY: SendInput accepts the documented INPUT layout. Verify
            // exact foreground HWND and process immediately before every call.
            assert!(self.is_foreground(), "test foreground lost; refusing input");
            let count = unsafe {
                SendInput(
                    inputs.len() as u32,
                    inputs.as_ptr(),
                    std::mem::size_of::<Input>() as i32,
                )
            };
            // Track only the known fixture inputs we ourselves sent, never
            // real keyboard data. If a partial send occurs, unwind safely.
            for (vk, down) in keys.iter().take(count as usize) {
                let mut held = self.1.borrow_mut();
                if *down && !held.contains(vk) {
                    held.push(*vk);
                } else if !*down {
                    held.retain(|key| key != vk);
                }
            }
            assert_eq!(count, inputs.len() as u32, "fixture input rejected");
            pump();
            assert!(self.is_foreground(), "test lost foreground");
        }
    }
    impl Drop for Window {
        fn drop(&mut self) {
            // Never send a cleanup release into an unverified foreground
            // window. The fixture desktop is disposable.
            if self.is_foreground() {
                let release: Vec<_> = self
                    .1
                    .borrow()
                    .iter()
                    .map(|key| Input {
                        kind: 1,
                        payload: InputPayload {
                            key: KeyInput {
                                vk: *key,
                                scan: 0,
                                flags: 2,
                                time: 0,
                                extra: 0,
                            },
                        },
                    })
                    .collect();
                if !release.is_empty() && self.is_foreground() {
                    unsafe {
                        SendInput(
                            release.len() as u32,
                            release.as_ptr(),
                            std::mem::size_of::<Input>() as i32,
                        );
                    }
                }
            }
            unsafe {
                DestroyWindow(self.0);
            }
        }
    }
    fn pump() {
        // SAFETY: valid message storage; bounded processing on fixture thread.
        unsafe {
            let mut msg: Message = std::mem::zeroed();
            for _ in 0..100 {
                if PeekMessageW(&mut msg, null_mut(), 0, 0, 1) == 0 {
                    break;
                }
                TranslateMessage(&msg);
                DispatchMessageW(&msg);
            }
        }
    }
    #[derive(Clone, Copy, Debug, PartialEq, Eq)]
    struct CallState {
        muted: bool,
        deafened: bool,
    }
    fn advance(s: &mut CallState, events: [relayhush_desktop::KeySample; 4]) -> bool {
        // Both actual UI routes invoke this exact shared reducer. The fixtures
        // exercise command semantics, not an actual media connection.
        let commands = hotkey_commands(events, false, s.muted, s.deafened);
        if let Some(mute) = commands.microphone {
            s.muted = mute;
        }
        if let Some(deafen) = commands.deafen {
            s.deafened = deafen;
            if deafen {
                s.muted = true;
            }
        }
        commands.microphone.is_some() || commands.deafen.is_some()
    }
    struct Worker(Arc<AtomicBool>, Option<std::thread::JoinHandle<()>>);
    impl Drop for Worker {
        fn drop(&mut self) {
            self.0.store(false, Ordering::Release);
            if let Some(h) = self.1.take() {
                let _ = h.join();
            }
        }
    }
    fn settle() {
        let until = Instant::now() + Duration::from_millis(115);
        while Instant::now() < until {
            pump();
            std::thread::sleep(Duration::from_millis(10));
        }
    }
    fn expect(rx: &mpsc::Receiver<(CallState, CallState)>, muted: bool, deafened: bool) {
        let want = CallState { muted, deafened };
        assert_eq!(
            rx.recv_timeout(Duration::from_secs(2))
                .expect("configured hotkey action not observed"),
            (want, want)
        );
    }
    fn no_action(rx: &mpsc::Receiver<(CallState, CallState)>) {
        settle();
        assert!(rx.try_recv().is_err(), "unexpected/repeated hotkey action");
    }

    #[test]
    #[ignore = "explicit hosted Windows synthetic fixture only"]
    fn native_global_shortcuts_own_windows_background_poll() {
        for (key, value) in [
            ("GITHUB_ACTIONS", "true"),
            ("RUNNER_OS", "Windows"),
            ("RUNNER_ENVIRONMENT", "github-hosted"),
            ("RELAYHUSH_OWN_HOTKEY_TEST", "1"),
        ] {
            assert_eq!(
                std::env::var(key).as_deref(),
                Ok(value),
                "hosted fixture approval required"
            );
        }
        assert_eq!(std::mem::size_of::<Input>(), 40);
        let app = Window::new("Relayhush hotkey fixture app", 100);
        let other = Window::new("Relayhush hotkey fixture foreground", 450);
        other.focus();
        assert_ne!(app.0, other.0);
        // Only known fixture chord keys; fail closed if any are already down.
        for key in [0x11, 0x10, b'M' as u16, b'D' as u16, b'N' as u16] {
            assert_eq!(
                relayhush_platform::key_down(key).ok(),
                Some(false),
                "fixture keys not released"
            );
        }
        let mut keys = HotkeyBindings::default();
        for action in HotkeyAction::ALL {
            keys.assign(action, None).unwrap();
        }
        keys.assign(
            HotkeyAction::Mute,
            Some(HotkeyChord::new(b'M' as u16, true, false, false)),
        )
        .unwrap();
        keys.assign(
            HotkeyAction::Deafen,
            Some(HotkeyChord::new(b'D' as u16, true, true, false)),
        )
        .unwrap();
        let config = Arc::new(Mutex::new((keys, true)));
        let running = Arc::new(AtomicBool::new(true));
        let thread_config = config.clone();
        let thread_running = running.clone();
        let (tx, rx) = mpsc::channel();
        let handle = std::thread::spawn(move || {
            let mut poll = HotkeyPoller::default();
            let mut group = CallState {
                muted: false,
                deafened: false,
            };
            let mut peer = group;
            while thread_running.load(Ordering::Acquire) {
                let (bindings, available) = *thread_config.lock().unwrap();
                // This IS the production background poller with native GetAsyncKeyState.
                let events = poll.sample(bindings, available, |key| {
                    relayhush_platform::key_down(key).ok()
                });
                let g = advance(&mut group, events);
                let p = advance(&mut peer, events);
                if g || p {
                    let _ = tx.send((group, peer));
                }
                std::thread::sleep(Duration::from_millis(20));
            }
        });
        let _worker = Worker(running, Some(handle));
        settle();
        const CTRL: u16 = 0x11;
        const SHIFT: u16 = 0x10;
        const M: u16 = b'M' as u16;
        const D: u16 = b'D' as u16;
        const N: u16 = b'N' as u16;
        other.send(&[(CTRL, true), (M, true)]);
        expect(&rx, true, false);
        no_action(&rx);
        other.send(&[(CTRL, false)]);
        no_action(&rx);
        other.send(&[(CTRL, true)]);
        no_action(&rx);
        other.send(&[(M, false), (CTRL, false)]);
        settle();
        other.send(&[(CTRL, true), (M, true)]);
        expect(&rx, false, false);
        other.send(&[(M, false), (CTRL, false)]);
        settle();
        other.send(&[(CTRL, true), (SHIFT, true), (D, true)]);
        expect(&rx, true, true);
        no_action(&rx);
        other.send(&[(D, false), (SHIFT, false), (CTRL, false)]);
        settle();
        other.send(&[(CTRL, true), (SHIFT, true), (D, true)]);
        expect(&rx, true, false);
        no_action(&rx);
        other.send(&[(D, false), (SHIFT, false), (CTRL, false)]);
        settle();
        {
            let mut g = config.lock().unwrap();
            g.1 = false;
            assert!(
                g.0.assign(
                    HotkeyAction::Mute,
                    Some(HotkeyChord::new(D, false, false, true))
                )
                .is_err()
            );
        }
        settle();
        other.send(&[(CTRL, true), (N, true)]);
        no_action(&rx);
        {
            let mut g = config.lock().unwrap();
            g.0.assign(
                HotkeyAction::Mute,
                Some(HotkeyChord::new(N, true, false, false)),
            )
            .unwrap();
            g.1 = true;
        }
        no_action(&rx);
        other.send(&[(N, false), (CTRL, false)]);
        settle();
        other.send(&[(CTRL, true), (N, true)]);
        expect(&rx, false, false);
        no_action(&rx);
        other.send(&[(N, false), (CTRL, false)]);
        settle();
        assert!(other.is_foreground());
        println!(
            "NATIVE_HOTKEY_OWN_WINDOWS_PASS (native background poll, shared group/direct command policy, single edges, deafen and safe rebind; no physical game)"
        );
    }
}
