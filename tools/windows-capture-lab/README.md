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
    cargo test -p relayhush-platform --locked --test own_window_wgc native_wgc_ -- --ignored --nocapture --test-threads=1
} finally {
    Remove-Item Env:RELAYHUSH_WGC_OWN_WINDOW
}
```
This opens two temporary fixture windows sequentially per case and automatically closes
them. No personal content is needed. The test only approves its own uniquely
named Window (not Monitor). Keep the fixture visible until the test exits.
The normal platform suite runs only the pure verifier self-tests, not WGC.

## Historical diagnostic

- [52243190820](https://github.com/paintdrip/relayhush/actions/runs/52243190820): actual hosted Windows 26100, interactive session 2. First phase 512×320 and all four color patches passed, immediate second GDI repaint had zero further frames in 10 s. This is a genuine failed fast-case regression, not a graphics-unavailable result.
- [52243465761](https://github.com/paintdrip/relayhush/actions/runs/52243465761): control test waited 250 ms before the one second-phase repaint. Both actual frame patterns passed; closure Ended in 29 ms, no further frames for 1 s with replacement window. This supports the diagnosis that the production per-arrival FPS throttle discards a lone final static update.
- Proposed, NOT implemented in this isolated lab: preserve latest incoming WGC frame in the bounded slot and pace consuming reads instead of discarding arrivals. Early reads would retain the pending frame, closure would clear it atomically, and no source permissions would change. This needs separate production review and CPU measurements.
- Native regression runs both immediate transition at P480_15 and 250 ms control at P720_30, then closure and same-title replacement in both cases. Each phase has one repaint, no repeated rescue redraw.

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

## Candidate production fix: retain the newest change

The producer no longer drops the last WGC event merely because it arrived within the requested frame interval. It replaces the sole bounded frame slot; a consumer that polls early does not consume that slot. Stop/closure still atomically clears it. Where available, [Windows Graphics Capture MinUpdateInterval](https://learn.microsoft.com/en-us/uwp/api/windows.graphics.capture.graphicscapturesession.minupdateinterval) is requested **before texture readback**; it is [an acquisition throttle, not a periodic-image guarantee](https://docs.rs/windows-capture/2.0.1/windows_capture/settings/enum.MinimumUpdateIntervalSettings.html). On older hosts the compositor may drive readbacks faster than delivery; no old-hardware performance claim. No automatic source selection, capture permission changes or display widening. Run the existing independent fast/slow fixture on the new revision.

**Verified on Windows 2025:** [fixed production integration, 12b333c](https://github.com/paintdrip/relayhush/actions/runs/52244345949). Both native cases passed sequentially in one process: phase B at 0 ms / 254 ms, dimensions 512×320 and all four color regions correct both times. Closing source was observed at 46 / 27 ms; no stale/reselected frames. These are isolated window-capture results, not a physical GPU/monitor or an audio-device test.
