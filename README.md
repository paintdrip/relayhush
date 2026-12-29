> **Disposable research branch. Do not merge, package or release it.** Four bounded, no-uplink virtual-device experiments only. [Protocol, privacy limits and interpretation](docs/DISPOSABLE-DEVICE-PROCESSING.md).

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: light)" srcset="docs/assets/relayhush-mark-light.svg">
    <img src="docs/assets/relayhush-mark.svg" alt="Relayhush" width="344">
  </picture>
</p>

<p align="center"><strong>Private gaming communication, built in native Rust.</strong></p>

<p align="center">
  <a href="https://github.com/paintdrip/relayhush/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/paintdrip/relayhush/actions/workflows/ci.yml/badge.svg"></a>
  <a href="LICENSE"><img alt="MIT source license" src="https://img.shields.io/badge/source-MIT-504945"></a>
  <a href="https://github.com/paintdrip/relayhush/releases"><img alt="Published Windows release: text alpha" src="https://img.shields.io/badge/published-text%20alpha-e9b86b"></a>
</p>

Relayhush is a self-hostable desktop client and server for small private groups. The new member client uses GPUI; the published text-only alpha uses the older egui interface. Both use Rust services, without a Chromium web shell. WebRTC voice, privacy-aware peer routes, SFU calls, selected-source sharing and a non-injecting Windows HUD are under active development. Independent original project, not affiliated with Discord.

> **Development alpha, not production-ready.** Do not deploy publicly or use it for sensitive calls yet. Native device and WAN tests are outstanding. Voice source is included, but a public native voice binary is blocked by the SDK redistribution review. A passing build is not a hardware or security certification.

**Windows window sharing:** isolating one chosen window requires Windows 11 24H2 (build 26100) or later. On older Windows the app reports that nothing was captured; it will not silently switch to a monitor. This is not a requirement for chat or voice. [Capture policy, exact-client checks and OS API](docs/GPUI-WORKBENCH.md).

