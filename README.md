<p align="center"><img src="docs/assets/relayhush-mark.svg" alt="Relayhush — A quieter place to play together" width="600"></p>

<p align="center"><strong>Private gaming communication, built in native Rust.</strong></p>

<p align="center">
  <a href="https://github.com/paintdrip/relayhush/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/paintdrip/relayhush/actions/workflows/ci.yml/badge.svg"></a>
  <a href="LICENSE"><img alt="MIT source license" src="https://img.shields.io/badge/source-MIT-65ead5"></a>
  <a href="https://github.com/paintdrip/relayhush/releases"><img alt="Development alpha" src="https://img.shields.io/badge/status-development%20alpha-eea867"></a>
</p>

Relayhush is a self-hostable desktop client and server for small private groups. It uses a native egui interface and Rust services, without a Chromium web shell. WebRTC voice, privacy-aware peer routes, SFU calls, selected-source sharing and a non-injecting Windows HUD are under active development. Independent original project, not affiliated with Discord.

> **Development alpha, not production-ready.** Do not deploy publicly or use it for sensitive calls yet. Native device and WAN tests are outstanding. Voice source is included, but a public native voice binary is blocked by the SDK redistribution review. A passing build is not a hardware or security certification.

## A look inside

![Actual Relayhush native desktop with private space and example chat](docs/screenshots/private-chat.png)

*Actual Linux native voice-feature build, connected to an isolated local server with fictional names and messages. This is the text interface, not a screen-sharing or voice-call test. [Capture provenance](docs/screenshots/README.md).*

<details>
<summary>Sign-in and local session</summary>

![Actual Relayhush sign-in window](docs/screenshots/sign-in.png)

</details>

## Download the development alpha

