# Changelog

## 0.1.0-alpha.1 (development alpha)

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
