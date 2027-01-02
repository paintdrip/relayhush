# Windows prepared source preflight — 2027-01-02

**Observed failure; no updated expected model, PE, package, reviewer,
distribution or release approval.** Ordinary first-stage icon integration
on top of the existing voice recovery base did not reach actual application
build. This note records an independent diagnostic and the safe next
steps, not a bypass or modification of the historical model.

## Reproduced red

[Run 53225929805](https://github.com/paintdrip/relayhush/actions/runs/53225929805)
completed its separate inert linker/stock member/MSI terms rehearsal
successfully (job 164827422965). Both ordinary application jobs,
[Windows 2022](https://github.com/paintdrip/relayhush/actions/runs/53225929805/job/164828429058)
and [Windows 2025](https://github.com/paintdrip/relayhush/actions/runs/53225929805/job/164828429091),
failed at step 6 before the application's PE, license inventory, runtime,
shader, or contained media checks. The recorded 2022 exit code was
`FAIL_GPUI_ORDINARY_BOUNDED_FINAL_VERIFIED_GPUI_SOURCE_AND_SEPARATE_WINDOWS_EXPECTATION_REQUIRED`.
The original child diagnostic was not available publicly. Later steps were
skipped, so the inert success is not a successful ordinary member build.

On Linux, using the exact first-stage commit
`eaa9dd4c70649d609e0cc0773b928ed789bbedf6`, the unmodified
`prepare_gpui_member_sources.prepare` transformed the three exact
cache-verified original upstream archives and produced the expected
source stage. Independently calling the unmodified
`gpui_candidate_sources.seal` then failed with the original error:

    actual application Cargo.lock differs; re-audit exact final feature scope

The same exact failure was observed on the independent Chrono change
`15494fe20ab4ade634304d3636a53099b3eea506`.
This establishes a sufficient deterministic blocking cause on those
sources; it does not establish that the suppressed original Windows
exception had no additional cause. The stage-1 icon commit did **not**
change the lock itself.

| Source identity | Canonical Cargo.lock SHA-256 | Prepared Cargo.lock SHA-256 |
| --- | --- | --- |
| checked-in expectation | `383bbc102289303d4c96ccf039965779511d0557fccc1b1fcfb2dda9c4d6f4a8` | `5c2b46dc2f0eb0addf8cfb3e84c1d830db09baafc140c9b85f3b3140358b073a` |
| voice recovery (tag 0.2.0.2), stage 1 eaa9dd4 | `c3b493eddc2d65781bc732766f34496d975f4b0d67d27780a44c71efd428057f` | `41e3c37e9ba640a08daa8aad0325f713713d4de0bc7beac388df7811864c0e66` |
| 15494fe with direct Chrono edge | `7fa8c088224bf1dbba6695952313fc0775722f381fff560c0f88d26927a6b9f1` | `abfb2d7a5582af22869ea2395c38aed6009fb225c9b45f7682f39bd9f3d83eae` |

The immutable `gpui_candidate_sources.EXPECTED` and
`gpui-prepared-source-model.json` were not updated.

## Independent query-only inventory

Using the tracked query-only Windows-host adapter from
[GPUI-WINDOWS-SOURCE-AUDIT.md](GPUI-WINDOWS-SOURCE-AUDIT.md), pinned
Rust/Cargo 1.101.0, an isolated cache with locked registry originals,
and the actual complete prepared source inventory on both revisions,
the result for each was:

- 433 registry packages, 8 workspace packages, 3 verified modified
  upstream packages. No added or removed registry identities.
- Identical target, qualified feature scope, toolchain commit, workspace
  rows and full modified source rows.
- Every registry row exactly matches the historical modeled graph except
  the feature field of `windows 0.62.2`:
  `Win32_Devices_FunctionDiscovery` and
  `Win32_Media_Audio_Endpoints` added, no feature removals.
  Source/archive checksum, license/notice and provenance fields match.
- Both explicit blockers remain: compiler override used for query-only
  host modeling, and Linux host instead of actual Windows.

The raw modeled canonical JSON hashes are
`4bea5ae43155286b60cc02817e23ac92fc3ff4dbe4431095a70ca967ab38ec7b`
for eaa9dd4 and
`e0bd1f21d0d93bfd940d0b9a0bbf4e93c238bd09208078c415f844dd7028fdb7`
for 15494fe. A separate non-selected prospective model was independently
derived for 15494fe via the existing `gpui_expected_inventory.py model`
command; canonical SHA
`d73c4cb2e2f83b33e0853394a2b902b9a335c81c1ff7ff29208686b4eb9bcfbd`.
These are diagnostic identities for these exact historical snapshots;
they are **not** replacement expected values for the final integrated tree.

### Direct dependency facts

The voice recovery commit
[`0c50f5d`](https://github.com/paintdrip/relayhush/commit/0c50f5da0ffff5f65174d32a9fc7f5f063bcb784)
adds a direct optional locked rustls 0.23.49 dependency under voice,
with explicit `std` and `aws_lc_rs` features, disables defaults for
that direct edge, and uses the documented CryptoProvider initialization
without disabling TLS verification. This was in the old modeled registry
graph transitively. Its two Cargo feature-instance groups remain exactly
unchanged (AWS-LC+ring+logging/std/tls12, ring/std/tls12); the original
archive SHA remains
`4f50569e424c72a5b49c9f321ca3ecde65f8eb362d4e4c97d651575eb6bec11f`,
and all original Apache/ISC/MIT notice hashes match the old rows.
No independent legal conclusion or cryptographic review is asserted.

15494fe adds a direct locked Chrono 0.4.46 dependency with `clock`
and defaults off for local chat timestamps. The unified graph already
contained that version and clock feature, so its original full feature
row and notice hashes remain identical. Archive SHA
`5431821880927e54cba8ee9780c01a498b96e7ae3e8fc9916bdd85c073c1e8cb`,
declared MIT OR Apache-2.0. The later source-only scope narrowing makes
Chrono optional for GPUI, so the historical no-default-features text graph
no longer selects it while the default GPUI and stable graph remain identical.
See [the exact ordinary graph evidence](2027-01-02-ordinary-direct-edge-review.md#feature-scope-narrowing).
The original pinned registry archive and prior evidence are unchanged.

The Windows platform manifest separately selects the endpoints and
device-property interfaces for the explicit microphone level test.
Even though the model shows only two additional actual unified flags,
this can change compiled bindings/linked native input; same registry
package count is insufficient for real PE/source/rights evidence.

References: [Cargo dependency selection](https://doc.rust-lang.org/cargo/commands/cargo-tree.html),
[Cargo metadata](https://doc.rust-lang.org/cargo/commands/cargo-metadata.html),
[rustls CryptoProvider](https://docs.rs/rustls/latest/rustls/crypto/struct.CryptoProvider.html),
[Chrono Local](https://docs.rs/chrono/latest/chrono/offset/struct.Local.html).

### Reproduction

In a clean disposable checkout of the exact source, use
`cargo fetch --locked` in a separate audit cache to fetch only locked
public registry originals. Using the three verified upstream archive
files in that cache, invoke the existing producer in an external
scratch folder (the separate sealed candidate selection still refuses
the new lock). Then run the existing `inventory.inventory` on
`<prepared>/source`, with feature `stable-client,voice-vp8-only`,
canonical source and `diagnostic_renderer=<prepared>`; set only
`REAL_RUSTC` and `RUSTC` as described in the linked source-audit document.
This is never a real Windows build. Compare all fields against
`derive_renderer_model.derive(gpui_expected_inventory.REF)` and
preserve both blockers. In an ordinary real Windows runner retain
the genuine unoverridden compiler and full separate source readback.

The public diagnostic improvement in this change permits an exact
allowlisted, typed failure category from a failed private preflight
child. The base fail-closed error remains, success still requires the
unchanged exact verified-source marker and independent reconstruction.
No other child output, error text, raw paths or logs are emitted.
Unknown/multiple/mixed messages retain only the original generic error.

## Windows packaging decision

The published [v0.2.0](https://github.com/paintdrip/relayhush/releases/tag/v0.2.0)
was explicitly a source-only release with local stock SDK build.
The published [v0.2.0.2](https://github.com/paintdrip/relayhush/releases/tag/v0.2.0.2)
points to 0c50f5d and links an unsigned Windows installer. Its own
release text says CI was incomplete and physical WAN headset acceptance
unperformed. The repository's
[build 2 instructions](WINDOWS-VOICE-BUILD-2-RU.md) describe it as a
local closed-test build. The particular setup EXE's generator is
not tracked in this checkout; its name, a historical download, or a
version tag cannot reproduce or approve same-byte distribution.
The workspace still declares semantic version 0.2.0, not a MSI
ProductVersion for the four-component local build identifier.

- **Feasible private route:** each Windows user builds exact reviewed
  source locally using the existing source wizard and explicit network
  consent, validates the local build and optionally exports its own
  held five-file personal portable ZIP. The wizard checks exact held
  bytes and preserves private profile semantics, not an installer or
  redistribution candidate. The existing
  [media-assisted source build workflow](../.github/workflows/media-assisted-build.yml)
  validates an exact source archive, exercises wizard and local verify
  and uploads no linked native executable. Users do not send their
  resulting binaries to each other.
- **Public native MSI or portable:** blocked. The ordinary stock SDK
  diagnostics cannot substitute for the independently reviewed
  no-FFmpeg native SDK, exact compiler objects, notices and matching
  runtime/screen/voice evidence. The repository
  [installer contract](WINDOWS-USER-INSTALLER.md) is deliberately
  fail closed when `approved-native-installer.json` is absent;
  the protected final wrapper additionally requires exact signed
  independent native and installer review. The lock is absent here.
  Inert fixture packaging and linked-byte inspection are valuable
  checks, not permission to change that state.
- Source-only release preparation remains possible after exact-source
  archive, ordinary application and appropriate source workflow
  checks. Publication is outside the present work; no tag, release
  ref, upload, signer or rights decision was changed.

## Remaining steps in order

1. Integrate intended source changes and identify one clean exact
   revision and lock. Reproduce the complete documented independent
   projection on that exact source, not a previous runner's observation.
   Review the Win32 source/feature delta, exact notices and expected
   graph, including any additional changes from later stages.
2. Separately approve the precise updated **source-only** reference
   through the existing review process. Do not copy observed output
   into an expected model simply to obtain green or weaken the seal.
   Re-run ordinary Windows 2022/2025 source preflight with the actual
   compiler and original archives; all full package/feature/notice
   fields must match, before ordinary actual GPUI app build.
3. Pass ordinary actual PE/link inputs, native self-check, chat,
   shortcut/device/brand, shader, contained media and privacy gates,
   and private local installer/portable acceptance on the exact bytes
   allowed by their distinct workflows. Do not infer the result from
   an inert package or prior user build.
4. Any reserved final build requires separate exact fresh owner scope
   according to existing protected ref/attempt conditions, real
   independent package rights review, Windows MSI/portable lifecycle,
   and physical WAN tests. An old release or existing review ref is
   not approval of the integrated build. Do not rerun consumed
   protected candidates or use the stock workaround to distribute.

Local diagnostic tests: 3 new public error-category tests, 3 ordinary
source entry regressions, 7 final contract regressions, 4 source
candidate tests, 10 inert installer unit tests, 3 brand tests all green
(temporary write access required). A first sandbox-restricted execution
of installer/candidate tests could not create temporary directories;
re-run with allowed scratch access passed. None of these is a Windows
native package, binary signing, independent reviewer, rights clearance,
or physical acceptance.