- [Windows x64 text-only portable ZIP](https://github.com/paintdrip/relayhush/releases/download/v0.1.0-alpha.1/relayhush-0.1.0-alpha.1-windows-x64-text-preview.zip) — 7.48 MiB, actual optimized desktop and server executables, private chat only; **no voice or remote streaming in this binary**. [Installation and scope](docs/WINDOWS-TEXT-PREVIEW.md).
- [Complete source ZIP](https://github.com/paintdrip/relayhush/releases/download/v0.1.0-alpha.1/relayhush-0.1.0-alpha.1-source.zip), including optional native media implementation.
- [SHA-256 checksums](https://github.com/paintdrip/relayhush/releases/download/v0.1.0-alpha.1/SHA256SUMS.txt) and [full published release record](docs/RELEASE-RECORD.md).

The [v0.1.0-alpha.1 prerelease](https://github.com/paintdrip/relayhush/releases/tag/v0.1.0-alpha.1) was published after all hosted CI checks; both direct public downloads and all packaged notice hashes were independently verified. These unsigned artifacts are development previews, not stable software.

## Quick start

1. Clone the repository: `git clone https://github.com/paintdrip/relayhush.git` then `cd relayhush`.
2. Install Rust stable with the appropriate platform build tools. Use the commands below to run the local server and desktop.
3. Create an identity, create a private space, and open a second client. Invite the second identity and send a message.
4. Review [self-host configuration](deploy/README.md) before trying native voice, TURN or SFU. No commercial hosting or API keys are required for local text.

The [Releases page](https://github.com/paintdrip/relayhush/releases) is the authoritative location for available alpha assets. Check each release's scope, checksums and test matrix before downloading; a text-only package cannot make calls. [Windows text-only preview instructions](docs/WINDOWS-TEXT-PREVIEW.md). Build the optional `voice` feature locally for experimental media, as documented below.

| Capability | Alpha status |
|---|---|
| Private chat, invites, profiles, friends, DMs and channels | Implemented; automated native TCP API tests |
| Peer voice, relay/direct consent and SFU | Implemented code; native local source/sink tests; same-host compressed SFU lab passed; WAN/relay/direct and physical tests outstanding |
| Selected screen/window, quality profiles and independent app audio | Implemented Windows adapters and policies; physical Windows and WAN acceptance pending |
| HUD and shortcuts | Non-injecting own window; Windows adapter compiled across target; physical games pending |
| Hardware encoder | Media Foundation negotiation probe only; strict hardware-only sharing blocked |
| Low-memory and low-latency goals | Preliminary Linux idle/text measurements below; physical Windows/call targets not measured |
| End-to-end encryption, signed updater and production hardening | Not implemented / verified |

## Preliminary footprint

Actual Linux native voice-feature GUI in an isolated virtual machine (software OpenGL; two sequential phases, each 60s warmup and 60 one-second samples). No call, device, game or network media was active.

| Scenario | GUI RSS p95 | GUI private memory p95 | GUI CPU mean (9 visible logical CPUs) |
|---|---:|---:|---:|
| Idle sign-in | 92.5 MiB | 72.4 MiB | 0.011% |
| Local synthetic text chat | 93.8 MiB | 73.6 MiB | 0.447% |

The local server separately used 5.6–6.0 MiB RSS p95. These are preliminary unoptimized Linux development-build observations, not Windows, end-to-end voice, installation-size or in-game results. [Method, raw observations and exact binary hashes](docs/benchmarks/2026-12-25-linux/REPORT.md).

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

For a future separately audited custom SDK, the opt-in local build profile `voice-vp8-only` requests software VP8 and limits screen publication/adaptation to 720p30. It disables hardware-preferred screen publication and the H.264 hardware probe; local preview is unaffected. Existing `voice` builds retain the original behavior. The opt-in `--self-check` and voice Settings explicitly report the policy. **This feature does not remove FFmpeg from any SDK, prove the actual negotiated codec, resolve redistribution obligations, or authorize publication.** The pinned SDK is unchanged unless the operator separately supplies a custom SDK and audits its provenance, linkage, notices and codec acceptance.

```sh
cargo check -p relayhush-desktop --no-default-features --features voice-vp8-only --locked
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
cargo test --workspace --features relayhush-desktop/voice --locked
cargo clippy --workspace --features relayhush-desktop/voice --all-targets --locked -- -D warnings
# Separately verify opt-in VP8 screen policy:
cargo test --workspace --features relayhush-desktop/voice-vp8-only --locked
cargo clippy --workspace --features relayhush-desktop/voice-vp8-only --all-targets --locked -- -D warnings
```

Default tests do **not** link the native SDK. Native feature tests include native mono/stereo PCM, raw-video source/sink and SDK runtime encoder-capability tests, not compressed network streams or physical devices. SFU actual network lab is ignored by default and must be run separately as described in [media verification](crates/media/README.md). Physical Windows, real-device, NAT/TURN/SFU, GPU codec, latency, memory/disk and game test gates are tracked in [ACCEPTANCE.md](docs/ACCEPTANCE.md). No physical Windows memory, call latency or game targets measured yet; preliminary Linux text/idle evidence is linked above.

Read [AGENTS.md](AGENTS.md), [design/ADR](docs/ADR.md), [third-party review](docs/THIRD_PARTY.md) and [progress](docs/PROGRESS.md). [Windows platform adapter and local smoke](crates/platform/README.md), [server API](crates/server/README.md). CI is configured to verify Linux and Windows builds; native voice binary distribution is blocked until the pinned SDK obligations are resolved. Stable release cannot be approved by passing unit tests alone. No unsigned automatic updates.

## Actual compressed SFU transport test

[GitHub-hosted private TEST-NET lab run 51823143265](https://github.com/paintdrip/relayhush/actions/runs/51823143265) passed on December 25, 2026. Two native SDK clients joined a real LiveKit 1.14.1 instance in an isolated Linux namespace, authenticated with distinct generated identities, exchanged synthetic 400/700Hz audio and verified decoded remote audio plus correlated **Opus RTP counters in both directions**. See [reproducible lab and evidence](docs/SFU-LOOPBACK-LAB.md). This is same-host synthetic media, not a physical Windows call or WAN/NAT/TURN/P2P/GPU, performance, or E2EE proof; native binary redistribution is still blocked.

A [pinned no-FFmpeg native SDK candidate plan](docs/NO-FFMPEG-WINDOWS-PLAN.md) is available for future authorized build work. The candidate must pass real native artifact/link/notice and codec audits; `voice-vp8-only` is only an application-level software profile and does not clear binary distribution.
