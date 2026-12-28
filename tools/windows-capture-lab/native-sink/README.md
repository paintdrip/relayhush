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

## Actual hosted evidence — 2026-12-28 UTC

**Partial PASS / overall RED.** [Run 52277034244](https://github.com/paintdrip/relayhush/actions/runs/52277034244)
(job 161667714079, commit `0931cf4ef3eefd200990a5befdb2e466b593e1e6`) verified
the exact external lock subset, pure color oracle and real native build.
Two actual WGC quadrants at 512×320 reached the raw bounded native track
sink (A raw/sink 89/89ms, B 84/84ms, one real WGC frame and one native push
per phase), with 34 sampled own-process TCP/UDP endpoint counts zero. Automatic
source closure did not pass.

The follow-up [52278117009](https://github.com/paintdrip/relayhush/actions/runs/52278117009)
(job 161671347751, commit `16c8c49420cc9d56894bf3a04e6b87ed83b69781`)
independently reproduced the actual two-pattern raw native integration:

```text
WGC_NATIVE_LOCAL_PHASE_A_PASS dimensions=512x320 raw_match_ms=107 sink_match_ms=107 wgc_frames=1 native_pushes=1 sink_frames=2 quadrant_patches=4
WGC_NATIVE_LOCAL_PHASE_B_PASS dimensions=512x320 raw_match_ms=82 sink_match_ms=82 wgc_frames=1 native_pushes=1 sink_frames=1 quadrant_patches=4
WGC_NATIVE_LOCAL_FIXTURE_GONE_AND_EXITED
WGC_NATIVE_LOCAL_SOURCE_CLOSURE_OBSERVED status=Running ms=5024
WGC_NATIVE_LOCAL_EXPLICIT_STOP status=Stopped
WGC_NATIVE_SINK_OWN_PROCESS_ENDPOINT_SAMPLES count=28 zero_endpoints_observed=true
```

The child fixture process exited successfully and its exact owned HWND was
verified absent. Production WGC nevertheless stayed Running for 5024 ms.
Explicit stop successfully cleared the frame slot and local sink and returned
Stopped, but the test **deliberately fails** automatic closure acceptance.
This is a distinct cross-process automatic-lifecycle regression from earlier
successful same-process WGC fixture closure. Its underlying cause is not
established; do not infer automatic safety or fix by broadening/rebinding
capture. No replacement source was selected or captured; the full automatic
replacement-window gate remains unverified for this path.

Own harness samples only, cumulative CPU in 100 ns units (not physical
device/app performance):

| Phase | Private commit B | Working set B | Kernel+user CPU 100 ns |
| --- | ---: | ---: | ---: |
| Before fixture | 4,427,776 | 9,986,048 | 312,500 |
| Pattern A | 8,101,888 | 28,979,200 | 625,000 |
| Pattern B | 9,662,464 | 30,310,400 | 781,250 |
| After explicit stop | 7,520,256 | 27,271,168 | 2,656,250 |

Two preparatory runs failed offline resolution: the standalone manifest needed
the production local `from_variants` compatibility patch (52275576918), and
cross-platform metadata required all pinned lock sources before offline
resolution (52276255706). Both fixed only the test workspace/build setup;
external crate versions and checksums remain an exact subset of production.
No source/pixel/raw logs/native artifacts were uploaded.

## Corrected-base re-acceptance

This new isolated QA branch starts from actual remote integration commit
`30367ffe95e264793409ddcbef6c74b60a87be3c` with production source file blob
`92afeb841ae5fb5b197283fb54fc4311c49e2f05` and platform manifest blob
`05ceff66ef30bb6800cf3e16c9ca3ca7422d5c90` exactly matching the owner's
local `c3927984217d240ae5909d1a5758d52e585d71c8` commit. The previous
unfixed RED results remain historical above, not claimed fixed by code
inspection.

Two **independent actual test processes** execute the same raw WGC→native
local sink color/geometry checks, then different closure scenarios:

1. Fixture process exits; primary HWND gone; WGC status must Ended; explicit
   local sink/slot clear; a different own fixture process with same primary
   title is verified visible; old session must not deliver replacement frames.
2. Fixture owns two separate nonoverlapping test windows of different titles.
   Exactly the primary window is destroyed while the original child process
   remains running, with the other window still verified visible under the
   same original PID. WGC status must Ended and the old session must not
   deliver any frames from the remaining own window. No capture is rebound
   to either title or HWND.

Both cases have their own process-level endpoint monitor and resource
observations; both must pass. Failure in the first must not prevent executing
the independent second. No production source additions on this QA branch.


### Actual corrected-base re-acceptance — PASS

[Hosted Windows run 52280225576](https://github.com/paintdrip/relayhush/actions/runs/52280225576),
[job 161678409070](https://github.com/paintdrip/relayhush/actions/runs/52280225576/job/161678409070),
tested QA commit `b902406319977bc98de3455c1ea3e38d096f0261`.
Exact external lock subset, fmt, pure color oracle (1/1), native build,
and both independent actual integration processes (1/1 each) were green.
Both A and the single final B repaint matched all four quadrant patches
at exactly 512×320 before and after the raw native track; one actual WGC
frame and one native push per phase. Local monotonic observations:

| Scenario | A raw/sink ms | B raw/sink ms | Automatic Ended ms | Endpoint samples (all zero) |
| --- | ---: | ---: | ---: | ---: |
| Fixture exits, same-title replacement | 154/155 | 83/83 | 20 | 8 |
| Primary HWND closes, owner + other HWND alive | 87/87 | 83/83 | 12 | 6 |

In the first case, the child exited and exact primary HWND disappeared;
the same-title replacement was visibly present but the stopped source
delivered no replacement/stale frames. In the second, the primary HWND
was absent while the original PID and its other own HWND were still alive
and visible; the old session delivered no replacement/stale frames. This
re-tests the real previously failing closure on the corrected source,
rather than relying on a synthetic closure event or a manual stop.

Own harness samples only, cumulative CPU in 100 ns units:

| Scenario / phase | Private commit B | Working set B | Kernel+user CPU 100 ns |
| --- | ---: | ---: | ---: |
| Process exit / before fixture | 4,411,392 | 10,031,104 | 0 |
| Process exit / A | 8,040,448 | 29,003,776 | 937,500 |
| Process exit / B | 9,596,928 | 30,334,976 | 1,093,750 |
| Process exit / after | 8,097,792 | 28,000,256 | 1,093,750 |
| Owner alive / before fixture | 4,382,720 | 9,203,712 | 156,250 |
| Owner alive / A | 7,966,720 | 28,246,016 | 625,000 |
| Owner alive / B | 9,531,392 | 29,577,216 | 781,250 |
| Owner alive / after | 7,929,856 | 27,193,344 | 1,406,250 |

This remains an in-memory raw local native track path, not Windows
screen publication/codec/remote decoder, physical device, WAN/TURN/P2P,
hardware performance, or general desktop app resource acceptance.
No native binaries, media or raw pixel artifacts were uploaded.
