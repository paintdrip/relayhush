//! Actual WGC window → production bounded delivery policy/geometry → raw native
//! WebRTC local track sink. No Room, PeerConnection, encoder, decoder or network.
#![cfg(windows)]

use futures_util::StreamExt;
use livekit::{
    prelude::*,
    webrtc::{
        native::yuv_helper::{argb_to_i420, i420_to_argb},
        video_frame::{I420Buffer, VideoFrame, VideoRotation},
        video_source::{RtcVideoSource, VideoResolution, native::NativeVideoSource},
        video_stream::native::{NativeVideoStream, NativeVideoStreamOptions},
    },
};
use relayhush_media::{LatestScreenFrame, MediaError, ScreenGeometry};
use relayhush_platform::{
    CaptureQuality, CaptureSession, CaptureStatus, CaptureTarget, Frame, list_targets,
};
use relayhush_wgc_native_sink_lab::{HEIGHT, PHASE_A, PHASE_B, WIDTH, matches_pattern};
use std::{
    io::Write,
    process::{Child, ChildStdin, Command, Stdio},
    time::{Duration, Instant, SystemTime, UNIX_EPOCH},
};
use tokio::time::{sleep, timeout};
use windows_sys::Win32::{
    Foundation::FILETIME,
    System::{
        ProcessStatus::{K32GetProcessMemoryInfo, PROCESS_MEMORY_COUNTERS_EX},
        Threading::{GetCurrentProcess, GetProcessTimes},
    },
    UI::WindowsAndMessaging::{FindWindowW, GetWindowThreadProcessId, IsWindowVisible},
};

struct Fixture {
    child: Child,
    input: ChildStdin,
}
impl Fixture {
    fn start(title: &str) -> Self {
        let mut child = Command::new(env!("CARGO_BIN_EXE_wgc-fixture"))
            .arg(title)
            .stdin(Stdio::piped())
            .stdout(Stdio::null())
            .stderr(Stdio::null())
            .spawn()
            .expect("start own Win32 fixture");
        let input = child.stdin.take().expect("private fixture command pipe");
        Self { child, input }
    }
    fn wait_own_window(&mut self, title: &str) {
        let title: Vec<u16> = title.encode_utf16().chain([0]).collect();
        let deadline = Instant::now() + Duration::from_secs(8);
        loop {
            assert!(
                self.child.try_wait().unwrap().is_none(),
                "fixture process exited"
            );
            // SAFETY: NUL-terminated title; read only HWND identity/visibility.
            let hwnd = unsafe { FindWindowW(std::ptr::null(), title.as_ptr()) };
            if !hwnd.is_null() {
                let mut pid = 0;
                unsafe {
                    GetWindowThreadProcessId(hwnd, &mut pid);
                }
                assert_eq!(
                    pid,
                    self.child.id(),
                    "unexpected fixture title owner; refusing capture"
                );
                if unsafe { IsWindowVisible(hwnd) } != 0 {
                    return;
                }
            }
            assert!(Instant::now() < deadline, "own fixture not visible");
            std::thread::sleep(Duration::from_millis(12));
        }
    }
    fn wait_gone(title: &str) {
        let title: Vec<u16> = title.encode_utf16().chain([0]).collect();
        let deadline = Instant::now() + Duration::from_secs(2);
        loop {
            // SAFETY: NUL terminated title, read-only exact HWND lookup.
            if unsafe { FindWindowW(std::ptr::null(), title.as_ptr()) }.is_null() {
                return;
            }
            assert!(
                Instant::now() < deadline,
                "closed fixture HWND still present"
            );
            std::thread::sleep(Duration::from_millis(12));
        }
    }
    fn command(&mut self, command: &str) {
        writeln!(self.input, "{command}").expect("fixture command");
        self.input.flush().expect("fixture pipe flush");
    }
    fn close(&mut self) {
        self.command("close");
        let deadline = Instant::now() + Duration::from_secs(3);
        loop {
            if let Some(status) = self.child.try_wait().expect("fixture status") {
                assert!(status.success(), "own fixture exit");
                return;
            }
            assert!(Instant::now() < deadline, "own fixture close timeout");
            std::thread::sleep(Duration::from_millis(10));
        }
    }
}
impl Drop for Fixture {
    fn drop(&mut self) {
        let _ = self.child.kill();
        let _ = self.child.wait();
    }
}

