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

![Relayhush alpha.2 native text workspace in English](docs/screenshots/alpha2-chat-en.png)

*Actual alpha.2 Linux text-preview desktop, running against an isolated local server with fictional names and messages. A native interface, not a mockup. Windows visual/DPI and voice device acceptance are separate gates. [Exact screenshot provenance](docs/screenshots/README.md).*

<details>
<summary>Russian interface · Русский интерфейс</summary>

![Relayhush alpha.2 chat in Russian](docs/screenshots/alpha2-chat-ru.png)

![Relayhush alpha.2 sign-in in Russian](docs/screenshots/alpha2-login-ru.png)

</details>

<details>
<summary>Sign-in, compact layout and keyboard focus</summary>

![Relayhush alpha.2 sign-in](docs/screenshots/alpha2-login-en.png)

![Signed-out update panel on Linux](docs/screenshots/alpha2-updates-signed-out.png)

![Actual compact native window in English](docs/screenshots/alpha2-compact-en.png)

![Visible focus on native composer](docs/screenshots/alpha2-composer-focus.png)

</details>

<details>
<summary>Before: previous alpha.1 actual screenshots</summary>

![Previous alpha.1 private chat](docs/screenshots/private-chat.png)

![Previous alpha.1 sign-in](docs/screenshots/sign-in.png)

</details>

## Download the development alpha

