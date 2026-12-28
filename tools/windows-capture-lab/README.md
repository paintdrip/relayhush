# Windows own-window WGC acceptance lab

This intentionally isolated lab uses Relayhush's production `list_targets` and
`CaptureSession::start` / `latest_frame` API. It does not construct an alternative
WinRT capture implementation, inject pixels into FrameSource, transmit video, or
save captured frames. The only capture subject is a uniquely named plain Win32
window created by this integration test in the same process, never an operator's
existing applications or monitor. The production OS capture border and excluded
secondary windows settings remain unmodified. It fails closed if the exact
fixture isn't available or its name is ambiguous.

## Requirements

A Windows 11 standard user graphical desktop, SDR/100% scaling recommended,
or ephemeral GitHub-hosted Windows 2025. MSVC Rust 1.101, matching repository
toolchain. The existing production adapter requires the operating system to
support exclusion of secondary windows; unsupported systems are not silently
downgraded. If hosted Windows cannot instantiate a real interactive WGC/D3D
session, the lab reports the stage and the actual OS failure or bounded timeout.
Do not reroute to a screenshot API, change OS consent or capture desktop.

## Reproduce (operator opt-in)

Run only on this lab branch, in an interactive Windows terminal:
```powershell
cargo test -p relayhush-platform --locked
$env:RELAYHUSH_WGC_OWN_WINDOW = '1'
try {
    cargo test -p relayhush-platform --locked --test own_window_wgc native_wgc_selected_window_pixels_and_closed -- --ignored --nocapture --test-threads=1
} finally {
    Remove-Item Env:RELAYHUSH_WGC_OWN_WINDOW
}
```
This opens two temporary fixture windows sequentially and automatically closes
them. No personal content is needed. The test only approves its own uniquely
named Window (not Monitor). Keep the fixture visible until the test exits.
The normal platform suite runs only the pure verifier self-tests, not WGC.

## Evidence required

- The own 512×320 SDR fixture is enumerated by the production targets API.
  Unapproved capture is refused.
- Actual WGC BGRA readback dimensions match the fixture geometry within four
  pixels. Each of four quadrant patches (22 of 25 interior sampled pixels
  each) matches its expected RGB colors with per-channel tolerance 35.
- The fixture changes all four GDI-filled colors, and a second acquired frame
  must match every changed patch. Neither blank frames nor stale phase A
  frames can pass phase B.
- Destroy the original window and immediately create another with the same
  title. WGC must report Ended within five seconds and produce no further
  frames for one second, including any from the replacement. Explicit stop
  must also leave no readable frame.
- Only counts, geometry, bounded observations and failures go to console;
  this lab produces no captured-image files or binary artifacts.

A green run is evidence of **actual production window readback and closure on
that one Windows environment only**. It is not proof of physical hardware,
monitor capture, remote decoded frames, end-to-end App GUI preview, consent
denial by the OS, HDR, resize, minimize, protected sources, WAN, game capture,
or physical user devices. Normal unit tests cannot satisfy these gates.

## Sources

- [Microsoft WGC](https://learn.microsoft.com/en-us/windows/apps/develop/media-authoring-processing/screen-capture).
- [Win32 CreateForWindow](https://learn.microsoft.com/windows/win32/api/windows.graphics.capture.interop/nf-windows-graphics-capture-interop-igraphicscaptureiteminterop-createforwindow).
- [GraphicsCaptureItem.Closed](https://learn.microsoft.com/en-us/uwp/api/windows.graphics.capture.graphicscaptureitem.closed?view=winrt-26100).
- [Win32 BeginPaint](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-beginpaint).
- [Win32 geometry](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-getwindowrect).
- [Pinned windows-capture 2.0.1](https://docs.rs/windows-capture/2.0.1/windows_capture/).
- [Production platform adapter](../../crates/platform/README.md).