**GPUI migration (source branch, not a released installer):** `cargo run --locked -p relayhush-desktop --features gpui-shell` opens the new native Gruvbox workbench on the existing Relayhush services. [Build and feature status](docs/GPUI-WORKBENCH.md) · [verified invitation/chat on both OSes, native calls, per-user mix and resource measurements](docs/GPUI-VERIFICATION.md). A [three-member audio measurement sometimes loses the microphone reference at two receivers](docs/GPUI-VERIFICATION.md); this remains a release blocker. Existing downloads have not changed. An [independent speech-only run in three actual member windows](https://github.com/paintdrip/relayhush/actions/runs/52427705803/job/162179201214) passed all 19 turns; the separate carrier/stream test on the same source did not.

[Controlled group-call diagnosis](docs/GPUI-GROUP-VOICE-DIAGNOSIS.md) distinguishes a listener missing part of an utterance after turning sound back on from a separate loss at two listeners. The source now keeps local fader edits off unrelated SFU tracks and reads connection statistics without blocking the call's control/frame loop. Neither change is yet proof of a stable Windows call. Native member faders now remain in place while applying a change and support keyboard and screen-reader range actions; [controls and limits](docs/GPUI-WORKBENCH.md).

**Updates:** in a packaged Windows GPUI client, the corner shows a compatible version, transfer, ready file or retry. It only opens details. The normal download never runs an external helper; publisher verification is a separate disclosed action. MSI and portable builds keep their own channels. [Manual steps and verification boundaries](docs/UPDATER-UI.md). No new download is published here.

When turning group sound back on, the source client now distinguishes a connected room from a still-detached incoming voice. It never uses this status as evidence that audio reached a headset. See [the controlled resume study, changes and remaining failures](docs/GPUI-GROUP-VOICE-DIAGNOSIS.md).

[Windows GPUI source inventory and remaining distribution gates](docs/GPUI-WINDOWS-SOURCE-AUDIT.md). Select your own avatar in the channel strip (or **Settings → Edit profile photo**) to change your picture. The source workbench also includes contextual group channels, friend actions, independent audio controls and reduced-motion interaction feedback.

[![Actual dark GPUI room with text/voice channels](docs/gpui-screens/conversation-ru.png)](docs/gpui-screens/README.md)

[Light preferences, narrow layout and native 125%/150% DPI evidence](docs/gpui-screens/README.md). These are normal app windows from a private test group, not mockups; they are not screenshots of the downloadable legacy alpha.

## Which download do I need? / Что скачать?

**Joining a friend’s server?** In a build that supports [private invitations](docs/INVITATIONS.md), paste the owner’s invitation, check the server, enter your name, and join. On Windows the optional [remembered login](docs/REMEMBERED-CREDENTIAL.md) keeps the token in the current Windows user’s credential store, not a settings file. A member does not need to configure the control server or type TURN passwords when the administrator has [set up the private relay](deploy/README.md#managed-personal-call-relay-administrator-only).

[Текущий отчёт по-русски: голос, экран и готовность Windows-клиента 0.2.0](docs/V020-USER-REPORT-RU.md) · [исторический отчёт по alpha.3](docs/ALPHA-3-REPORT-RU.md).

- **Временный путь из исходников для разработчика (не готовый установщик):** скачайте ZIP нужной ветки со страницы кода GitHub, распакуйте его, откройте **`SETUP-VOICE-WINDOWS.cmd`** двойным щелчком, затем **Проверить инструменты → Собрать и проверить → Открыть проверенный клиент**. [Требования и ручная альтернатива](tools/voice-setup/README.md). [Первый звонок и выбор окна, по-русски](tools/voice-setup/FIRST-CALL.md). Потребуются Rust/MSVC, PowerShell 7 и доступный обоим клиентам Relayhush-сервер. Для групп и экрана нужен LiveKit SFU, для личного звонка достаточно частного TURN. На втором компьютере `127.0.0.1` указывает на него самого, а не на ваш сервер. Микрофон и трансляция включаются отдельно по вашему действию.
- **Только текст, без сборки:** архив Windows с пометкой `text-preview`. Он не включает голосовой SDK. Не ищите переключатель камеры или микрофона в этом ZIP.
- **For maintainers:** [authorized native group voice/video](docs/AUTHORIZED-TWO-PEER-MEDIA-LAB.md), [two-process final screen delivery](docs/TWO-PEER-MEDIA-LAB.md), [Windows selected-window acceptance](tools/windows-capture-lab/README.md), [source redistribution review](docs/THIRD_PARTY.md). These are separate checks, not a physical WAN certification.

## Native GPUI workbench in development

![Relayhush GPUI: real Russian first-run window with invitation and display name](docs/gpui-screens/join-ru.png)

The image was captured from the actual GPUI executable on a private X11 fixture **before any credentials were entered** in [run 52404735954](https://github.com/paintdrip/relayhush/actions/runs/52404735954). It demonstrates only this painted screen, not a successful invite, voice call, Windows installer or real hardware trial. The released alpha screenshots below describe the older text preview.

## A look inside

The active desktop design is a flat [Gruvbox workbench](DESIGN.md); screenshots below are identified by their actual tested revision.

![Настоящий Relayhush: переписка в закрытом канале, тёмная тема Gruvbox](docs/screenshots/gruvbox-polish-chat-dark.png)

[Actual personal-call deafen while the signaling server is slow](docs/DM-PRIORITY-DEAFEN.md). [Latest aligned native workbench: two original PNGs, visual checks at 760/1000/1600 and 125%](docs/screenshots/GRUVBOX-POLISH-V2.md). [Earlier Gruvbox source, screenshots and verified invitation/chat evidence](docs/screenshots/GRUVBOX-NATIVE-2026-12-28.md), not a design mockup. [Subtle icons, reduced-motion option and real loading states](docs/OUTLINE-UI.md). [Private avatar: real upload, display on a second desktop and reset](docs/PRIVATE-AVATARS.md). The [eight screenshots with verification details](docs/screenshots/UX-2026-12-28.md) include controls before sign-in, contacts, settings in Russian, 760×520 compact mode and a login at 125% scale. Only fictional fixtures appear in these captures.

<details>
<summary>Настройки и темы · загрузка переписки · компактное окно</summary>

![Настоящий Relayhush: настройки и светлая тема Gruvbox](docs/screenshots/gruvbox-polish-settings-light-ru.png)

![Загрузка истории в канале на реальном клиенте](docs/screenshots/alpha3-outline-loading.png)

![Settings in Russian](docs/screenshots/ux-settings-ru.png)

![Compact chat with the sidebar folded](docs/screenshots/ux-compact-collapsed-en.png)

[Historical alpha.2 screenshots](docs/screenshots/README.md)
</details>

## What can I download today?

The [official v0.1.0-alpha.2 release](https://github.com/paintdrip/relayhush/releases/tag/v0.1.0-alpha.2) is text-only on Windows: [portable chat ZIP](https://github.com/paintdrip/relayhush/releases/download/v0.1.0-alpha.2/relayhush-0.1.0-alpha.2-windows-x64-text-preview.zip) · [checksums](https://github.com/paintdrip/relayhush/releases/download/v0.1.0-alpha.2/SHA256SUMS.txt) · [instructions](docs/WINDOWS-TEXT-PREVIEW.md). Do not use this package for a call.

**v0.2.0 is a development target, not a download.** We will link the normal Windows voice client here only after its exact bytes clear the distribution, launch and application checks. No SDK or compiler should be necessary for a regular member. There is no published alpha.3 release. The [voice source build](tools/voice-setup/README.md) on this branch is a developer fallback, not an installer or a replacement for the user-facing delivery. [Release acceptance matrix](docs/superpowers/plans/2026-12-28-v020-release.md). [Historical alpha.2 provenance and rollback](docs/UPDATER-LIVE-LAB.md).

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
| Peer voice, relay/direct consent and SFU | [Private two-way TURN voice](https://github.com/paintdrip/relayhush/actions/runs/52254257399), two-way production SFU audio and three participant mixing verified on separate private networks; household WAN and physical devices not verified |
| Selected screen/window, quality profiles and independent app audio | Changing real remote SFU video decoded in an isolated Linux lab; Windows WGC selected-window pixels, final repaint and closure tested separately; physical monitor over WAN unverified |
| HUD and shortcuts | Non-injecting own window; [Windows mic/deafen actually tested while another owned window had focus](https://github.com/paintdrip/relayhush/actions/runs/52253154468); physical games pending |
| Hardware encoder | Media Foundation negotiation probe only; strict hardware-only sharing blocked |
| Low-memory and low-latency goals | Preliminary Linux idle/text measurements below; physical Windows/call targets not measured |
| RU/EN native interface | Persistent language choice; updated sign-in, channels, chat and settings |
| Windows x64 update discovery / verified download | Alpha channel, exact compatible ZIP, explicit confirmation, cancellation and staging; unsigned artifacts require manual installation |
| End-to-end encryption, signed automatic installation and production hardening | Not implemented / verified |

**Stable member updates (candidate):** a packaged Windows client checks only its own installation type (MSI or portable). An available newer version appears in the top-right corner. Download and cancel are explicit; the app verifies GitHub SHA-256 metadata, its checksum manifest, and ZIP contents or native Windows Installer identity. Optional independent publisher verification is a separate consent step. Manual final installation is deliberate; no process silently replaces files. A developer voice binary without its packaging marker does not offer a member update. [Details and current verification limits](docs/superpowers/plans/2026-12-28-stable-updates.md).

**Receiver-only stop (candidate):** cancelling reception of a selected screen-share audio lane does not have to wait behind a source/device/publish command. The UI distinguishes stopping from the actual local track-disabled receipt. It is not a server unsubscribe ACK or a guarantee about physical endpoint buffers. [Source contract and test](docs/RECEIVER-STREAM-STOP.md).

[Как назначить отдельные клавиши микрофона и звука в GPUI](docs/GLOBAL-HOTKEYS.md). Выход из режима «без звука» не включает микрофон.

## Preliminary footprint

[Как честно сравнить клиент с Discord на одном Windows-ПК](docs/benchmarks/WINDOWS-PAIRED-MEMBER-RU.md). No matched physical Discord sample is available; private committed memory is not resident RAM. CPU is reported separately for one core and the whole machine, not the sampler process's affinity.

**Two actual Linux GUI voice clients:** [measured duplex and idle, method and caveats](docs/benchmarks/LINUX-NATIVE-DUPLEX-2026-12-28.md).
Signed-in idle RSS p95 139.09/140.11 MiB, 1.75/1.85% of **one** CPU core;
reciprocal SFU voice RSS p95 162.75/162.94 MiB, 17.50/16.35% of one core.
Separate [Windows signed-out WARP observations](docs/benchmarks/WINDOWS-NATIVE-IDLE-2026-12-28.md).
No equivalent physical game/Discord measurements.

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
- Update check (Windows x64 only): optional startup discovery and manual check of public GitHub alpha releases, applicable build flavor, strict semver, verified ZIP staging by explicit button. The app never applies or launches an unsigned ZIP; see [safe manual update and rollback](crates/updater/README.md). Linux shows unsupported, and alpha.1 must be manually upgraded once to alpha.2 before update discovery becomes available. Release CI verifies [official keyless provenance](docs/UPDATE-PROVENANCE.md) for the exact published bytes; the intended Windows text-only alpha.3 package additionally offers a separate voluntary GitHub publisher verification button that downloads and runs a pinned temporary official helper (~15 MB), verifies the exact held ZIP and signed checksums, and does not install or run the app. Ordinary download remains integrity-only; neither operation verifies Authenticode. One-click installation remains blocked pending a safe independently reviewed Windows transaction/rollback. See [portable publisher verification](docs/PORTABLE-PUBLISHER-VERIFIER.md). [Next-stage implementation/report](docs/ONE-CLICK-APPLY-REPORT.md).
- Native egui UI, asynchronous HTTP, bearer identities, invite-only spaces, separate text/voice channels, persisted chat, exact-ID friend requests, accept/reject/remove/block/unblock and private DMs. Existing database schema migration and actual two-client TCP API tests verified. No public personal directory or implicit friendship. DMs are peer-call only until production SFU eviction is implemented; text is server-readable.
- Optional `voice` build: native LiveKit WebRTC SFU and separate peer-call mode with TURN-only default. Mutual direct opt-in is tied to current membership/route epoch and the displayed peer generation. Choose the same call mode as the other caller. Group promotion ends peer mode, then explicitly join SFU. Direct-permitted means ICE policy, not measured candidate pair.
- Native device list and recording selection in both modes, mute/deafen and individual remote mute (including shared app audio), configurable Windows F-key/navigation/mouse hotkeys on an independent polling worker, explicit hold-to-talk; SDK platform AEC/NS/AGC defaults and runtime-reported **hardware preferences only**. No fabricated software-off control or gain slider where the pinned public API has no implementation. Settings persist only non-secret language/update/keyboard/theme/HUD preferences, not sessions, TURN, or captured content.
- Windows WGC selected-source preview and own-window non-injecting status HUD during calls (position and hide while sharing settings). Explicit selected window/monitor can be shared via SFU. Encoder profiles Auto/480p15/720p30/1080p30 use 650/1600/3200 kbps ceilings; software fallback capped at 720p30. Real SDK RTCP/rate/RTT/loss and encoder stats drive bounded same-source resolution/FPS/bitrate republish recommendations; voice severe-loss gate can pause video. The viewport can close while explicitly authorized share remains, with local preview hidden and a Stop control/hotkey; when stopped hidden capture is revoked. No source widening.
- Windows Media Foundation hardware-only NV12/H264 discovery and exact media-type negotiation probe. Pinned LiveKit video encoder backend enum specifies **preference**, not strict guarantee; hardware-only share is disabled until a packet-producing hardware path is verified. Windows native SDK hardware/MFT end-to-end output is not delivered/verified, CPU conversion into software encoder is functional code. Actual hardware encoder implementation is separately reported if SDK provides stats, not inferred from GPU name.
- Explicit Windows WASAPI selected process **and its child tree** as separate 48k stereo 10ms PCM track, only when operator consents to this exact process separately from screen. Other windows/tabs of that process can be heard; no desktop loopback fallback. Separate bounded source queue and RTC AppAudioPermit, immediate source cancellation on stop/closure. Receiving shared app sound requires an explicit selection. Application sound and screen/audio network and physical Windows acceptance still require device tests.
- TURN credentials stay in memory; the account login bearer may be saved by explicit opt-in in Windows Credential Manager. An authenticated control/own avatar API 401 clears local calls and private state; an unrelated room denial does not sign out an otherwise valid account. Explicit session token copy/reconnect; password recovery, production moderation/abuse controls, signed automatic update installation, E2EE and SFU server-side participant revocation remain missing. Blocking revokes DM API access and closes affected local calls; it cannot yet eject already-active SFU participants, so SFU-issued DM tokens are refused. No production service readiness.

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

To test SFU on an isolated local host, provide `RELAYHUSH_LIVEKIT_URL`, `RELAYHUSH_LIVEKIT_KEY`, `RELAYHUSH_LIVEKIT_SECRET` (>=32 bytes) to the server, matching the operator's LiveKit configuration. See [self-host configuration](deploy/README.md). Never commit secrets or expose a plaintext SFU/HTTP server to the internet. For a managed private call, the administrator configures the TURN service on the control server. Ordinary users choose **Private call (P2P)** without entering TURN credentials; manual relay configuration is an operator/debug fallback; direct is allowed only after both explicitly enable it. **Join group call** uses a configured room, not direct peer. Leave a peer call before choosing SFU; token scope and active-room enforcement remain alpha limitations.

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

**Updates:** On eligible Windows x64 builds, a new compatible release appears **in the top-right corner**. Click its version for progress, cancel/retry and the official release. Native source builds never offer the text-only ZIP as a voice upgrade. [How verified download and manual rollback work](docs/UPDATER-UI.md).

**Звонки:** в голосовой комнате нажмите **Групповой звонок** в центре окна. В **Настройки → Голос** задаются отдельные глобальные сочетания для микрофона и наушников и включаются локальные сигналы. После включения звука микрофон сам не открывается. [Клавиши и Windows-тест](docs/GLOBAL-HOTKEYS.md) · [Как работают сигналы и что проверено](docs/LOCAL-CALL-CUES.md).

Local feedback is optional: Windows uses the application’s in-memory WinMM cues; on Linux a native voice build can play through the installed PulseAudio/pipewire-pulse client `/usr/bin/paplay`. These local sounds are never mixed into remote voice by Relayhush. [Measured actual Linux output and Windows limits](docs/LOCAL-CALL-CUES.md).

![Native light settings, English](docs/screenshots/ux-settings-light-en.png)

[Native Russian dark login after restart](docs/screenshots/ux-restarted-dark-ru.png) · [Capture provenance](docs/screenshots/UX-2026-12-28.md).

### Profile avatars / Аватары профиля

Settings → Account & appearance → Profile avatar: upload or reset a local PNG. Pictures are available only to you, accepted friends and members of common private groups, except blocked relationships. No public image URL. See [limits, privacy and setup](docs/PRIVATE-AVATARS.md).

In Settings, **Close settings** (or Esc outside key rebinding) returns to the active chat/call without leaving it; closing a capture preview still follows the separate share-consent rules.

### Standalone voice binary status
The next release target is **v0.2.0**. Merging development work does not publish an alpha. The [private native candidate gate](docs/NATIVE-PRIVATE-CANDIDATE-GATE.md) examines exact linked output, upstream notices and the approved Windows dependency scope. Its presence does **not** make a candidate publicly redistributable or ready to download. No stock voice SDK is published.

[Text relay/Credential Manager notice verification](docs/WINDOWS-TEXT-TURN-NOTICE-REVIEW.md) is independent of the native renderer/voice distribution gate.

[Private native SDK source/codec evidence](tools/native-sdk/README.md) explains why an unreviewed archive is not offered as a finished member download.

[Windows MSI/portable delivery and verification](docs/WINDOWS-USER-INSTALLER.md): client-only per-account installation, data-preserving rollback, ordinary-user portable option. Evidence uses harmless fixture payloads; the published media build remains gated.

Maintainers: the candidate member binary enables the [Windows DX12 rendering
path](docs/WINDOWS-DX12-RENDERER.md). The [separate native dependency
review](docs/NATIVE-RENDERER-DEPENDENCY-REVIEW.md) is not proof of standalone
distribution rights for a future, as-yet unbuilt executable.

**Member-local listening controls (development candidate):** [voice vs stream controls](docs/PARTICIPANT-MIX-UI.md), [SDK source and reproducible limited rebuild](docs/NATIVE-STAGED-BRIDGE-REVIEW.md). A stock developer SDK does not implement continuous per-track gain. The two capability lines in `relayhush-desktop --self-check` report separately whether the actual binary contains that gain bridge and the native Windows DX12 entry. This repository's published alpha.2 download is still a text preview, not that numbered member installer.

The candidate installer source now authors its own standard Windows Installer dialog/control tables (no external WixUIExtension assets). Acceptance requires zero embedded Binary streams and only the explicitly opted-in launch on successful Finish. Hosted fixture and final native member installer are distinct: [installer scope](docs/WINDOWS-USER-INSTALLER.md).

[Receiver-only stream cancellation evidence](docs/RECEIVER-STREAM-STOP.md) measures the receiving listener, the other participant and the unaffected second listener independently. A GUI edit is not itself proof of audio playback.

[Native graphical participant mixer acceptance](docs/NATIVE-GUI-MIXER-QA.md) checks visible, named controls together with independent output measurements; it does not open real equipment or publish raw calls.

**Windows transport evidence (not a release):** [two distinct native Windows clients, real Opus duplex, changing decoded VP8 and lease revocation](docs/WINDOWS-CONTAINED-TRANSPORT.md), with generated media in a contained, no-uplink fixture. This does not substitute for the ordinary GUI, physical Windows headsets, or acceptance of the final installer. [Текущий отчёт и ограничения](docs/V020-USER-REPORT-RU.md).

**Voice-room device picker:** system defaults need no action. The mixer marks an explicitly chosen input or output only after the current native call confirms the switch. Changing microphone mutes it; neither successful nor failed selection opens it.

#### GPUI source verification
The stable-candidate feature selects the new native interface. [Workbench notes](docs/GPUI-WORKBENCH.md) distinguish source support, real desktop tests and outstanding Windows release gates. [Two-client diagnostic workflow](.github/workflows/gpui-voice-lab.yml) is designed to check transmitted audio, mute, disconnect and rejoin with private synthetic devices, not physical hardware. Ordinary members do not need Cargo or a media-server configuration; the public alpha download remains text-only until a new full package is actually cleared.