fn selected(title: &str, fixture: &mut Fixture) -> CaptureTarget {
    let deadline = Instant::now() + Duration::from_secs(8);
    loop {
        assert!(
            fixture.child.try_wait().unwrap().is_none(),
            "own source exited"
        );
        let list = list_targets().expect("production capture target enumeration");
        let matching: Vec<_> = list
            .into_iter()
            .filter(|t| t.name == title && matches!(t.target, CaptureTarget::Window(_)))
            .collect();
        assert!(
            matching.len() <= 1,
            "ambiguous exact fixture; refusing capture"
        );
        if let Some(target) = matching.first() {
            return target.target;
        }
        assert!(
            Instant::now() < deadline,
            "own fixture absent from WGC target list"
        );
        std::thread::sleep(Duration::from_millis(12));
    }
}

// Report ONLY own harness process cumulative memory/CPU counters.
fn own_sample(phase: &str) {
    // SAFETY: pseudo-handle refers to this process; all output structs are valid.
    unsafe {
        let handle = GetCurrentProcess();
        let mut memory: PROCESS_MEMORY_COUNTERS_EX = std::mem::zeroed();
        memory.cb = std::mem::size_of::<PROCESS_MEMORY_COUNTERS_EX>() as u32;
        let mut creation: FILETIME = std::mem::zeroed();
        let mut exit: FILETIME = std::mem::zeroed();
        let mut kernel: FILETIME = std::mem::zeroed();
        let mut user: FILETIME = std::mem::zeroed();
        assert_ne!(
            K32GetProcessMemoryInfo(handle, (&raw mut memory).cast(), memory.cb),
            0
        );
        assert_ne!(
            GetProcessTimes(handle, &mut creation, &mut exit, &mut kernel, &mut user),
            0
        );
        let ticks = |t: FILETIME| (u64::from(t.dwHighDateTime) << 32) | u64::from(t.dwLowDateTime);
        println!(
            "OWN_HARNESS_SAMPLE phase={phase} private_bytes={} working_set_bytes={} cpu_100ns={}",
            memory.PrivateUsage,
            memory.WorkingSetSize,
            ticks(kernel) + ticks(user)
        );
    }
}

fn push_actual_frame(
    source: &NativeVideoSource,
    geometry: ScreenGeometry,
    frame: &Frame,
    start: Instant,
) -> Result<bool, MediaError> {
    assert_eq!(
        (frame.width, frame.height),
        (geometry.width(), geometry.height())
    );
    let stride = frame.width * 4;
    geometry.validate_bgra(stride, frame.bgra.len())?;
    // Same conversion as production VoiceSession::push_screen_bgra; local
    // unpublished native source only. No invented compressed/decoded result.
    let mut buffer = I420Buffer::new(geometry.width(), geometry.height());
    let (sy, su, sv) = buffer.strides();
    let (y, u, v) = buffer.data_mut();
    argb_to_i420(
        &frame.bgra,
        stride,
        y,
        sy,
        u,
        su,
        v,
        sv,
        geometry.width() as i32,
        geometry.height() as i32,
    );
    let mut out = VideoFrame::new(VideoRotation::VideoRotation0, buffer);
    out.timestamp_us = start.elapsed().as_micros().min(i64::MAX as u128) as i64;
    Ok(source.capture_frame(&out))
}

struct Pipeline<'a> {
    capture: &'a CaptureSession,
    source: &'a NativeVideoSource,
    sink: &'a mut NativeVideoStream,
    slot: &'a mut LatestScreenFrame<Frame>,
    geometry: ScreenGeometry,
    start: Instant,
}

