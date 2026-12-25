# Relayhush Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: use superpowers:executing-plans or superpowers:subagent-driven-development. Use checkbox steps.

**Goal:** progressively prove and deliver independent native communication software.
**Architecture:** authenticated API + native UI, common state and media adapters, external self-hosted SFU/TURN.
**Tech stack:** Rust, egui/eframe, Axum/Tokio, SQLite, libwebrtc/LiveKit candidate.
**Spec:** docs/superpowers/specs/2026-12-25-relayhush.md.

## Global constraints
No game injection, no fake media, E2EE or performance claims, no silent capture widening. Direct ICE only with mutual opt-in; use relay when not. Windows 11 x64 primary; Linux experimental. Retain explicit acceptance gates.

## Review focus
- expired/reused invite or wrong member token rejected.
- consent changed or peer disappears; rejoin cannot leak direct ICE.
- mute/deafen/hold-to-talk release cannot leave mic live.
- stream source closed, denied or switched; stale frames discarded.
- UI is responsive when networking or devices fail.

### Task 1: state and policy (core)
- [ ] Add failing tests `route_requires_consent`, `capture_does_not_widen`, `ptt_fails_closed`, `quality_preserves_audio` in crates/core/tests/policy.rs; contracts in source public API: Route, CallPolicy, CaptureSession, VoiceGate, QualityProfile.
- [ ] Run `cargo test -p relayhush-core`; verify unimplemented policy red.
- [ ] Implement finite states and bounded validation. Keep fail-closed defaults.
- [ ] Run tests; commit.

### Task 2: authenticated chat/signaling server
- [ ] Failing API/DB tests: invalid access denied, only member sees history, one-use invitation, duplicate/expired signaling rejected, call membership authorized.
- [ ] Run before implementation. Define wire schema with core DTOs and typed IDs; SQLite storage, cryptographic session and invite tokens, room permission checks, bounded messages and event retrieval. Add authenticated local server with TLS deployment constraints.
- [ ] Run isolated integration tests against real server, commit.

### Task 3: desktop and media transport
- [ ] Failing tests for UI controller async request lifecycle, mute gate and route selection; measure blank/idle UI separately from media.
- [ ] Implement native app that creates/joins real spaces, sends and displays messages, surfaces backend errors. Run two real clients against server tests. Probe native RTC dependency before selecting media implementation, prove duplex on available lab endpoints; honestly mark missing physical multi-network tests.
- [ ] Integrate actual media source/receiver via verified API; SFU room, TURN relay policy, direct signaling, device changes, and capture are distinct milestones. Write loopback tests first and document test data limits.
- [ ] Add target selection, bounded quality, noise/echo pipeline, hotkeys, overlay only against appropriate OS; test failure cases. Never fake controls or imply unsupported functionality.
- [ ] Run complete suite, commit.

### Task 4: packaging and acceptance
- [ ] CI format/lint/test/build on Windows/Linux, package portable archive, sizes and checksums, third-party notices and SBOM with release candidate. Build clean-Windows test, on-device checklist and performance methodology; no unsigned auto-updater.
- [ ] Final whole branch review; fix blocking findings with RED→GREEN; verify via entrypoints. Stable only after physical and real-network gates, otherwise document blocked prerelease.
