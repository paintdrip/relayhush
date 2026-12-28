# Relayhush

Native Rust desktop communications for private gaming groups. Windows 11 x64 is the target; Linux is experimental. Do not equate compilation or simulation with physical media verification.

## Layout
- `crates/core`: UI-independent room, call, privacy and quality state.
- `crates/server`: authoritative authenticated signaling, invite-only spaces and persisted chat.
- `crates/desktop`: egui native app; performs no network or disk waits on UI thread.
- `crates/media`: WebRTC integration and platform capture/audio.
- `crates/updater`: bounded official GitHub alpha discovery, explicit Windows x64 ZIP verification/staging; no installer or execution.
- `deploy`: self-host instructions, local and production constraints.
- `docs`: design decisions, acceptance matrix, limits, measurements.

## Commands
`cargo fmt --all -- --check`; `cargo test --workspace --locked`; `cargo clippy --workspace --all-targets --locked -- -D warnings`; `cargo build --workspace --release --locked` (as crates become members). See README for the actual implemented commands and feature flags. Commit lockfile; no hardcoded production secrets.

## Required process
Read this file and docs before changes. Work test-first; reproduce failures, verify full suite; update this file, README and acceptance matrix with evidence. No game injection, hooks, game memory access, automatic capture widening, silent downgrade, or unverified E2EE claims. No separate paid services or publishing without authorization. Native device tests are explicit gates.

## Primary technical sources
- https://docs.rs/eframe/0.31.1/eframe/
- https://docs.rs/axum/latest/axum/
- https://github.com/livekit/rust-sdks
- https://github.com/livekit/rust-sdks/blob/3e9c6ef/libwebrtc/src/peer_connection_factory.rs
- https://docs.livekit.io/transport/media/pre-encoded/
- https://docs.livekit.io/transport/encryption/
- https://learn.microsoft.com/en-us/windows/apps/develop/media-authoring-processing/screen-capture
- https://learn.microsoft.com/en-us/samples/microsoft/windows-classic-samples/applicationloopbackaudio-sample/
- https://datatracker.ietf.org/doc/html/rfc8445
- https://datatracker.ietf.org/doc/html/rfc8656
- https://datatracker.ietf.org/doc/html/rfc8828

## Implemented alpha build commands
- Local text: `cargo run -p relayhush-server --locked`, `cargo run -p relayhush-desktop --locked`.
- Native media: `cargo test --workspace --all-features --locked`, `cargo clippy --workspace --all-targets --all-features --locked -- -D warnings`; `cargo build -p relayhush-desktop --features voice --release --locked`. See `crates/media/README.md` for exact Linux Clang/GLib requirements and SFU lab. Windows MSVC uses upstream static CRT build flag.
- Windows platform module: `crates/platform`; local no-network smoke `cargo run -p relayhush-platform --example local_capture_smoke --locked`. No actual device tests claimed.
- `deploy/README.md`: isolated deployment; no public service readiness. `docs/ACCEPTANCE.md` lists remaining gates. CI diagnostic preview only (no stable or signed release).
- Media workers hold gates independent of render thread; /call/heartbeat, /leave, /signal are lease-bound, direct consent is route-epoch scoped. Do not regress stale peer/lease or render stale frames on stop.

## Expanded alpha stage
- `crates/appaudio`: explicit Windows WASAPI process-tree loopback, bounded fresh 48k stereo PCM. Process choice never inferred from window or fallback. Revoke source and app-audio permit before stop; no protected/full-desktop capture.
- `crates/platform/src/encoder_probe.rs`: hardware-only MF capability/type negotiation, not encoded frame producer. No hardware success claims. `examples/hardware_probe.rs`, `crates/appaudio/examples/local_audio_smoke.rs` are device lab commands, not physical proofs.
- `crates/media/src/quality.rs` / `health.rs`: optional real SDK RTC stats and profile recommendations. Only republish same active user-authorized feed; revoke feed independent of command queue on stop, no auto widen. Account/channel/friend relation ACL in server. DMs peer-only until SFU eviction.
- `crates/desktop`: non-secret persisted preferences via eframe; independent hotkey polling only configured keys. Any PTT mode toggle forces mute. Never persist bearer/TURN creds or raw media. Hidden preview continues only while explicit remote feed valid. Active voice-room/destination label independent of current chat channel.
- Official platform process audio: https://learn.microsoft.com/en-us/samples/microsoft/windows-classic-samples/applicationloopbackaudio-sample/ ; MFT: https://learn.microsoft.com/en-us/windows/win32/api/mfapi/nf-mfapi-mftenumex ; https://learn.microsoft.com/en-us/windows/win32/medfound/asynchronous-mfts ; SDK backend preference: https://docs.rs/libwebrtc/0.5.2/libwebrtc/rtp_sender/enum.VideoEncoderBackend.html .