**[v0.1.0-alpha.2 development prerelease](https://github.com/paintdrip/relayhush/releases/tag/v0.1.0-alpha.2)** — redesigned UI, English/Russian, verified-download notifications. Published after green Windows/Linux CI and official keyless build provenance verification.

- [Windows x64 text-only portable ZIP](https://github.com/paintdrip/relayhush/releases/download/v0.1.0-alpha.2/relayhush-0.1.0-alpha.2-windows-x64-text-preview.zip) — 7.80 MiB (8,181,221 bytes), optimized desktop + local server, **no voice or remote streaming in this binary**. [Installation](docs/WINDOWS-TEXT-PREVIEW.md).
- [Full source ZIP](https://github.com/paintdrip/relayhush/releases/download/v0.1.0-alpha.2/relayhush-0.1.0-alpha.2-source.zip), 1.12 MiB, includes optional native media code.
- [SHA-256 checksums](https://github.com/paintdrip/relayhush/releases/download/v0.1.0-alpha.2/SHA256SUMS.txt) · [verified release record](docs/RELEASE-RECORD.md) · [one-click update implementation boundary](docs/ONE-CLICK-APPLY-REPORT.md).

Both public ZIPs and the checksum list independently matched official public digest labels. Windows executables are not Authenticode-signed; release provenance is verified in CI, not by the desktop runtime. Manual upgrade from alpha.1 is required once. Automatic installation is not supported. [Actual hosted Windows updater runtime lab](docs/UPDATER-LIVE-LAB.md): official check, verified download, mid-transfer cancel and clean staged discard passed without touching the old installation.

### Previously verified v0.1.0-alpha.1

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
| RU/EN native interface | Persistent language choice; updated sign-in, channels, chat and settings |
| Windows x64 update discovery / verified download | Alpha channel, exact compatible ZIP, explicit confirmation, cancellation and staging; unsigned artifacts require manual installation |
| End-to-end encryption, signed automatic installation and production hardening | Not implemented / verified |

## Preliminary footprint

**Alpha.2:** real native voice-feature Linux GUI, isolated local text-only scenarios, actual 1080×700 viewport, 60s warmup and 60 one-second samples. No microphone, stream, call, game or external updater check was active.

| Scenario | GUI RSS p95 | GUI private memory p95 | GUI CPU mean (9 visible logical CPUs) |
|---|---:|---:|---:|
| Idle sign-in | 93.39 MiB | 73.32 MiB | 0.020% |
| Local synthetic text chat | 99.04 MiB | 78.88 MiB | 0.540% |

Separate server p95 RSS 5.56–5.96 MiB. [Alpha.2 report, raw CSV and exact binary hashes](docs/benchmarks/2026-12-25-alpha2-linux/REPORT.md). These are isolated virtualized Linux observations, not Windows, call or game results and not a controlled A/B comparison.

**Historical alpha.1:** actual Linux native voice-feature GUI in an isolated virtual machine (software OpenGL; two sequential phases, each 60s warmup and 60 one-second samples). No call, device, game or network media was active.

| Scenario | GUI RSS p95 | GUI private memory p95 | GUI CPU mean (9 visible logical CPUs) |
|---|---:|---:|---:|
| Idle sign-in | 92.5 MiB | 72.4 MiB | 0.011% |
| Local synthetic text chat | 93.8 MiB | 73.6 MiB | 0.447% |

The local server separately used 5.6–6.0 MiB RSS p95. These are preliminary unoptimized Linux development-build observations, not Windows, end-to-end voice, installation-size or in-game results. [Method, raw observations and exact binary hashes](docs/benchmarks/2026-12-25-linux/REPORT.md).

## What exists today

- Native egui UI with separate spaces, channels and chat, readable message composer and sign-in inputs; switch between English and Russian in sign-in/settings. Non-secret preferences persist locally.
- Update check (Windows x64 only): optional startup discovery and manual check of public GitHub alpha releases, applicable build flavor, strict semver, verified ZIP staging by explicit button. The app never applies or launches an unsigned ZIP; see [safe manual update and rollback](crates/updater/README.md). Linux shows unsupported, and alpha.1 must be manually upgraded once to alpha.2 before update discovery becomes available. Release CI verifies [official keyless provenance](docs/UPDATE-PROVENANCE.md) for the exact published bytes; one-click installation remains blocked until a trusted client-side verifier and safe Windows transaction/rollback exist. [Next-stage implementation/report](docs/ONE-CLICK-APPLY-REPORT.md).
- Native egui UI, asynchronous HTTP, bearer identities, invite-only spaces, separate text/voice channels, persisted chat, exact-ID friend requests, accept/reject/remove/block/unblock and private DMs. Existing database schema migration and actual two-client TCP API tests verified. No public personal directory or implicit friendship. DMs are peer-call only until production SFU eviction is implemented; text is server-readable.
- Optional `voice` build: native LiveKit WebRTC SFU and separate peer-call mode with TURN-only default. Mutual direct opt-in is tied to current membership/route epoch and the displayed peer generation. Choose the same call mode as the other caller. Group promotion ends peer mode, then explicitly join SFU. Direct-permitted means ICE policy, not measured candidate pair.
- Native device list and recording selection in both modes, mute/deafen and individual remote mute (including shared app audio), configurable Windows F-key/navigation/mouse hotkeys on an independent polling worker, explicit hold-to-talk; SDK platform AEC/NS/AGC defaults and runtime-reported **hardware preferences only**. No fabricated software-off control or gain slider where the pinned public API has no implementation. Settings persist only non-secret language/update/keyboard/theme/HUD preferences, not sessions, TURN, or captured content.
- Windows WGC selected-source preview and own-window non-injecting status HUD during calls (position and hide while sharing settings). Explicit selected window/monitor can be shared via SFU. Encoder profiles Auto/480p15/720p30/1080p30 use 650/1600/3200 kbps ceilings; software fallback capped at 720p30. Real SDK RTCP/rate/RTT/loss and encoder stats drive bounded same-source resolution/FPS/bitrate republish recommendations; voice severe-loss gate can pause video. The viewport can close while explicitly authorized share remains, with local preview hidden and a Stop control/hotkey; when stopped hidden capture is revoked. No source widening.
- Windows Media Foundation hardware-only NV12/H264 discovery and exact media-type negotiation probe. Pinned LiveKit video encoder backend enum specifies **preference**, not strict guarantee; hardware-only share is disabled until a packet-producing hardware path is verified. Windows native SDK hardware/MFT end-to-end output is not delivered/verified, CPU conversion into software encoder is functional code. Actual hardware encoder implementation is separately reported if SDK provides stats, not inferred from GPU name.
- Explicit Windows WASAPI selected process **and its child tree** as separate 48k stereo 10ms PCM track, only when operator consents to this exact process separately from screen. Other windows/tabs of that process can be heard; no desktop loopback fallback. Separate bounded source queue and RTC AppAudioPermit, immediate source cancellation on stop/closure. Receiving shared app sound requires an explicit selection. Application sound and screen/audio network and physical Windows acceptance still require device tests.
- Session and TURN credentials held in memory only. Explicit session token copy/reconnect; password recovery, production moderation/abuse controls, signed automatic update installation, E2EE and SFU server-side participant revocation remain missing. Blocking revokes DM API access and closes affected local calls; it cannot yet eject already-active SFU participants, so SFU-issued DM tokens are refused. No production service readiness.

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

Linux: see [media build requirements](crates/media/README.md) for Chromium clang >=21, libwebrtc and GLib. The native SDK was compiled through clang 23 in an isolated lab. Linux desktop screen/overlay capture is unsupported. Voice build is **experimental**, even when compilation succeeds. The separate [no-FFmpeg source-build candidate](tools/native-sdk/README.md) is a build-only verification track, not a distributable voice binary.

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

Default tests do **not** link the native SDK. All-feature test includes native mono/stereo PCM, raw-video source/sink and SDK runtime encoder-capability tests, not compressed network streams or physical devices. SFU actual network lab is ignored by default and must be run separately as described in [media verification](crates/media/README.md). Physical Windows, real-device, NAT/TURN/SFU, GPU codec, latency, memory/disk and game test gates are tracked in [ACCEPTANCE.md](docs/ACCEPTANCE.md). No physical Windows memory, call latency or game targets measured yet; preliminary Linux text/idle evidence is linked above.

Read [AGENTS.md](AGENTS.md), [design/ADR](docs/ADR.md), [third-party review](docs/THIRD_PARTY.md) and [progress](docs/PROGRESS.md). [Windows platform adapter and local smoke](crates/platform/README.md), [server API](crates/server/README.md). CI is configured to verify Linux and Windows builds; native voice binary distribution is blocked until the pinned SDK obligations are resolved. Stable release cannot be approved by passing unit tests alone. No unsigned automatic updates.

## Actual compressed SFU transport test

[GitHub-hosted private TEST-NET lab run 51823143265](https://github.com/paintdrip/relayhush/actions/runs/51823143265) passed on December 25, 2026. Two native SDK clients joined a real LiveKit 1.14.1 instance in an isolated Linux namespace, authenticated with distinct generated identities, exchanged synthetic 400/700Hz audio and verified decoded remote audio plus correlated **Opus RTP counters in both directions**. See [reproducible lab and evidence](docs/SFU-LOOPBACK-LAB.md). This is same-host synthetic media, not a physical Windows call or WAN/NAT/TURN/P2P/GPU, performance, or E2EE proof; native binary redistribution is still blocked.

### Isolated alpha.2 updater runtime lab

A separate, branch-only Windows runtime verification proposal is documented in [UPDATER-LIVE-LAB.md](docs/UPDATER-LIVE-LAB.md). It is prepared but not run until the exact public alpha.2 release exists and the maintainer explicitly authorizes the isolated `alpha2-updater-live-lab` branch job. No downloaded executable is run, installed or uploaded; no signed updater or stable-release claim follows from this lab.

The isolated native source candidate also excludes G.722 at the upstream factory/graph level while preserving Opus; actual Windows archive/PE/runtime checks and independent redistribution review remain mandatory. See [source-only candidate status](tools/native-sdk/README.md#source-only-no-g722-candidate-additional-strict-legal-gate). The existing stock SDK is not a distributable voice binary.

Native Windows source review has produced an actual intermediary linked PE but not a cleared distribution. The exact G.722-excluded candidate did not start native compilation because a Windows guard fixture failed before build; the source fix is documented in [sealed map follow-up](tools/native-sdk/README.md#sealed-windows-link-and-exact-rust-bundle-follow-up). Release claims require a fresh exact final build and independent evidence.

The source-only exact v0.2.0 Windows native candidate pipeline has a one-shot hosted build and a separate hash-bound independent review rendezvous. It is not a shipped product; no native binary is uploaded by the candidate workflow. See [final candidate/review contract](tools/native-sdk/README.md#exact-frozen-v020-candidate-and-independent-review-rendezvous-source-only-contract).

The exact candidate's factual G.722 reference-delta review is separate from final legal/package review. It can update only independently reviewed actual source/graph/notice pins on the same held bytes; actual media/runtime and member MSI/portable evidence remain mandatory. No binary transfer is authorized by a source review.

The final source candidate requires actual MSVC linker-selected runtime input evidence and never starts raw host Windows RTC sockets without a separately verified isolation boundary. These technical facts do not authorize native redistribution or prove Windows media transport.

An actual preliminary Windows no-G.722 SDK built; graph/member/generated license screens excluded the codec, but strict symbol screening held two independently reviewed passive RFC RTP metadata markers. The exact data-only/member/source and full GN closure verifier changes remain pending a new hosted dry-run. No voice binary was distributed.
