# Release gate

Status: development alpha. Do not mark the project finished or stable solely on automated checks. A public source-only alpha can be published after automated checks. Native SDK binary distribution and any stable/signed release remain blocked by the applicable gates below. An independently audited text-only diagnostic archive is a different scope and must visibly state calls are unavailable.

## Automated
- [x] Deterministic core, auth and stale route/lease tests; actual TCP integration.
- [x] Genuine Linux native SDK compilation, link, synthetic PCM/video sink tests and strict lint (see ACCEPTANCE for exact result and date).
- [x] Windows native platform adapter cross-check (GNU target only).
- [x] Actual hosted Windows MSVC full native feature tests (70 + one intentional ignored external lab), strict Clippy, compiled native application and self-check: [PR CI 51822273791](https://github.com/paintdrip/relayhush/actions/runs/51822273791).
- [ ] Physical clean Windows client installation/exit remains separate.
- [x] Local actual compressed two-client synthetic Opus SFU transport (same hosted Linux system, strictly isolated TEST-NET namespace, distinct token auth, two decoded spectra plus RTP counters): [CI run 51823143265](https://github.com/paintdrip/relayhush/actions/runs/51823143265). Earlier restricted netlink and all-loopback failures retained. Real separate-network tests remain a different mandatory gate.
- [ ] Verified real separate-network relay and direct selected ICE pair, sticky SFU group 3–8, privacy and revocation tests including peer swap and expiry after device/connection failures.

## Physical and performance
- [ ] Two physical Windows hosts, distinct networks and real audio/graphics devices, app and window capture consent, closure and source re-use, actual hardware encoding selection and decode acceptance, AEC/noise and device tests.
- [ ] Game HUD compatibility (no injection or memory access), PTT transitions and overlay overhead; exclusive fullscreen documented fallback.
- [ ] Measured process-tree RSS/commit, CPU, GPU/VRAM, bandwidth, disk/install size, p95 mic-to-ear and per-frame game metrics on fixed hardware; no invented targets.

## Product, deployment and distribution
- [ ] Verify the now-implemented profile/RTC adaptation, process-scoped app audio, configurable hotkeys and richer private UX on physical/native devices. Implement/validate actual packet-producing hardware encoding, tunable software DSP/per-user gain (not exposed by pinned SDK), seamless direct-to-SFU handoff, client authenticated E2EE, account recovery; or explicitly agree to reduced feature scope with owner before describing product as complete.
- [ ] Public registration/abuse limits, token/session recovery/revocation, authenticated participant ejection on actual SFU, secure reverse-proxy and support docs.
- [ ] Full dependency/codec/binary notice and SBOM audit, including statically linked LGPL FFmpeg in the pinned native SDK; corresponding source and relinking/compliance path before any native binary upload. Sign installer/package and update manifests, checksums and verified rollback. No automatic installation until signature verification. An unsigned artifact may only be explicitly downloaded/verified into a separate temporary directory, followed by user-managed manual backup/install/rollback.
- [x] Public GitHub source and limited text-only unsigned alpha: exact verified main CI and public asset/checksum/notice verification ([release record](RELEASE-RECORD.md)). Native binary and stable distribution remain blocked. Do not tag an untested preview as stable.

## Alpha.2 additional gates
- [x] Actual Linux native text screenshots in EN/RU and sign-in/chat, with runtime hashes and exact provenance (not mockups); compact 760×520 and composer keyboard interaction observed. [Evidence](screenshots/README.md). Physical Windows/DPI/screen-reader certification remains separate.
- [x] Local Linux default 100 / native 111 tests (+ one intentional SFU ignore), strict Clippy, scoped updater adversarial metadata/digest/ZIP/cancellation/rollback fixtures; 30 Python policy tests, actual 225-package Windows-target notice pack and native refusal. [Acceptance](ACCEPTANCE.md).
- [x] Hosted Windows/Linux full tests and optimized Windows text-only PE package with revised exact notice graph: PR 51831737097, main 51833066858.
- [x] New public tag v0.1.0-alpha.2 after green CI, exact public tag/source tree/digest labels and ZIP/PE/notice contents independently verified; official OIDC/SLSA provenance verified in hosted CI for all three assets before draft/publication and re-download. Do not modify previous tag/assets. [Release record](RELEASE-RECORD.md).
- [ ] Physical Windows startup, language switching, notification, download and manual installation/rollback on a clean normal-user machine; not inferred from hosted CI. Signed automatic updater absent until trustworthy key/provenance and production transaction are implemented.

- [x] Actual isolated hosted Windows updater runtime lab: [run 51834952536](https://github.com/paintdrip/relayhush/actions/runs/51834952536) verified official check, real cancellation/download/ZIP+digest, exact rehash, discard and preserved dummy old install. This is **not** a physical install or one-click apply gate. [Evidence](UPDATER-LIVE-LAB.md).


## Alpha.3: source media preview, plus separately scoped text-only portable ZIP
The final publish job re-runs the application-mediated duplex TURN/DM and joined SFU audio/video paths, three-party and selected Windows capture evidence, global Windows hotkeys, an independent measurement of the four original local audio cues, real native appearance changes across restarts, the extracted source-package Windows build, native/default builds and the narrow text-only distribution audit. The release runs the same provenance verifier before publishing, on its draft downloads and once more on the public downloads. The result is a prerelease, never an assertion of physical/game/WAN or unsigned self-update acceptance. [Current results and practical first-call steps](ALPHA-3-REPORT-RU.md).
