<p align="center">
  <picture>
    <source media="(prefers-color-scheme: light)" srcset="docs/assets/relayhush-mark-light.svg">
    <img src="docs/assets/relayhush-mark.svg" alt="Relayhush" width="300">
  </picture>
</p>

<h3 align="center">Stay in the game. Keep in touch.</h3>

<p align="center">
  Private voice and chat for small gaming groups, built in native Rust and GPUI.<br>
  No Chromium shell. Your group, your server.
</p>

<p align="center">
  <a href="https://github.com/paintdrip/relayhush/releases">Releases</a> ·
  <a href="#features">Features</a> ·
  <a href="#self-hosting">Self-hosting</a> ·
  <a href="docs/V020-USER-REPORT-RU.md">По-русски</a>
</p>

> **Release status:** the downloadable **[Windows x64 text-only ZIP (7.80 MiB)](https://github.com/paintdrip/relayhush/releases/download/v0.1.0-alpha.2/relayhush-0.1.0-alpha.2-windows-x64-text-preview.zip)** is the older v0.1.0-alpha.2 preview. The new GPUI voice client is being prepared for v0.2.0; its installer is **not published yet**. The images below are actual development windows, not the downloadable alpha.

[![Relayhush's native GPUI conversation in dark Gruvbox, Russian interface](docs/gpui-screens/conversation-ru.png)](docs/gpui-screens/README.md)

<sub>Real private-fixture chat and server-verified message receipt. This screenshot is from a text-mode development build, so the bottom bar correctly shows that voice is unavailable.</sub>

## Features

- **Private groups and direct messages.** Join by invitation, organize text and voice channels, add friends and share profile photos with authorized contacts.
- **Voice calls.** WebRTC/Opus group voice, relay-based personal calls and separate global mic mute, deafen and push-to-talk shortcuts; four original optional local cues.
- **Screen sharing.** Select an individual window, choose a quality profile and explicitly enable selected-app sound. The current native screen policy uses software VP8, up to 720p30.
- **Your local mix.** Adjust a person's voice or shared-app audio independently, without changing another listener's mix. Deafen takes priority and restoring listening never reopens your microphone.
- **A native workbench.** Dark and light Gruvbox themes, Russian by default, saved English, keyboard controls, reduced motion and a version-aware update action. An optional Windows game HUD does not inject into the game.
- **Self-hosted.** A private Relayhush control server, LiveKit SFU and authenticated TURN relay. No public hosted account service is required.

These are capabilities of the development GPUI client; see [verification and limitations](#verification-and-release-readiness) for what has actually passed.

[![Actual GPUI connected voice participant view, dark Gruvbox, RU](docs/gpui-screens/voice-connected-ru.png)](docs/gpui-screens/README.md)

<sub>Real connected Lobby fixture: Morgan sees Jules after both native clients have received each other's audio. Virtual devices in an isolated Linux test, not physical Windows evidence.</sub>


<table>
  <tr>
    <td width="60%"><a href="docs/gpui-screens/settings-light-en.png"><img alt="Real light-mode GPUI settings with English interface and microphone shortcuts" src="docs/gpui-screens/settings-light-en.png"></a></td>
    <td width="40%"><a href="docs/gpui-screens/conversation-narrow-ru.png"><img alt="Real compact GPUI conversation in Russian" src="docs/gpui-screens/conversation-narrow-ru.png"></a></td>
  </tr>
  <tr>
    <td>Gruvbox light · Settings</td>
    <td>Compact conversation</td>
  </tr>
</table>

[All actual GPUI screenshots and exact provenance](docs/gpui-screens/README.md).

## Windows: what can I use today?

### Available now: Windows text preview

[Download ZIP](https://github.com/paintdrip/relayhush/releases/download/v0.1.0-alpha.2/relayhush-0.1.0-alpha.2-windows-x64-text-preview.zip) · [SHA-256 checksums](https://github.com/paintdrip/relayhush/releases/download/v0.1.0-alpha.2/SHA256SUMS.txt) · [Text preview guide (RU)](docs/WINDOWS-TEXT-PREVIEW.md).

1. Unpack the whole archive into a separate folder. No Rust compiler is needed.
2. For a local text session, the host runs `relayhush-server.exe`; the member opens `relayhush-desktop.exe`.
3. Use your private invitation. This older package **cannot make calls or share a screen**.

### Next release: v0.2.0

The planned member download is a single per-user Windows MSI with a matching standalone portable ZIP. Install or unpack, accept the third-party Windows binary terms once, open Relayhush, paste your group's invite, choose a name. The member should not need Rust, an SDK, server passwords or manual TURN configuration. [Windows setup and binary terms](docs/WINDOWS-NATIVE-PREVIEW.md) · [Installation design](docs/WINDOWS-USER-INSTALLER.md).

**No approved v0.2.0 installer exists yet.** [Native release verification and remaining checks](docs/superpowers/plans/2026-12-30-native-archive-object-recovery.md). Don't download experimental media executables from CI or use the source-build wizard as an ordinary member installer. [Release status (RU)](docs/V020-USER-REPORT-RU.md). The exact native packaging runs stopped at strict Cargo/artifact-path and custom archive member-identity gates after linking the desktop; only factual JSON was delivered by r2, no native binary. [Verification and recovery](docs/NATIVE-RIGHTS-REVIEW-PROCEDURE.md).

### System requirements

| Component | Current target |
| --- | --- |
| Desktop | Windows 11 x64, D3D11-compatible graphics (consumer hardware acceptance pending) |
| Selected-window capture | Windows 11 **24H2 / build 26100+** for the verified window isolation mode |
| Audio | Gaming headset and system microphone level; echo cancellation and auto gain off, noise suppression on |
| Network | Access to your group's private control/SFU/TURN endpoints |
| Linux | Native X11/Wayland developer builds; no published member installer |

Physical minimum CPU/RAM, final package size and game overhead are not yet certified. Older systems must refuse unsupported selected-window sharing rather than capture the whole display.

## Self-hosting

A small private group can run the Relayhush control service, LiveKit and coturn on its own infrastructure. A reasonable initial VPS is **2 vCPU / 4 GB RAM / 30 GB disk / 1 Gbps network**; actual capacity depends on participant count and simultaneous media, and production scale has not yet been measured.

Administrators configure TLS, restricted LiveKit signaling, authorized ICE/media ports, TURN, credentials and backups. Members use only an invite. LiveKit's direct signaling/admin endpoint must stay private; the Relayhush gateway authenticates the active member lease and confirms participant-specific removal. [Administrator deployment guide](deploy/README.md).

No public server has been provisioned, and the project does not claim audited end-to-end encryption or a turnkey public host.

## Verification and release readiness

| Development evidence | Result |
| --- | --- |
| Native GPUI on Windows Server 2022 and 2025 | [Actual ordinary windows, settings, chat and native control checks](https://github.com/paintdrip/relayhush/actions/runs/52711711352) |
| Two-member voice, named/default devices, loss, rejoin | [Actual isolated GPUI pair](https://github.com/paintdrip/relayhush/actions/runs/52711711244) |
| Independent local voice/stream mix, screen consent, group speech | [Original unchanged numeric checks, six consent cycles, three speech rooms and quiet speech passed on e0ffbfa](https://github.com/paintdrip/relayhush/actions/runs/52709754177/job/163128803172), [repeated on 0c27637](https://github.com/paintdrip/relayhush/actions/runs/52711711235/job/163135327299) |
| SFU eviction without room teardown and old/refreshed token rejection | [Three real isolated native peers, same remaining session IDs](https://github.com/paintdrip/relayhush/actions/runs/52709747457/job/163128780625) |
| Exact Windows contained device-free transport | [Actual Windows client pair and VP8 frames](https://github.com/paintdrip/relayhush/actions/runs/52709747440) |
| Historical text-only packaging and strict notices | [CI passed](https://github.com/paintdrip/relayhush/actions/runs/52709754112) |

Previously failed sustained-carrier tests remain in the [full audio evidence ledger](docs/GPUI-GROUP-VOICE-DIAGNOSIS.md). Positive synthetic rooms do not erase those results or establish behavior on physical hardware. The current headset profile deliberately uses fixed system microphone gain and noise suppression, without speaker echo cancellation. [Voice profile](docs/superpowers/plans/2026-12-30-headset-voice.md).

**Measured footprint.** In an internal Windows Server 2022 diagnostic, the EXE was about 74.9 MiB and signed-in settings used about 64.7 MiB p95 working set. Two Linux GPUI clients with virtual audio/software graphics in duplex used about 252–255 MiB p95 RSS and 5.8–6.15% of one CPU core. These are different hosted workloads, not a physical gaming benchmark or a measured Discord comparison. [Windows sample](https://github.com/paintdrip/relayhush/actions/runs/52709754310/job/163128803504) · [Linux sample](https://github.com/paintdrip/relayhush/actions/runs/52709754071/job/163128803294).

**Still required before a stable public native download:** exact no-FFmpeg SDK and executable/package licensing and notice audit, independent review of the actual linked objects, installer/portable verification, two physical Windows headset/capture clients across separate networks and the agreed release checks. [Native rights evidence](docs/superpowers/specs/2026-12-30-native-rights-review-design.md) · [Acceptance](docs/ACCEPTANCE.md) · [Physical checklist (RU)](docs/WINDOWS-WAN-ACCEPTANCE-RU.md).

## Development

GPUI is the default member entry point. For a local text development session, install the pinned Rust 1.101.0 toolchain and platform prerequisites, then run in two terminals:

    cargo run --locked -p relayhush-server
    cargo run --locked -p relayhush-desktop

The default test server binds loopback. Native voice source builds are developer-only and must not be redistributed.

| Reference | Contents |
| --- | --- |
| [AGENTS.md](AGENTS.md) | Architecture, crates, builds, tests |
| [GPUI workbench](docs/GPUI-WORKBENCH.md) | Native UI and platform requirements |
| [Design system](DESIGN.md) | Gruvbox, spacing, accessibility and native controls |
| [Private Windows source-build helper](tools/voice-setup/README.md) | Developer build, **not** an installer |
| [Windows package design](docs/WINDOWS-USER-INSTALLER.md) · [GPUI source and PE audit](docs/GPUI-WINDOWS-SOURCE-AUDIT.md) · [Third-party notices](docs/THIRD_PARTY.md) | Exact installer/provenance and distribution gates |
| [Changelog](CHANGELOG.md) · [Release history](docs/RELEASE-RECORD.md) | Changes and verified releases |

First-party source: [MIT](LICENSE). Third-party media and renderer components have separate licenses. Relayhush is an independent project, unaffiliated with Discord.