## GitHub and binary distribution
- Public native voice SDK binaries are blocked pending pinned WebRTC/FFmpeg LGPL redistribution compliance and complete notices. CI may compile/test native media on hosted Windows/Linux but must not publish linked SDK artifacts. See `docs/THIRD_PARTY.md`. A narrow separately audited text-only alpha may be distributable; never imply it supports voice. Source prerelease is not stable.
- README screenshots in `docs/screenshots/` are actual Linux desktop captures; keep their provenance and checksums current if the UI changes. No credentials or real-user data in demos. Original project mark: `docs/assets/relayhush-mark.svg`.
- CI syntax and release references: https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax ; https://cli.github.com/manual/gh_release_create .

- Text-only distribution scripts: `scripts/build_and_verify_text_pe.ps1`, `scripts/smoke_text_package.py`, `scripts/verify_pe_imports.py`, `scripts/collect_notices.py`, unit tests `python -m unittest discover -s scripts -p "test_*.py"`. Exact Windows review graph and upstream notice hashes are pinned; fail closed on mismatches. Only text preview and source ZIP may be published after all CI checks. The release job creates a prerelease and re-downloads SHA256 assets; it never replaces an existing version.

- Independent actual compressed media lab: `docs/SFU-LOOPBACK-LAB.md` and `SFU compressed loopback lab` workflow on `rtc-network-lab`; actual isolated same-host synthetic media and codec stats only if job succeeds. No native binary uploads, no credentials or private device activity, no WAN or physical proof.

