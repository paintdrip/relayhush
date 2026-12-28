# Changelog

## 0.1.0-alpha.3 — native media development preview

- Authenticated private TURN conversations, actual two- and three-client SFU audio and remote screen delivery tested in isolated hosted virtual devices. Explicit microphone, output, screen and friend-revocation paths; final-frame fix.
- Redesigned native desktop with Russian-first and English UI, persistent dark/light appearance, separate background Windows mic/deafen shortcuts and four original local sounds.
- Private profile avatars with peer-visible changes/reset; original outline icon family, focus/hover transitions, true-pending skeletons and persistent reduced-motion option.
- Double-click source-build wizard for Windows: offline prerequisites, explicit network permission, private compilation, bounded local log and separate verification/launch.
- Source-built voice user path on Windows and a separately audited portable text-only ZIP. Stable/physical/stock-linked native binary gates remain open. [Detailed acceptance and setup](docs/ALPHA-3-REPORT-RU.md).

## 0.1.0-alpha.1 (development alpha, 2026-12-25)

- Native Rust desktop, real HTTP private spaces, SQLite persistence, invitation and bearer authentication.
- Optional native WebRTC voice via separately selected SFU or private relay/direct peer route. Explicit consent with per-peer route generation, scoped time-limited leases, bounded RTC operations and fail-closed intent cancellation.
- Windows WGC pre-bound source and own-window HUD preview, selected-only software screen transport and explicit remote viewing with bounded frames. Independent cancellation guards. No hardware-encoding or performance claim.
- Native synthetic PCM/video source/sink tests, two real TCP control clients, server and policy regressions, strict lint, Windows-platform cross-check. Real SFU connection failed in restricted loopback lab because netlink startup is denied; Windows physical and WAN acceptance are not complete.
- No production release, signed update or public deployment. See docs/ACCEPTANCE.md and docs/RELEASE-GATE.md.

### Expanded alpha checkpoint
- Exact-ID friends and direct messages, accept/revoke/block, distinct text and voice channels; existing SQLite migration preserved history. DMs peer-only while SFU eviction unavailable.
- Real RTC quality plans/observations and same-source republish; explicit Windows Media Foundation probe, strict hardware-only refused unless supported and measured, CPU fallback capped 720p30. Separate consented Windows process tree audio and explicit remote app-audio subscription, bounded queues.
- Configurable global Windows hotkeys and PTT transitions, actual call HUD and hide/position preferences, nonsecret UI preference persistence, background operation and explicit stop safeguards.
- Final expanded verification 73 native all-feature tests, one ignored network lab; strict lint; native voice available as source; separate Windows text-only preview requires hosted package gate.

### Published alpha and later verified SFU lab
- Public prerelease with complete original source and audited Windows x64 text-only portable ZIP, no public voice SDK binary, no signed updater. All hosted Windows/Linux CI green; independent public checksum and notice verification in [release record](docs/RELEASE-RECORD.md).
- Later [same-host synthetic actual compressed Opus SFU lab](docs/SFU-LOOPBACK-LAB.md) passed, added separate workflow and reproducible test; no modification of the released tag/assets, no physical or WAN testing claim.
