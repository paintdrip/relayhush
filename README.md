# Relayhush

**Native voice and screen sharing for gaming.** Independent, self-hostable Rust desktop communication for private groups; MIT source. No affiliation with Discord. **Development alpha, not production-ready or a finished Discord replacement.** Do not deploy publicly or use it for sensitive calls yet.

## What exists today

- Native egui UI, asynchronous HTTP, bearer identities, invite-only spaces, separate text/voice channels, persisted chat, exact-ID friend requests, accept/reject/remove/block/unblock and private DMs. Existing database schema migration and actual two-client TCP API tests verified. No public personal directory or implicit friendship. DMs are peer-call only until production SFU eviction is implemented; text is server-readable.
- Optional `voice` build: native LiveKit WebRTC SFU and separate peer-call mode with TURN-only default. Mutual direct opt-in is tied to current membership/route epoch and the displayed peer generation. Choose the same call mode as the other caller. Group promotion ends peer mode, then explicitly join SFU. Direct-permitted means ICE policy, not measured candidate pair.
- Native device list and recording selection in both modes, mute/deafen and individual remote mute (including shared app audio), configurable Windows F-key/navigation/mouse hotkeys on an independent polling worker, explicit hold-to-talk; SDK platform AEC/NS/AGC defaults and runtime-reported **hardware preferences only**. No fabricated software-off control or gain slider where the pinned public API has no implementation. Settings persist only non-secret keyboard/theme/HUD preferences, not sessions, TURN, or captured content.
- Windows WGC selected-source preview and own-window non-injecting status HUD during calls (position and hide while sharing settings). Explicit selected window/monitor can be shared via SFU. Encoder profiles Auto/480p15/720p30/1080p30 use 650/1600/3200 kbps ceilings; software fallback capped at 720p30. Real SDK RTCP/rate/RTT/loss and encoder stats drive bounded same-source resolution/FPS/bitrate republish recommendations; voice severe-loss gate can pause video. The viewport can close while explicitly authorized share remains, with local preview hidden and a Stop control/hotkey; when stopped hidden capture is revoked. No source widening.
- Windows Media Foundation hardware-only NV12/H264 discovery and exact media-type negotiation probe. Pinned LiveKit video encoder backend enum specifies **preference**, not strict guarantee; hardware-only share is disabled until a packet-producing hardware path is verified. Windows native SDK hardware/MFT end-to-end output is not delivered/verified, CPU conversion into software encoder is functional code. Actual hardware encoder implementation is separately reported if SDK provides stats, not inferred from GPU name.
- Explicit Windows WASAPI selected process **and its child tree** as separate 48k stereo 10ms PCM track, only when operator consents to this exact process separately from screen. Other windows/tabs of that process can be heard; no desktop loopback fallback. Separate bounded source queue and RTC AppAudioPermit, immediate source cancellation on stop/closure. Receiving shared app sound requires an explicit selection. Application sound and screen/audio network and physical Windows acceptance still require device tests.
- Session and TURN credentials held in memory only. Explicit session token copy/reconnect; password recovery, production moderation/abuse controls, signed updater, E2EE and SFU server-side participant revocation remain missing. Blocking revokes DM API access and closes affected local calls; it cannot yet eject already-active SFU participants, so SFU-issued DM tokens are refused. No production service readiness.

## Build and local text test

Tested compiler: Rust 1.101.0. Use the same or a compatible newer stable Rust. On Linux, install system graphics development dependencies as listed in CI. On Windows, use the MSVC Rust toolchain + Visual Studio C++ Build Tools, Windows 11 x64 target.

```sh
cargo run -p relayhush-server --locked
# another terminal
cargo run -p relayhush-desktop --locked
```

Server defaults to `http://127.0.0.1:8080`. Open the desktop client twice; create two identities, create a private space, click Invite, enter code in the other account, and send a message. Keep the token private (expires after 30 days); there is no recovery. Database: `RELAYHUSH_DB` or `relayhush.sqlite`. Run `relayhush-desktop --self-check` to inspect compiled feature flags without starting devices or GUI.

## Voice and screen development build

Windows PowerShell (MSVC static CRT as required by the upstream binary):

```powershell
$env:RUSTFLAGS = '-C target-feature=+crt-static'
cargo build -p relayhush-desktop --features voice --release --locked
```

Linux: see [media build requirements](crates/media/README.md) for Chromium clang >=21, libwebrtc and GLib. The native SDK was compiled through clang 23 in an isolated lab. Linux desktop screen/overlay capture is unsupported. Voice build is **experimental**, even when compilation succeeds.

To test SFU on an isolated local host, provide `RELAYHUSH_LIVEKIT_URL`, `RELAYHUSH_LIVEKIT_KEY`, `RELAYHUSH_LIVEKIT_SECRET` (>=32 bytes) to the server, matching the operator's LiveKit configuration. See [self-host configuration](deploy/README.md). Never commit secrets or expose a plaintext SFU/HTTP server to the internet. To test peer mode, enter your own TURN URL and temporary credentials under Settings, both clients choose Join private peer; direct is allowed only after both explicitly enable it. Join voice • SFU uses a configured room, not direct peer. Leave a peer call before choosing SFU; token scope and active-room enforcement remain alpha limitations.

Inside SFU voice, use Settings → list windows/monitors → select one → start local preview; only the separate Share button sends it. The visible voice-room label names the actual destination. Closing Settings hides local preview while an explicit share continues; Stop sharing (button or configured stop-share hotkey) revokes it, and source closure never selects another target. To send application sound, separately list process identities, choose one executable PID/tree and click Authorize. Remote video and application sound both require explicit subscription. Quality displays requested ceiling, effective plan, actual reported RTC metrics or unknown. Hardware-only sharing is unavailable until verified strict encoding; use the software <=720p30 fallback if desired.

## Checks and release gates

```sh
cargo fmt --all -- --check
cargo test --workspace --locked
cargo clippy --workspace --all-targets --locked -- -D warnings
# Requires native media toolchain:
cargo test --workspace --all-features --locked
cargo clippy --workspace --all-features --all-targets --locked -- -D warnings
```

Default tests do **not** link the native SDK. All-feature test includes native mono/stereo PCM, raw-video source/sink and SDK runtime encoder-capability tests, not compressed network streams or physical devices. SFU actual network lab is ignored by default and must be run separately as described in [media verification](crates/media/README.md). Physical Windows, real-device, NAT/TURN/SFU, GPU codec, latency, memory/disk and game test gates are tracked in [ACCEPTANCE.md](docs/ACCEPTANCE.md). No claimed memory/latency targets measured yet.

Read [AGENTS.md](AGENTS.md), [design/ADR](docs/ADR.md), [third-party review](docs/THIRD_PARTY.md) and [progress](docs/PROGRESS.md). [Windows platform adapter and local smoke](crates/platform/README.md), [server API](crates/server/README.md). CI packages only a **preview** artifact; stable release cannot be approved by passing unit tests alone. No unsigned automatic updates.
