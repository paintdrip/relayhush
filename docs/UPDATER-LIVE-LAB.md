# Isolated Windows updater runtime lab for alpha.2

**Actual hosted Windows runtime PASS (2026-12-25).** This is an opt-in validation branch, not an installer, release workflow, or production-ready claim. Run only after `v0.1.0-alpha.2` has been publicly published with its official text-preview ZIP and digest manifest, and the maintainer explicitly authorizes starting this separate lab. The ordinary main/PR CI and existing release pipeline are unchanged.

## Restricted workflow

`.github/workflows/alpha2-updater-live-lab.yml` runs exactly one standard `windows-latest` runner job (15-minute timeout), only when pushing the exact branch `alpha2-updater-live-lab` in `paintdrip/relayhush`. No PR/dispatch/scheduled trigger. `contents: read`; checkout does not persist credentials. No secrets, no native SDK build, no artifacts, uploads, releases, installations, downloaded executable invocation, Explorer launch or distribution. It pins the expected public release to `0.1.0-alpha.2` via workflow environment and independently checks the exact constant in Rust. If alpha.2 is missing, a later release supersedes it, or a native voice package becomes available unexpectedly, the lab fails closed rather than silently testing a different release. Before authorizing/pushing the branch, independently read the public release asset metadata, calculate SHA-256 and exact byte count from the public Windows text ZIP, verify both agree, and fill the literal `RELAYHUSH_UPDATER_LAB_SHA256` / `RELAYHUSH_UPDATER_LAB_SIZE` placeholders in the workflow. The live test rejects unfilled or invalid pins before any updater HTTP request.

A fresh randomly named subdirectory of the hosted runner's temporary directory is selected as `TEMP`/`TMP`. The Rust test confirms that `std::env::temp_dir()` resolves to this exact empty isolated root **before any network access**. It creates a separate dummy old installation (non-executable marker files for desktop/server and a dummy SQLite file) and asserts that neither checking nor cancellation/download/discard modifies it. The hosted runner is disposable; no files are published from this lab.

The actual ignored integration test calls the existing production updater API, with no mocks, credentials, patched endpoint, or bypass of Windows/flavor/signature gates:

1. Check from 0.1.0-alpha.1, text flavor, alpha channel. Require exact alpha.2 and `relayhush-0.1.0-alpha.2-windows-x64-text-preview.zip`.
2. Require no update for alpha.2 itself, and no matching native voice package when checking from alpha.1.
3. Actually download from the verified offer, and set its cancellation atomic on the first *positive and incomplete* transfer progress event. Require the core returns `Cancelled`, never Complete, and no owned `relayhush-update-*` staging directory remains.
4. Actually check the official checksum file and SHA-256 digests and complete the ZIP download through `download_verified`. Require the actual verification progress sequence (monotonic bytes, exact size, archive validation, completion), the expected unsigned/manual-only `VerifiedDownload`, archive size/name and isolated directory, and `signature_verified() == false`. Independently re-read the staged ZIP in bounded chunks and require the exact byte count and calculated SHA-256 equal the maintainer's release pins, in addition to the core's own official metadata/digest checks.
5. Explicitly discard the staged ZIP, verify no staging files remain and the dummy old installation/SQLite bytes are unchanged. The test does not extract, launch, execute, apply, or open anything from the downloaded archive.

The lab logs only fixed PASS markers (no dynamic download URLs or signed CDN parameters). A pass establishes real Windows runtime release discovery, digest/ZIP verification, deterministic cancellation and cleanup, flavor/version rejection, and no updater installation actions for that exact public artifact. It is not a physical installation test, user-device test, Authenticode verification, independent client provenance verification, real voice update, or signed transaction test. The unsigned/manual-only gate remains.

## Reproduction

Offline fixture checks (no HTTP on any platform):

```sh
cargo test -p relayhush-updater --locked --test updater_live_lab
```

The ignored live case compiles alongside the fixtures and refuses any non-Windows-x64 runtime before reading environment or making a request. To reproduce **after authorization and public alpha.2**, in an isolated disposable Windows x64 environment, provision a fresh local temp root, set `TEMP`, `TMP`, `RELAYHUSH_UPDATER_LAB_TEMP` to it, and set `RELAYHUSH_UPDATER_LAB_EXPECTED=0.1.0-alpha.2`, `RELAYHUSH_UPDATER_LAB_RUN=approved-public-release`, and set the independently established lowercase 64-digit `RELAYHUSH_UPDATER_LAB_SHA256` and decimal `RELAYHUSH_UPDATER_LAB_SIZE`. Then run:

```powershell
cargo test -p relayhush-updater --locked --test updater_live_lab official_alpha2_manual_update_runtime -- --ignored --nocapture --test-threads=1
```

Do not use a real installation or database as the fixture root. If network I/O blocks, the production timeout and hosted job timeout bound execution; cancellation is intentionally exercised between real response-stream reads, not by manufacturing network delays. No live result is claimed until this exact job has completed and its fixed PASS markers have been observed.

Sources: [GitHub Actions workflow syntax](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax), [GitHub REST releases and release assets](https://docs.github.com/en/rest/releases/releases), [updater core](../crates/updater/README.md).

The observed official public text ZIP is 8,181,221 bytes, SHA-256 `fb617e08309e994b107e3022e3a7a6e01c77e6d18cc9e44e04ab169285b94a5f`, matching the official release asset digest shown on GitHub and downloaded SHA256SUMS.txt. The actual workflow now pins these exact values. [Release record](RELEASE-RECORD.md).

## Observed actual runtime (2026-12-25 19:16 UTC)

[Hosted run 51834952536](https://github.com/paintdrip/relayhush/actions/runs/51834952536), job `160252170884`, exact lab commit `54e6801d310f1bf2c933b46f12777b41a3013fd1`: **success**. Five offline fixture tests first passed, one live case ignored as intended; then the explicit live case ran in the isolated hosted Windows x64 environment and passed in 1.86s. The actual alpha.2 updater library used the version parameter `0.1.0-alpha.1` for the older-release check; the old alpha.1 executable itself has no updater. Actual network requests targeted the official public release, not mock fixtures. Exact observed fixed markers:

```text
PASS updater.live.isolated-windows-x64
PASS updater.live.exact-public-alpha2-offer
PASS updater.live.no-downgrade-or-voice-mismatch
PASS updater.live.midstream-cancel-and-cleanup
PASS updater.live.official-sha256-manifest-and-zip
PASS updater.live.independent-exact-release-rehash
PASS updater.live.unsigned-manual-only
PASS updater.live.discard-and-old-install-preserved
PASS updater.live.complete-no-execution-or-installation
```

The full download matched the exact independently pinned public 8,181,221-byte SHA-256 `fb617e08309e994b107e3022e3a7a6e01c77e6d18cc9e44e04ab169285b94a5f`. Cancellation followed a real positive partial transfer; no staging directory remained. Verified ZIP was discarded after rehash; dummy old desktop/server/SQLite sentinels remained byte-identical. No artifacts uploaded, no install or downloaded executable invocation, no physical user PC, device/call/GPU/game test and no client-side signature/provenance verification. No repeat lab or release. The reproducible harness is retained, but do not push the trigger branch or re-run without an explicit new approval.
