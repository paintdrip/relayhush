# Native media adapter

For v0.2.0 the staged member is headset-only. Echo cancellation and automatic
gain are off; noise suppression stays on. Microphone level is set by the OS. The [pinned SDK device
factory](https://github.com/livekit/rust-sdks/blob/3e9c6ef26537d11623a56729ffb56f42cccfe2a0/webrtc-sys/src/peer_connection_factory.cpp)
and [actual APM state](https://github.com/livekit/libwebrtc/blob/a6e44487fb2a1bf9d6e741fe25cb21d21d478215/api/audio/audio_processing_state.h)
are the relevant boundaries: PlatformAudio's hardware preferences are not a
software AEC/AGC switch. SFU and direct DM explicitly disable only the echo
canceller and both software gain controllers of the same APM created by the
stock builder on its worker thread (see [pinned configuration API](https://github.com/livekit/libwebrtc/blob/a6e44487fb2a1bf9d6e741fe25cb21d21d478215/api/audio/audio_processing.h)), then verify actual
state before recording, before enabling the track and after activating it.
The 29 bitset observed in the initial staged call distinguished an actual AEC
that remained on from NS/AGC working in that historical build. In the new fixed
input profile the value-16 bit denotes AGC both software and hardware off or
absent; the fixed-profile marker differs from the older AGC-on receipt. No second
processor or data tap is used. An unavailable/mismatched member receipt
leaves the mic muted; no hidden automatic retry. Use headphones, not speakers.
The unpatched development SDK has a different default and cannot certify this
profile. The selected-process stream source does not use this ADC/APM policy.

`relayhush-media` contains media intent/geometry policies and optional real native WebRTC client code (`sfu`, pinned LiveKit Rust SDK 0.15.0). Default features are empty, so the text/policy suite does not fetch or link libwebrtc. The optional feature includes separate SFU and lower-level peer signaling paths. Peer mode defaults to relay-only and allows direct ICE only after mutual scoped consent; it does not provide group E2EE or network anonymity. Actual direct/SFU network verification remains outstanding.

## Controller contract

- Connect on a background Tokio runtime using a short-lived participant token from Relayhush's server. `wss://` is mandatory except local `ws://` loopback development. No token is echoed in adapter errors. Only one native platform audio session per process because WebRTC ADM is shared. On connect, microphone is unpublished; only remote microphone audio subscribes automatically.
- `MuteHandle` is a weak-lifetime guard. Issue `request_unmute()` on explicit UI intent, queue its opaque permit with `unmute_with_permit(permit)`. On mute/deafen/stop call the lock-free `cancel_unmute_now()` first, then `silence()` on an independent control worker and queue `set_muted(true)`/`set_deafened(true)`/`disconnect`; stale pending permits are revoked. The atomic cancellation methods do not call SDK APIs. Native `silence()` and stop methods may briefly block: use a control thread, not rendering or realtime callbacks. Actual native stopping occurs when that control thread runs; no instantaneous physical privacy guarantee is claimed. On authorization expiry, call permanent `cancel_all_now()` lock-free, then `stop_all_now()` on the watchdog control worker: this disables both local tracks and all remote subscriptions; a revoked session cannot resume. Async disconnect first revokes/stops media locally, then attempts all active unpublishes in parallel (5s timeout each) and room close (10s timeout). Reconnect invalidates transmit intent; deafen does not automatically unmute.
- Device lists expose SDK IDs and labels. Selecting a recording device disables/unpublishes the mic first; require explicit reactivation. PlatformAudio uses platform capture/playout via WASAPI/PulseAudio/ALSA. `audio_processing_capabilities()` exposes only supported headset-profile preferences; `request_hardware_audio_processing(aec,ns,agc)` rejects AEC/AGC and can request hardware NS if supported. The pinned SDK implementation switches hardware effects and leaves software fallback; its active-type values are availability-derived, not verified software on/off status. No fabricated strength slider, software off switch, mic gain, or per-user gain: the PlatformAudio public API exposes none of those controls. `participants()` returns sorted remote participant IDs and `set_participant_muted()` controls actual subscriptions.
- Raw screen transport only: the UI/OS capture layer must enforce the explicit selected target and stop on permission denial/closure. Issue `MuteHandle::request_screen_share()` on explicit action; call `start_screen_share_with_permit(ScreenGeometry, permit)` and then feed the selected source's BGRA frames with the returned permit. `cancel_screen_now()` invalidates the atomic intent without SDK calls; on the control worker `stop_screen_now()` disables the native track; follow with `stop_screen_share()`. Reconnect invalidates capture intent. Bound source to even dimensions <=1920x1080 and 1–30 fps; validate stride and exact length, rate-limit frames and reject old generations. CPU libyuv conversion. Actual SDK encode profile settings and runtime capability probe are described below; OS capture and process selection belong to the desktop capture layer, not this crate. Capability/codec acceptance gates remain pending.
- Video receive is explicit (`available_screens`, `open_screen_receiver(track_sid)`), one track at a time; app audio is separate and also explicitly selected. No automatic video, app-audio, or system audio subscription. `ScreenReceiver` has a one-frame SDK queue; `latest_remote_screen_frame()` / `next_frame()` returns bounded I420-converted BGRA, `DecodedScreenFrame::into_rgba()` converts for UI. For queued viewing, issue `request_screen_view()` at user intent and call `open_screen_receiver_with_permit`. `cancel_viewing_now()` invalidates the frame generation lock-free; `stop_viewing_now()` cancels the current view and unsubscribes. A delayed cleanup for an intent already revoked by the UI uses `cleanup_cancelled_view_now()` so it cannot cancel a later explicit viewing permit; dropping the replaced receiver also cancels only its own permit. Closing/dropping or cancelling pending selection unsubscribes; reconnect requires a new selection. Hardware-native non-I420 buffers and oversized frames fail visibly rather than allocate unbounded memory.

## Real profile selection and measured health

The ordinary member's command/frame loop uses `VoiceSession::poll_media_health()`, never a blocking await on `getStats`. An active session schedules at most one read every two seconds; when inactive it schedules nothing. A mute/republication, different screen permit, session change or stale result cannot drive adaptation. A discarded/failed read yields unknown rather than retaining old speaking or network indicators. Full RTC reports are reduced before the result is queued. Disconnect cancels the outstanding read before waiting on native teardown. `media_health().await` remains available to non-control callers. [State, regression tests and limits](../../docs/GPUI-GROUP-VOICE-DIAGNOSIS.md).

`ScreenProfile::{P480_15,P720_30,P1080_30,Auto}`, `ScreenPlan`, and `VoiceSession::screen_plan(profile)` map requested settings to actual publish parameters:

| Profile | Capture geometry | RTP max bitrate |
|---|---:|---:|
| 480p15 | 854×480 at 15 fps | 650 kbps |
| 720p30 | 1280×720 at 30 fps | 1.6 Mbps |
| 1080p30 | 1920×1080 at 30 fps | 3.2 Mbps (requires runtime hardware capability) |
| Auto | starts at 720p30 | 1.6 Mbps, adjusts by measured observations |

`VideoEncoderBackend::list_available()` returns actual SDK runtime/build capability. Linux lab reported `[Auto, Software, PreEncoded]` (no hardware backend); software ceiling is 720p30. Preference is software VP8 or hardware-preferred H264. SDK may negotiate another codec or fall back to software, so a preference/capability is not proof of actual hardware use. `media_health()` obtains real sender stats via `LocalAudioTrack::get_stats()` / `LocalVideoTrack::get_stats()`, and selected publisher ICE candidate pair via `Room::get_stats()`, each bounded to two seconds. It reports measured sent bitrate from cumulative byte-counter delta over monotonic elapsed time (not target bitrate), packet/byte counters, correlated remote inbound RTCP loss/RTT/jitter, audio source level where available, encoded dimensions/fps, encoder implementation and explicit implementation-name hardware evidence, and separate positive power-efficiency evidence. Missing, stale, reset, invalid or timed-out data stay unknown. Upstream stats use serde defaults for missing fields, so evidence is deliberately conservative; reported RTCP loss requires a correlated report. Available outgoing bitrate and RTT must originate from the selected candidate pair.

`ScreenQualityController` uses the requested profile as a ceiling (Auto may go to 1080 only with runtime hardware and actual reported hardware encoder evidence). Consecutive bad reports degrade (two observations; severe voice loss/RTT or detected software fallback may trigger immediately), upgrade one rung after five good observations with headroom, reserve 128 kbps for audio. Unknown samples break streaks; probe at >=1-second intervals. Thresholds are policy heuristics, not measured performance promises. These are **recommendations**: on a recommendation the control/capture worker must reconfigure the **same selected target** to `plan.geometry()`, issue a new `request_screen_share()` permit to invalidate older queued frames, and call `start_screen_share_with_plan(plan, permit)`; commit `commit_transition(plan)` only after actual publication succeeds; `cancel_transition()` on failure. The pinned production SDK does not expose its publisher sender (`Room::publisher_senders` is test-only); runtime bitrate changes therefore use explicit bounded unpublish/republish, not hidden/test-only APIs. The actual capture frame limiter also uses plan fps. No automatic target widening or source switch.

## Optional VP8-only screen publication policy

`vp8-only-screen` limits locally published screen media to software VP8 requests and <=1280×720 at <=30 fps (1.6 Mbps ceiling). Hardware capability is ignored even if reported available; the actual publication boundary rejects a hardware-preferred or oversized plan instead of silently substituting another encoder. `ScreenQualityController` cannot upgrade above 720p30. The native `sfu` transport uses `VideoCodec::VP8` and `VideoEncoderBackend::Software` in this profile, with no H.264/hardware request path, while ordinary `sfu` retains its existing VP8/software or H264/hardware-preference mapping. The desktop feature `voice-vp8-only` enables `voice` and this policy, and disables the H.264 hardware capability probe.

This is an application request policy, not measured codec negotiation or proof that the linked SDK lacks FFmpeg, H.264, H.265 or any other library. The pinned LiveKit SDK is unchanged. An independently supplied custom SDK must separately pass binary/source provenance, linked archive/map/notice inspection and actual codec/interoperability tests before any native distribution consideration. No new artifact is authorized.

The pure policy can be checked without the native SDK; run feature combinations separately because `--all-features` activates the opt-in policy:

```sh
cargo test -p relayhush-media --no-default-features --locked
cargo test -p relayhush-media --no-default-features --features vp8-only-screen --locked
cargo test -p relayhush-media --no-default-features --features sfu --locked
cargo test -p relayhush-media --no-default-features --features sfu,vp8-only-screen --locked
```

## Process-scoped application audio transport

The selected process publishes a separate stereo `TrackSource::ScreenshareAudio` (128 kbps requested). `request_app_audio()` issues a permit; `start_app_audio_with_permit(permit)` uses only the explicitly selected OS source. No microphone or desktop-wide fallback. At 48 kHz one 10 ms frame is exactly 480 samples/channel, 960 interleaved PCM16 values. The OS queue is bounded to five such frames and drops inputs older than 100 ms. The [pinned LiveKit source](https://github.com/livekit/rust-sdks/blob/3e9c6ef26537d11623a56729ffb56f42cccfe2a0/libwebrtc/src/native/audio_source.rs) documents zero-buffer delivery for exact 10 ms frames. We use only that path, not the SDK's extra timed queue (see [upstream #1878](https://github.com/livekit/rust-sdks/pull/1878)). The real microphone continues to use the platform ADM.

At most one owned 1,920-byte frame per source is in flight. The member moves the existing OS allocation ([Rust owned/borrowed data](https://doc.rust-lang.org/std/borrow/enum.Cow.html#method.into_owned)), keeps its original enqueue deadline, and checks that the same OS source is still running immediately before/after submission. An expired frame is dropped before transmission; it does not stop a healthy source. A source observed closing loses its permit, so later frames cannot restart it. Synchronous sink submission uses the existing runtime's [blocking pool](https://docs.rs/tokio/latest/tokio/task/fn.spawn_blocking.html). After 200 ms we stop waiting, mute that source and never retry an uncertain frame. An already-running native callback cannot be forcibly stopped; it retains its frame and single-flight guard until it returns. A late stop or bad frame for the previous process cannot revoke or remove the next selected process. An explicit Stop, screen closure, deafen, disconnect or authorization loss still takes effect immediately on the applicable capture and playback paths. Nothing here proves physical Windows loopback or solves group microphone processing. Local checks: `cargo test --locked -p relayhush-media --features sfu --lib --test policy --test sfu_lab`; use the isolated receiver-stream lab for remote audio after stopping and selecting again.

`available_app_audio()` and `set_app_audio_listening(track_sid, enabled)` select exactly one remote app-audio publication. No auto subscription. Deafen disables app and mic playback; participant mute also blocks separately selected application audio. Global shutdown disables app, screen, and mic tracks plus all remote subscriptions before device stop, then attempts all three unpublishes concurrently.

## Build and verification

```sh
cargo test -p relayhush-media --locked
cargo test -p relayhush-media --features sfu --locked
cargo clippy -p relayhush-media --features sfu --all-targets --locked -- -D warnings
```

The feature depends on official LiveKit 0.15.0/libwebrtc 0.5.2/webrtc-sys 0.4.2 (Apache-2.0 SDK; native WebRTC artifact includes third-party components, whose notices must accompany distributions). Linux requires Clang >=21 with Chromium's hermetic ABI, plus GLib/GObject/GIO pkg-config metadata and headers. Do not substitute GCC: it ignores `trivial_abi`, breaking the native calling convention. The verified build used the exact Chromium toolchain revision in the SDK artifact's `webrtc.ninja`: llvmorg-23-init-10931-g20b6ec66-11, Clang 23.0.0git. For the restricted lab only, pkg-config referred to the actual SDK bundled Bullseye GLib 2.66.8 headers and existing host GLib runtime; no downloaded/modified project system dependencies were shipped. Native test profile disabled debug information to bound build disk usage. Windows MSVC build and real audio hardware remain separate gates.

Verified in isolated Linux lab: native compilation and linkage; seven pure policy tests (including lock-free cancellation and app-audio intent), four quality policy tests, two RTC stats extraction tests; actual generated 400Hz PCM reaches native track sink with spectral discrimination; independent left/right 400/700Hz stereo channels reach native app-audio track sink; actual 64x64 generated red BGRA frame reaches bounded native video sink and verifies channel conversion; runtime encoder capability probe returned software baseline. These are native FFI/source/sink tests, not compressed network/codec, physical mic/speaker, capture picker, or cross-platform proofs.

### Self-hosted SFU lab (not yet passed in restricted environment)

Official Linux AMD64 LiveKit server 1.14.1 release archive was downloaded and SHA-256 matched the GitHub release metadata: `29343c0fec9fd0ef87e68fd339eb7aae4b8c9c22217db7b5695bb0290f91eb54`.

An isolated loopback configuration with randomized development JWTs and `--bind 127.0.0.1 --node-ip 127.0.0.1 --rtc.enable_loopback_candidate` was attempted. Server startup failed before any client media: `failed to get create network: route ip+net: netlinkrib: operation not permitted`; clients consequently reported signaling timeout. This is an environment blocker, not a passed duplex test. On a normal isolated lab host, configure a local SFU and generate two short-lived, distinct identities in one test room; then:

```sh
# Values supplied locally, never committed. Two distinct participant JWTs for the same room.
export RELAYHUSH_LAB_URL=ws://127.0.0.1:7880
export RELAYHUSH_LAB_TOKEN_A=...
export RELAYHUSH_LAB_TOKEN_B=...
cargo test -p relayhush-media --features sfu --test sfu_lab actual_duplex_pcm_over_sfu -- --ignored --nocapture
```

The test creates two real SDK clients, publishes generated isolated 400Hz/700Hz test tones, and requires decoded PCM with the relevant remote frequency. Do not expose a dev SFU to the internet. Real SFU, TURN, direct transport, physical audio/video, codec/latency/footprint measurements, actual peer consent, Windows devices and anti-cheat compatibility are still unverified or unimplemented; do not infer them from local source/sink tests.

## Primary technical sources

- LiveKit official Rust SDK: https://github.com/livekit/rust-sdks and https://docs.rs/livekit/0.15.0/livekit/struct.PlatformAudio.html
- Room and native source/stream APIs: https://docs.rs/livekit/0.15.0/livekit/struct.Room.html and https://docs.rs/libwebrtc/0.5.2/libwebrtc/
- LiveKit SFU release: https://github.com/livekit/livekit/releases/tag/v1.14.1
- Chromium Clang artifact (exact revision): https://commondatastorage.googleapis.com/chromium-browser-clang/Linux_x64/clang-llvmorg-23-init-10931-g20b6ec66-11.tar.xz
- LiveKit self-hosting: https://docs.livekit.io/transport/self-hosting/

## Hosted same-host SFU result

The earlier restricted local attempt above remains historical evidence. [GitHub-hosted isolated TEST-NET SFU run 51823143265](https://github.com/paintdrip/relayhush/actions/runs/51823143265) subsequently passed: actual pinned LiveKit 1.14.1 server and two distinct native SDK clients, generated PCM encoded as Opus, remote decoded 400/700Hz spectra in opposite directions and correlated inbound/outbound RTP codec/packet/byte reports. Separate `/rtc/validate` accepted two generated tokens and rejected wrong signature. The private network namespace has no external route. [Reproducible lab](../../docs/SFU-LOOPBACK-LAB.md). Physical mic/speaker/window/GPU/game and separate-network WAN/TURN/P2P remain unverified.

## Personal-call compatibility with the pinned SDK

A two-way call must use exactly the negotiated audio sender on **both** endpoints.
Both having an ICE connection does not establish that the answerer can send audio.
The offerer creates a single SendRecv audio transceiver; the answerer uses
[standard addTrack semantics](https://www.w3.org/TR/webrtc/#dom-rtcpeerconnection-addtrack)
to reuse the offered receiver transceiver before answering. The initial local
placeholder is disabled and has no access to the platform microphone. A real device
track is attached only after the user unmutes and the current authorization is
confirmed. The [pinned C++ RTP sender](https://github.com/livekit/rust-sdks/blob/ae1248c55a7c42d5f0abc403f87a3b35e1ef3bb6/webrtc-sys/src/rtp_sender.cpp)
cannot safely detach a null sender track: mute disables the actual track **and**
stops the device. Output selection/deafen use the selected platform playout route;
reopening the output must not reopen the mic. The `dm-peer-media-lab` workflow
runs two real Workers under different isolated network namespaces through a
private authenticated relay; it samples the remote output in both directions
and again after mute and relationship revocation. No real private mic, audio,
screen or call credentials are ever collected from users.