- Actual same-host synthetic SFU Opus transport passed 2026-12-25 on [hosted isolated TEST-NET run 51823143265](https://github.com/paintdrip/relayhush/actions/runs/51823143265), distinct JWT auth + wrong signature rejected, two decoded spectra and correlated RTP stats, no raw logs. Preserve this distinction from all outstanding physical and WAN gates.

- Published alpha tag/assets are immutable by workflow policy; release verification recorded in `docs/RELEASE-RECORD.md`. Do not replace v0.1.0-alpha.1 or republish the same tag. New release requires an explicit new version, criteria and authorization.

## Alpha.2 usability/update boundaries
- Native `crates/desktop/src/theme.rs`, `i18n.rs`, `update_ui.rs`: readable native workspace, persisted RU/EN and startup-update choice, localized platform HUD. Keep active RTC destination and stop/mute controls visible independently of chat selection. Do not lose captured-source consent or stale-event guards in styling work. Dynamic server messages and identifiers are not translated by pretending they are UI labels.
- Updater only contacts official `paintdrip/relayhush` GitHub API/release CDN over HTTPS; semver prerelease, correct x64 build flavor, bounded metadata and ZIP with asset-digest + manifest + actual SHA-256. Only download on explicit user action; no automatic installation or helper process until independently verified signing/provenance and safe transaction. Never treat SHA as publisher authentication. No credentials in preferences or update logs.
- Run updater deterministic fixtures (`cargo test -p relayhush-updater --locked`) and workspace default/native checks; Windows package gate must verify newly pinned exact graph and notices. [Updater core](crates/updater/README.md), [UI](docs/UPDATER-UI.md), [GitHub releases API](https://docs.github.com/en/rest/releases/releases), [asset digest](https://docs.github.com/en/rest/releases/assets), [Windows safe filenames](https://learn.microsoft.com/en-us/windows/win32/fileio/naming-a-file), [SemVer](https://semver.org/), [egui 0.31.1](https://docs.rs/egui/0.31.1/egui/), [Serde defaults](https://serde.rs/attr-default.html).
- Next version is 0.1.0-alpha.2, distinct new prerelease; preserve alpha.1 assets exactly. Source/Windows text-only package only, native SDK redistribution remains blocked. The separate one-shot no-FFmpeg exploration is not part of this branch.

- Release provenance: the pinned official GitHub `actions/attest` keyless action signs the exact alpha.2 archives and checksum list only in the main publish job. `scripts/verify_release_provenance.sh` enforces official cryptographic verification, exact workflow/ref/source and signer commit, issuer, immutable repository/owner IDs, trigger and verified transparency timestamp. Do not equate this hosted check with a client-side verifier; one-click safe installation remains explicitly gated. See [provenance](docs/UPDATE-PROVENANCE.md) and [official GitHub verifier](https://cli.github.com/manual/gh_attestation_verify).

- Isolated alpha.2 updater live lab branch: `alpha2-updater-live-lab` only, Windows standard runner, read-only public release data, no artifacts/publish or downloaded EXE execution. See `docs/UPDATER-LIVE-LAB.md`. Do not push/start it until the expected public alpha.2 release is visible and the maintainer explicitly authorizes the run. Main/PR/release behavior stays unchanged.

- One-click apply is deliberately unfinished: [report and exact future gates](docs/ONE-CLICK-APPLY-REPORT.md). Do not invoke downloaded binaries or apply a merely integrity-verified ZIP. Managed install and rollback are separate milestones after an audited runtime provenance verifier.

- Exact alpha.2 hosted updater runtime lab passed on run 51834952536. Preserve workflow/reproduction in the repository, but its exact trigger branch is isolated and must not be re-pushed/re-run absent new authorization; evidence PR must use a different branch. Do not republish v0.1.0-alpha.2.

- Isolated native SDK candidate on `media-native-sdk-20261228`: [verification notes](tools/native-sdk/README.md). Chromium's DEPS-pinned compiler/linker/GN/ninja remain build inputs. Separately require official image-installed LLVM 20.1.8 inspectors at canonical Program Files/LLVM/bin, exact x64 PE/version/SHA, real COFF positive/negative fixture, no stderr diagnostics, and unchanged inspector bytes; neither source compilation nor archive/member/symbol/notice/map/import/media tests may be skipped. No SDK or native EXE artifacts/distribution until independent licensing, provenance and release gates are satisfied.

- Native candidate additionally removes the unresolved G.722 implementation from the pinned upstream encoder/decoder factories and GN links, not merely the application UI. Expect fail-closed actual graph/member/symbol/notice/map/import and sender/receiver capability checks; device-free native same-host decoded Opus RTP with isolated host ICE is separate from application/SFU acceptance. Capture exact GN/Cargo/server evidence for independent source audit; no candidate upload or release. See [native SDK source review](tools/native-sdk/README.md).

- The final native map verifier must use the exact fresh Cargo artifact JSON/target root, identify the locked WebRTC Rust rlib, prove a unique byte-identical codec_vendor.obj member with llvm-ar, and prove any exact anonymous local CodecList signature from actual COFF raw+demangled output. Never permit a broad AVCodec or libwebrtc_sys prefix exemption or treat prior PE bytes as the final application. See [sealed map follow-up](tools/native-sdk/README.md#sealed-windows-link-and-exact-rust-bundle-follow-up).

- Final v0.2.0 native candidate has source-only one-shot hosted workflow on refs/heads/media-native-final-20261228 and separately attested source-only reviewer ref media-native-review-20261228. Do not create either ref or trigger until explicitly authorized. Preserve exact frozen original/staged source/locked feature/SDK/archive/PE and runtime evidence; at most one typed public JSON evidence artifact, no binary/cache/upload. Review keyless record binds actual run/commit/both EXE and package digests and cannot waive actual missing evidence. Local verified ZIP only, separate owner-approved restricted draft/production provenance. See [final candidate/review contract](tools/native-sdk/README.md#exact-frozen-v020-candidate-and-independent-review-rendezvous-source-only-contract).

- Native factual reference pin changes use distinct immutable refs/heads/media-native-reference-review-20261228 keyless source-only lane, not final legal approval; validate only intended G.722 deletion and actual initial graph/SDK/PE/notice/source hashes, rerun independent collector on same held bytes with explicit authenticated delta and prior inventory. Actual reviewed component-dispositions must come from that signed data record (pre-freeze proposed map is not admission). One original typed JSON artifact only; post-delta evidence typed stdout, no extra artifact. Require exact final flavor self-check markers and final separate real local member MSI/portable gate after independent package review. No transfer or workflow start before explicit authorization.

- Final Windows linker provenance requires actual selected MSVC link.exe support for /LINKREPROFULLPATHRSP and private actual input reports for both native desktop/server, canonical installed-library SHA/size and unique map runtime alias/member proof. Export only typed relative toolchain metadata, never raw report paths or copied kit/CRT files. Raw RTC sockets on hosted Windows are not run without independently proven isolation; candidate address filtering is not isolation. Compile all media tests, execute exact reviewed no-network source/track/capability tests, keep actual Windows transport/full app gates blocked until a verified isolated harness exists. No firewall changes or network fallback.

- G.722 source exclusion leaves exactly two independently reviewed RFC3551 static protocol data identifiers in the pinned SDP parser/constant member, not the codec implementation. Require exact pinned source/member + actual LLVM matching data-only kind/demangle, only known static payload picker U reference, and all three unique byte-identical actual bundled objects before exact map classification; never broad-string allowance. Full GN JSON wildcard direct deps traversal must exactly match separate recursive production text set and screen active sources/public headers/inputs. R2 native build/graph/member/notice facts are measured but no archive final approval or app/runtime. Source-only correction requires separate explicit r3 verification.

- Authorized r3 isolated preliminary SDK-only ref media-native-preliminary-20261228-r3 runs exact noG722 source build and reviewed passive data/full GN closure guard only after actual cheap Windows fixture PASS; stop before Rust/app/RTC. Independent auditor e30f75df… full GN query; bounded reconstructed typed factual logs only, no Actions artifact or native transfer.
