# Windows WGC → raw native local track sink

Separate, unpublished QA branch based on `7330e281b57177d9431025888eb61a4da517cc74`.
The actual Windows WGC source is created by a separate Win32 fixture process
whose title is randomized and whose HWND owner PID is verified before
selection. The fixture only paints deterministic GDI quadrant patterns A/B
and accepts a private stdin phase-change/close command. The WGC session is
the real production `CaptureSession`, approved only for that exact own HWND.
No screenshots, monitor capture, fake input pixels, physical media devices,
or public endpoints.

The capture is sent, in one test process, through the real production
`ScreenGeometry::validate_bgra` and `LatestScreenFrame` bounded delivery
slot; exact BGRA→I420 libyuv conversion and actual SDK
`NativeVideoSource.capture_frame`→`LocalVideoTrack`→one-frame
`NativeVideoStream`→I420→BGRA readback. The oracle checks four interior
quadrant patches and exact 512×320 geometry before and after the raw native
track. A single B repaint must reach the sink without a repeat rescue draw.
The fixture is closed, the actual WGC source must report Ended, the pending
slot and explicitly closed local stream are checked empty, and a replacement
own window with the same title must not be captured. No `Room`,
`PeerConnection`, SDP/ICE, codec invocation, screen publication, remote
decoder or media transport: this is **actual raw native local integration**.
The second process is only the generated HWND fixture, not a remote decoder.

Timings are local monotonic stage observations, not end-to-end video latency:
captured pattern match and local sink pattern match after fixture creation /
single repaint. Memory/CPU samples are own harness process only: private
commit, working set and cumulative kernel+user CPU 100 ns ticks. They include
test/runtime/native source, exclude separate fixture process and are not
desktop app footprint, hardware encoding, FPS guarantee, benchmark or
competitor claim. Sampled own-process TCP/UDP endpoints are required empty
during the actual test; no public listening service is ever created.

## Why no same-host Windows SFU or peer transport

The [earlier hosted topology audit 52245107342](https://github.com/paintdrip/relayhush/actions/runs/52245107342)
observed only a default Windows network compartment with a default uplink
route. Unlike the independently proven Linux no-uplink TEST-NET namespace,
ordinary hosted Windows does not provide our verified isolated ICE topology.
The pinned LiveKit 1.14.1 server uses
[mediatransportutil 6af81419a977](https://github.com/livekit/mediatransportutil/blob/6af81419a977/pkg/rtcconfig/webrtc_config.go);
nonzero ICE/TCP port listens with `net.ListenTCP("tcp", &net.TCPAddr{Port:...})`,
i.e. not bound to loopback IP. ICE/UDP can use IP/interface filters and
ICE/TCP can be disabled, but this alone does not isolate native clients.
Pinned [libwebrtc 0.5.2 RtcConfiguration](https://docs.rs/libwebrtc/0.5.2/libwebrtc/peer_connection_factory/struct.RtcConfiguration.html)
does not expose local-interface address binding or loopback-only socket
allocator; production VoiceSession uses default RoomOptions and server ICE
configuration. The default [LiveKit sample](https://github.com/livekit/livekit/blob/v1.14.1/config-sample.yaml)
also documents public STUN defaults. A local signal URL is not sufficient
proof that media sockets/candidates are loopback-only. Do not retry by
exposing listeners, changing Windows firewall/routing/privileges, or using
the user's VM. Linux same-host synthetic SFU and Windows WGC native acquisition
remain independent evidence. This lab intentionally extends them only as
far as an actual WGC-to-raw-native local sink without IP networking.

## Reproduce

Hosted branch-only workflow `.github/workflows/windows-wgc-native-sink.yml`
uses a separate Cargo workspace contained in this tool directory, copies
the production lock, resolves offline and verifies all external package
versions/checksums are an exact subset of that lock. Pinned upstream Windows
SDK archive is SHA-256 verified locally before build; no upload or redistribution.
Pure oracle tests run without capturing. Actual test is ignored by default,
requires explicit `RELAYHUSH_WGC_OWN_WINDOW=1` and an interactive Windows
desktop. The workflow launches the exact Cargo test artifact, not a
stale executable, with a bounded timeout. It prints only fixed color,
geometry, timing and phase labels, not raw pixels. A failure is left as
failure, never a fake remote or encoding proof.

Official platform references:
- [Windows Graphics Capture](https://learn.microsoft.com/en-us/windows/apps/develop/media-authoring-processing/screen-capture),
  [CreateForWindow](https://learn.microsoft.com/windows/win32/api/windows.graphics.capture.interop/nf-windows-graphics-capture-interop-igraphicscaptureiteminterop-createforwindow),
  [GraphicsCaptureItem Closed](https://learn.microsoft.com/en-us/uwp/api/windows.graphics.capture.graphicscaptureitem.closed?view=winrt-26100).
- [GetProcessMemoryInfo](https://learn.microsoft.com/en-us/windows/win32/api/psapi/nf-psapi-getprocessmemoryinfo),
  [GetProcessTimes](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-getprocesstimes).
- [LiveKit native Rust SDK](https://github.com/livekit/rust-sdks),
  [LiveKit local signaling and port scope](https://docs.livekit.io/transport/self-hosting/local/).
