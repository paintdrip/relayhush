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

Relayhush is a native Rust chat and voice project for small private gaming groups. The member interface under development uses GPUI; the published preview uses the older interface. There is no Chromium shell or public hosted service.

## Windows: what can I use today?

**[Download the Windows x64 text-only ZIP (7.80 MiB)](https://github.com/paintdrip/relayhush/releases/download/v0.1.0-alpha.2/relayhush-0.1.0-alpha.2-windows-x64-text-preview.zip)** · [checksums](https://github.com/paintdrip/relayhush/releases/download/v0.1.0-alpha.2/SHA256SUMS.txt) · [release notes](https://github.com/paintdrip/relayhush/releases/tag/v0.1.0-alpha.2)

Это **только переписка**. Распакуйте весь ZIP в отдельную папку: компьютер с локальным тестовым сервером запускает `relayhush-server.exe`, затем пользователь открывает `relayhush-desktop.exe`. Rust не нужен. [Инструкция для текстовой версии](docs/WINDOWS-TEXT-PREVIEW.md).

**Server privacy work:** the member signaling gateway binds every token/reconnect
to its exact live lease. It records issued identities durably and confirms
participant-only eviction without intentionally dropping other calls. The
private LiveKit signaling listener is operator-only; see [self-hosted setup](deploy/README.md).
[Three actual isolated native peers passed](https://github.com/paintdrip/relayhush/actions/runs/52706715448/job/163118801501)
on 3ff514: active eviction, original/refreshed token replay denial, unaffected
survivors (same session IDs), new identity on rejoin, expiry and restart.
This applies only with the documented private upstream; physical/WAN and
exact package rights remain open. The ordinary GPUI transport loss test
found a subsequent explicit-rejoin failure; the revised bounded drain
still requires a fresh actual Windows/Linux and two-client proof. The
historical text-only server cannot configure the native gateway; normal
source builds enable it by default. No old frozen binary was uploaded.

**Ищете голос или демонстрацию экрана?** Проверенного установщика v0.2.0 пока нет. Не скачивайте текстовый ZIP ради звонка, не устанавливайте компилятор для обычного участия и не берите файлы из CI. [Текущий статус и ограничения по-русски](docs/V020-USER-REPORT-RU.md).

Current release blocker: one group call lost the same test phrase at **both** listeners even though the sender input was clear; a separate private call exceeded its restored-volume limit. Several passing 19-turn rooms do not cancel those failures. [Exact tests and what they establish](docs/GPUI-GROUP-VOICE-DIAGNOSIS.md#exact-ordinary-call-failure-and-native-device-evidence).

On [ff77923](docs/GPUI-GROUP-VOICE-DIAGNOSIS.md#exact-member-ff77923), two-member SFU/TURN calls, per-listener stream levels and both Windows startups passed, but the original group audio dropped to 0.14× of reference at one listener. A separate [Windows JSON verifier correction](docs/WINDOWS-CONTAINED-TRANSPORT.md#host-json-reader-a-measured-fraction-is-still-a-number) changes how an actual fractional measurement is recognized, not the required media, numerical bounds or release status.

**Headphones for v0.2.0.** The member profile is designed for gaming headsets: echo cancellation and automatic gain are off; noise suppression stays on. Use headphones rather than speakers to avoid echo reaching other members. Microphone level is set by the system; no extra member setup. [Controlled gain comparison](https://github.com/paintdrip/relayhush/blob/b4fd03e96c61093b0b4e2d552c8744ee196b5fa0/tools/headset-gain-control/README.md). The private staged native build verifies the active SDK processing configuration before transmitting your microphone; the stock developer SDK is not proof of this profile. [Voice design and tests](docs/superpowers/plans/2026-12-30-headset-voice.md).

The [exact prepared headset member e6f7bd9](docs/GPUI-GROUP-VOICE-DIAGNOSIS.md#exact-e6f7bd9-headset-media-and-real-measurement-timing) passed two-member SFU/TURN, independent stream/voice mix, original group numeric/screen checks and the three quiet speech turns. The cold-reader speech room failed its first partial utterance when the virtual observer started late; the corrected acquisition must pass without lowering thresholds. This is not a distributable release.

## The GPUI member client

The ordinary window now receives worker notifications directly. Fetching a message no longer runs a second, invisible UI frame, and a friend’s photo is kept only for the renderer that displays it. The [ordinary Linux and Windows workbenches](https://github.com/paintdrip/relayhush/actions/runs/52650993376) passed on this client. [Implementation and checks](docs/GPUI-WORKBENCH.md#service-wakes-and-private-images).

Before joining a group, **Settings → Voice and audio** lets you set push-to-talk and the optional Windows HUD without opening a microphone. The HUD distinguishes muting your mic from turning off all call sound. [Controls and what was tested](docs/GLOBAL-HOTKEYS.md#game-hud-and-local-preferences).

[![Private conversation in the real Russian, dark Gruvbox GPUI client](docs/gpui-screens/conversation-ru.png)](docs/gpui-screens/README.md)

[Light theme, compact window and DPI examples](docs/gpui-screens/README.md) are captured from actual development windows, not the downloadable alpha.

- **Join your friends:** paste the private [invitation](docs/INVITATIONS.md), confirm the server and choose a name. Owners can send two different one-use links from the same conversation; creating the second does not invalidate the first. The owner configures the backend and relay; members do not need TURN credentials. The app starts a call muted. Choosing a window or process sound needs its own action. If Windows cannot copy, press **Copy invitation** again; the same one-use link remains available. On Linux, **Copy again** restores the same link even if another app replaced it.
- **Talk and listen:** separate global [mic and deafen shortcuts](docs/GLOBAL-HOTKEYS.md) and [original local cues](docs/LOCAL-CALL-CUES.md). Turning sound back on does not reopen your mic. From a participant’s [mixer](docs/PARTICIPANT-MIX-UI.md), voice and stream have independent local volume and mute controls; another listener's mix is untouched.
- **Share a window:** selectable capture and quality; isolated window sharing requires Windows 11 24H2/build 26100 or later. Unsupported systems must refuse rather than capturing the entire display. [Capture policy and actual native checks](docs/GPUI-WORKBENCH.md).
- **Make it yours:** Russian by default, saved English and light/dark options, [profile photos visible to authorized friends](docs/PRIVATE-AVATARS.md) and reduced motion. A compatible [update in the corner](docs/UPDATER-UI.md) opens details. Nothing is silently installed. [Windows control checks and their limits](docs/GPUI-VERIFICATION.md#same-byte-member-controls). You can explicitly [verify the same downloaded file](docs/UPDATER-UI.md#checking-an-already-downloaded-member-file) without downloading it again.

The GPUI call-sound switch supports its own native accessibility action even below the visible settings rows; it does not play a preview or open the microphone. [How this is tested](docs/GPUI-VERIFICATION.md#the-call-sound-switch-and-assistive-technology).

**Last completed ordinary checks before the direct-wake change:** the [two-client suite](https://github.com/paintdrip/relayhush/actions/runs/52644930244/job/162915675774) passed on `3954e05`. The [three-member suite](https://github.com/paintdrip/relayhush/actions/runs/52644930257/job/162915676495) still failed: one clear source almost disappeared at both peers before a single mixer edit, and one listener did not match the first third of a different utterance after returning. Two passing fresh speech rooms do not cancel those results.

On the preceding revision, [three fresh native group rooms passed all 19 speech turns](https://github.com/paintdrip/relayhush/actions/runs/52641022497/job/162902560271), including deliberately silent paths and 40% local gain. In the same check a sustained signal from a different speaker still dipped at two listeners. A [two-member call](https://github.com/paintdrip/relayhush/actions/runs/52641022501/job/162902560504) also lost its steady duplex check with default devices. [Exact conditions, controls and limits](docs/GPUI-GROUP-VOICE-DIAGNOSIS.md#the-original-two-member-sfu-window-and-three-independent-group-rooms). No stable voice download yet.

**What is still blocked:** isolated clients have exchanged real Opus speech and changing VP8 frames, but group and direct call tests still record out-of-bounds levels or an unmatched start of speech after resuming. A known-file control also found a cold-start fault in the virtual audio observer; it does not clear those failures. An available update must verify the same staged file, not just its published hash ([update behavior](docs/UPDATER-UI.md)). A numbered release also needs an exact redistributable Windows package, two physical Windows clients with headsets on separate networks and independent privacy/licensing review. [GPUI test ledger](docs/GPUI-VERIFICATION.md) · [controlled audio results and fixture limits](docs/GPUI-GROUP-VOICE-DIAGNOSIS.md) · [original local call cues and preference](docs/LOCAL-CALL-CUES.md) · [release gates](docs/ACCEPTANCE.md). The [native rights evidence design](docs/superpowers/specs/2026-12-30-native-rights-review-design.md) explains the remaining exact package and independent review requirements; internal binaries are not a download.

**Sound from a shared app:** only the explicitly selected process tree uses the native 10 ms stereo input. A frame that has aged out while waiting is dropped; a late stop for the previous process cannot cancel the new selection. Microphone and listener faders are separate. [Behavior and native checks](crates/media/README.md#process-scoped-application-audio-transport). This does not fix or waive the microphone tests above.

## Resource use

The [paired GPUI measurements](docs/benchmarks/GPUI-NATIVE-WAKE-RU.md) found a **74.83 MiB diagnostic Windows EXE** on both test systems, 2.62 MiB smaller than the preceding build. After sign-in, idle Settings used 64.89 MiB (Server 2022) / 72.83 MiB (2025) p95 working set. Two native Linux clients with virtual devices and Mesa used 232.27 / 229.80 MiB p95 RSS idle and 254.81 / 252.78 MiB in duplex voice (6.10 / 5.95% of one CPU core). These are separate workloads, not a physical gaming benchmark. No comparable Discord run or final voice installer size.

## For developers and administrators

Regular members should not need these steps. GPUI is now the default member interface; no renderer flag is needed. For a local text session in the **GPUI** development UI, use the tested Rust 1.101.0 toolchain and the [platform prerequisites](docs/GPUI-WORKBENCH.md):

```sh
cargo run --locked -p relayhush-server
# in a second terminal
cargo run --locked -p relayhush-desktop
```

The test server listens on loopback by default. To host a private group, see [administrator setup: server, LiveKit and coturn](deploy/README.md); do not expose the development preview to strangers or use it for sensitive calls. No turnkey public service, hardware-encoding guarantee or verified end-to-end encryption is claimed.

| Task | Start here |
|---|---|
| Build native voice locally on Windows | [Private GPUI source-build wizard](tools/voice-setup/README.md). Developer fallback, **not** a member installer or redistributable EXE. |
| Build or test the native workspace | [Architecture, packages and commands](AGENTS.md) · [native media dependencies](crates/media/README.md) · [GPUI build and checks](docs/GPUI-WORKBENCH.md) |
| Review the interface | [Design system](DESIGN.md) · [actual native screenshots](docs/gpui-screens/README.md) · [what a real call test proves](docs/GPUI-GROUP-VOICE-DIAGNOSIS.md#independent-calibrated-first-utterance-acquisition-on-the-ordinary-branch) |
| Review Windows packaging and verification | [Member MSI/portable design](docs/WINDOWS-USER-INSTALLER.md) · [GPUI source/PE audit and verified three-source Windows input](docs/GPUI-WINDOWS-SOURCE-AUDIT.md#current-source-entry-point) · [native third-party notices](docs/THIRD_PARTY.md) |
| Help with release acceptance | [Two-person Windows/WAN checklist](docs/WINDOWS-WAN-ACCEPTANCE-RU.md) · [changes](CHANGELOG.md) · [release history](docs/RELEASE-RECORD.md) |

First-party source: [MIT](LICENSE). Third-party media and renderer components have separate licenses. This is an independent project, not affiliated with Discord.