impl Pipeline<'_> {
    async fn phase(&mut self, phase: &str, pattern: [[u8; 3]; 4], event: Instant) {
        let deadline = Instant::now() + Duration::from_secs(10);
        let mut capture_ms = None;
        let mut source_sent = 0;
        let mut capture_count = 0;
        let mut sink_count = 0;
        let cadence = Duration::from_secs_f64(1.0 / f64::from(self.geometry.fps()));
        while Instant::now() < deadline {
            assert_eq!(
                self.capture.status(),
                CaptureStatus::Running,
                "WGC ended early"
            );
            if let Some(frame) = self.capture.latest_frame() {
                capture_count += 1;
                self.geometry
                    .validate_bgra(frame.width * 4, frame.bgra.len())
                    .unwrap();
                assert_eq!(
                    (frame.width, frame.height),
                    (WIDTH, HEIGHT),
                    "native WGC geometry"
                );
                if matches_pattern(frame.width, frame.height, &frame.bgra, pattern)
                    && capture_ms.is_none()
                {
                    capture_ms = Some(event.elapsed().as_millis());
                }
                // Every pushed frame is actual production WGC output. No pattern
                // bytes ever enter the native source from the oracle or fixture pipe.
                self.slot.replace(frame);
            }
            if self
                .slot
                .deliver(Instant::now(), cadence, |f| {
                    push_actual_frame(self.source, self.geometry, f, self.start)
                })
                .unwrap()
            {
                source_sent += 1;
            }
            if let Ok(Some(frame)) = timeout(Duration::from_millis(35), self.sink.next()).await {
                sink_count += 1;
                let width = frame.buffer.width();
                let height = frame.buffer.height();
                assert_eq!(
                    (width, height),
                    (WIDTH, HEIGHT),
                    "actual local track geometry"
                );
                let buffer = frame
                    .buffer
                    .as_i420()
                    .expect("actual local I420 sink buffer");
                let (sy, su, sv) = buffer.strides();
                let (y, u, v) = buffer.data();
                let mut bgra = vec![0; (width * height * 4) as usize];
                i420_to_argb(
                    y,
                    sy,
                    u,
                    su,
                    v,
                    sv,
                    &mut bgra,
                    width * 4,
                    width as i32,
                    height as i32,
                );
                if matches_pattern(width, height, &bgra, pattern) {
                    let capture_ms = capture_ms.expect("sink match must follow matching real WGC");
                    assert!(source_sent > 0, "no actual source delivery");
                    println!(
                        "WGC_NATIVE_LOCAL_PHASE_{phase}_PASS dimensions={width}x{height} raw_match_ms={capture_ms} sink_match_ms={} wgc_frames={capture_count} native_pushes={source_sent} sink_frames={sink_count} quadrant_patches=4",
                        event.elapsed().as_millis()
                    );
                    return;
                }
            }
            sleep(Duration::from_millis(4)).await;
        }
        panic!(
            "no actual local sink pattern for phase {phase}; raw={capture_count} pushed={source_sent} sink={sink_count}"
        );
    }
}

#[tokio::test(flavor = "current_thread")]
#[ignore = "explicit opt-in own window capture; no network or device/audio access"]
async fn wgc_real_window_through_native_local_sink() {
    run_lifecycle(false).await;
}

#[tokio::test(flavor = "current_thread")]
#[ignore = "explicit opt-in own window capture, owner process stays alive"]
async fn wgc_real_window_closes_while_owner_alive() {
    run_lifecycle(true).await;
}

