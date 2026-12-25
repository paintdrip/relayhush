# Release gate

Status: development alpha. Do not mark the project finished or stable solely on automated checks. A public source-only alpha can be published after automated checks. Native SDK binary distribution and any stable/signed release remain blocked by the applicable gates below. An independently audited text-only diagnostic archive is a different scope and must visibly state calls are unavailable.

## Automated
- [x] Deterministic core, auth and stale route/lease tests; actual TCP integration.
- [x] Genuine Linux native SDK compilation, link, synthetic PCM/video sink tests and strict lint (see ACCEPTANCE for exact result and date).
- [x] Windows native platform adapter cross-check (GNU target only).
- [ ] Windows MSVC full native feature CI (see actual GitHub Actions runs). Clean Windows client installation/exit is a separate physical gate.
- [ ] Local real compressed two-client SFU media test (blocked: local SFU server startup `netlinkrib: operation not permitted`). Rerun on ordinary authorized host, don't disable isolation to force it.
- [ ] Verified real separate-network relay and direct selected ICE pair, sticky SFU group 3–8, privacy and revocation tests including peer swap and expiry after device/connection failures.

## Physical and performance
- [ ] Two physical Windows hosts, distinct networks and real audio/graphics devices, app and window capture consent, closure and source re-use, actual hardware encoding selection and decode acceptance, AEC/noise and device tests.
- [ ] Game HUD compatibility (no injection or memory access), PTT transitions and overlay overhead; exclusive fullscreen documented fallback.
- [ ] Measured process-tree RSS/commit, CPU, GPU/VRAM, bandwidth, disk/install size, p95 mic-to-ear and per-frame game metrics on fixed hardware; no invented targets.

## Product, deployment and distribution
- [ ] Verify the now-implemented profile/RTC adaptation, process-scoped app audio, configurable hotkeys and richer private UX on physical/native devices. Implement/validate actual packet-producing hardware encoding, tunable software DSP/per-user gain (not exposed by pinned SDK), seamless direct-to-SFU handoff, client authenticated E2EE, account recovery; or explicitly agree to reduced feature scope with owner before describing product as complete.
- [ ] Public registration/abuse limits, token/session recovery/revocation, authenticated participant ejection on actual SFU, secure reverse-proxy and support docs.
- [ ] Full dependency/codec/binary notice and SBOM audit, including statically linked LGPL FFmpeg in the pinned native SDK; corresponding source and relinking/compliance path before any native binary upload. Sign installer/package and update manifests, checksums and verified rollback. No auto updater until signature verification.
- [ ] GitHub repo created/accessible, push/PR/CI green and owner-authorized release scope. Do not tag an untested preview as stable.