async fn run_lifecycle(keep_owner: bool) {
    assert_eq!(
        std::env::var("RELAYHUSH_WGC_OWN_WINDOW").as_deref(),
        Ok("1")
    );
    let title = format!(
        "Relayhush WGC Sink LAB {}-{}",
        std::process::id(),
        SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .unwrap()
            .as_nanos()
    );
    let case = if keep_owner {
        "owner_alive"
    } else {
        "process_exit"
    };
    println!("WGC_NATIVE_LOCAL_CASE {case}");
    own_sample("before_fixture");
    let mut fixture = Fixture::start(&title);
    fixture.wait_own_window(&title);
    let other_title = format!("{title} Other");
    fixture.wait_own_window(&other_title);
    let target = selected(&title, &mut fixture);
    assert!(matches!(
        CaptureSession::start(target, false, CaptureQuality::P480_15),
        Err(relayhush_platform::PlatformError::NotApproved)
    ));
    let capture_start = Instant::now();
    let mut capture = CaptureSession::start(target, true, CaptureQuality::P480_15)
        .expect("production WGC session");
    let geometry = ScreenGeometry::new(WIDTH, HEIGHT, 15).unwrap();
    let source = NativeVideoSource::new(
        VideoResolution {
            width: WIDTH,
            height: HEIGHT,
        },
        true,
    );
    let track = LocalVideoTrack::create_video_track(
        "own-window-local-sink-only",
        RtcVideoSource::Native(source.clone()),
    );
    let mut sink = NativeVideoStream::with_options(
        track.rtc_track(),
        NativeVideoStreamOptions {
            queue_size_frames: Some(1),
        },
    );
    let mut slot = LatestScreenFrame::default();
    {
        let mut pipeline = Pipeline {
            capture: &capture,
            source: &source,
            sink: &mut sink,
            slot: &mut slot,
            geometry,
            start: capture_start,
        };
        pipeline.phase("A", PHASE_A, capture_start).await;
        own_sample("phase_a");
        let changed = Instant::now();
        fixture.command("phase-b"); // exactly one repaint, no rescue redraws
        pipeline.phase("B", PHASE_B, changed).await;
        own_sample("phase_b");
    }
    // Stop input via actual source close, not replacement pixels or fake Frame.
    let closed = Instant::now();
    if keep_owner {
        fixture.command("close-source");
        Fixture::wait_gone(&title);
        fixture.wait_own_window(&other_title);
        assert!(
            fixture.child.try_wait().unwrap().is_none(),
            "fixture process must remain alive"
        );
        println!("WGC_NATIVE_LOCAL_PRIMARY_GONE_OWNER_ALIVE_OTHER_WINDOW_VISIBLE");
    } else {
        fixture.close();
        Fixture::wait_gone(&title);
        println!("WGC_NATIVE_LOCAL_FIXTURE_GONE_AND_EXITED");
    }
    let deadline = Instant::now() + Duration::from_secs(5);
    while capture.status() == CaptureStatus::Running && Instant::now() < deadline {
        sleep(Duration::from_millis(8)).await;
    }
    let observed = capture.status();
    println!(
        "WGC_NATIVE_LOCAL_SOURCE_CLOSURE_OBSERVED status={observed:?} ms={}",
        closed.elapsed().as_millis()
    );
    if observed == CaptureStatus::Ended {
        println!(
            "WGC_NATIVE_LOCAL_SOURCE_ENDED ms={}",
            closed.elapsed().as_millis()
        );
    }
    slot.clear();
    sink.close();
    assert!(!slot.has_pending());
    assert!(
        timeout(Duration::from_secs(1), sink.next())
            .await
            .unwrap()
            .is_none(),
        "closed local sink clears queue"
    );
    if observed != CaptureStatus::Ended {
        capture.stop();
        println!(
            "WGC_NATIVE_LOCAL_EXPLICIT_STOP status={:?}",
            capture.status()
        );
        assert!(capture.latest_frame().is_none());
        assert!(!slot.has_pending());
        own_sample("after_explicit_stop");
        panic!("automatic WGC source closure failed after actual HWND disappeared: {observed:?}");
    }
    let mut replacement = if keep_owner {
        None
    } else {
        let mut replacement = Fixture::start(&title);
        replacement.wait_own_window(&title);
        Some(replacement)
    };
    let quiet = Instant::now() + Duration::from_millis(700);
    while Instant::now() < quiet {
        assert_eq!(capture.status(), CaptureStatus::Ended);
        assert!(
            capture.latest_frame().is_none(),
            "no old or replacement pixels"
        );
        sleep(Duration::from_millis(8)).await;
    }
    capture.stop();
    if let Some(replacement) = replacement.as_mut() {
        replacement.close();
    }
    if keep_owner {
        fixture.wait_own_window(&other_title);
        fixture.close();
    }
    own_sample("after_close");
    println!(
        "WGC_NATIVE_LOCAL_SINK_PASS case={case} (actual separate HWND fixture, raw same-process native sink; no codec, publish, network or remote proof)"
    );
}
