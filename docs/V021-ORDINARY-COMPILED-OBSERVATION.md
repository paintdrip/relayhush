# Ordinary v0.2.1 stock SDK compiled observation (internal only)

This is the separate ordinary diagnostic child of the independently observed
public [source-only observation commit](https://github.com/paintdrip/relayhush/commit/7f619b37b1a903828028110f95a9a7b36ecff156)
`7f619b37b1a903828028110f95a9a7b36ecff156` (tree
`da6686dd89c0aa9e9fda1d9aea72ebcf732007f5`) and its exact
[product parent](https://github.com/paintdrip/relayhush/commit/6ca6c0ee880039ce6dd05b413601ac79380b4017)
`6ca6c0ee880039ce6dd05b413601ac79380b4017` (tree
`b516c99532cb2f0e1f218ffd68271497dc458e50`). Product parent is the
actual merged main `8bae82bc79ce554d7222f5f1e0f613373ba2f5a3` (tree
`298e7d366778a62f5d2738ce1714ca0ff0067566`). The earlier ordinary actual Windows
source-only artifact 18443060804 was rehashed: report JSON
`749df671a37007e9dc4157b9222523be5bda905b3ea7fc0c4a6a59d847a3721b`,
actual prepared inventory raw SHA
`155b87517d4d1e8093e61cac7310da0c86d91cfe2bacd63dacdb0b1a889cb601`,
canonical `7eadf84a1531acf44ee19e88cd2aafd42d8c8172ef92b3c88d6323d995325ef0`,
433 registry / 8 workspace / 3 modified upstreams. That was a source-only
observation, not a compiled binary result. The new job independently
reconstructs the exact source stage and all original notices, re-queries
both full graph inventories without compiler overrides, requires the exact
actual prepared model and prior raw/canonical identities, and does not
consume a mutable external receipt or trust a count.

The [separate Windows workflow](../.github/workflows/v021-compiled-stock-observation.yml)
runs only on owner push, first attempt, and first creation (all-zero prior
commit, not forced/deleted) in immutable repository ID `1511597455`, on the
diagnostic-only successor branch
`review/v021-compiled-observation-r3-20270102-8bae82b`, Windows Server 2022
55 minutes maximum. The Rust action is pinned to the independently resolved
[official upstream commit](https://github.com/dtolnay/rust-toolchain/commit/e3de266d830a87de7ef0d2a8fd0427848d6e58f1),
with exact Rust 1.101.0 compiler identity checked independently. It fetches locked **public source** archives and only
the original stock SDK pinned in [third-party evidence](THIRD_PARTY.md):
ZIP 114,386,732 bytes SHA
`464c2aff2ff84f78e08c205a21cff82ef093a2532cf0bd800bb34347a0f0360c`,
`webrtc.lib` 89,444,106 bytes SHA
`e689652042882eabab203d3763a2d83095813f9cf62d7cbf0ee0999a431caf86`
and original LICENSE.md SHA
`118329b312ed24efd1ae1a7b16c1ce51f7890d30ddc7e7075a04a9cd30c096c2`.
The original stock contains FFmpeg and other notices: it is **not the
separately required custom no-FFmpeg/G.722-free SDK** and must not be
distributed. No SDK binary, source archive, notice file, trace, PE, ZIP,
cache, or legal record is uploaded. All live source/build/SDK material
stays in private temporary runner directories and disappears with the runner;
only a bounded fact summary is printed after exact checks.

**Prior one-shot preserved RED.** [Original Windows run 53242049579 / job 164879400474](https://github.com/paintdrip/relayhush/actions/runs/53242049579/job/164879400474), actual checkout `cb2a1e3aed9d4082f1801e7bb239d1f5b4fb3ff9`, failed in the first fixture `test_metadata_normalizes_only_expected_local_id_and_version` (`normalize_metadata`, `unexpected local package version or manifest path`), exit 1. Product source preparation, SDK fetch and compile all skipped. Its log contains no actual temporary root path; Windows short-name/junction alias is a plausible cause, not a confirmed runner-specific fact. An independent portable parent-segment equivalent source-root alias reproduced the identical validator exception before the fix. The fixture now resolves its own existing temporary root once before constructing paths and path-based IDs (see [Python pathlib.Path.resolve](https://docs.python.org/3/library/pathlib.html#pathlib.Path.resolve)); the separate negative test still refuses an alternate actual document manifest path even if it resolves to the same fixture location. The fixture emits only two fixed booleans indicating whether its own temporary paths differed from their resolved paths, never names or paths. No product validator, source/notice/receipt/PE checks, SDK or compile command changed. R2 requires its own first ref creation and never reruns or reuses the failed predecessor.

**R2 one-shot also preserved RED.** [Windows run 53242628957 / job 164881232245](https://github.com/paintdrip/relayhush/actions/runs/53242628957/job/164881232245), public diagnostic ref `56d76499191195b26c76a9fbed12244388c67c75`, passed 17 fixtures and emitted `V021_ORDINARY_SOURCE_INPUTS_MATCH registry=433 workspace=8 modified=3 exact_notice_files=811` at 03:36:33, followed by typed `UnicodeDecodeError` at 03:45:11. No positive compile receipt, completed graph or verified PE result was emitted. Exact failed call was not logged; one real defect identified in the post-compile path was a second `md.read_text()` without explicit encoding when selecting the staged WebRTC ID. On a separately re-queried actual prepared source using pinned Cargo 1.101.0 on Linux, the 4,741,580-byte metadata (887 package entries) failed strict CP1252 decoding at byte offset 337609 (byte 81 hex, undefined CP1252). The explicit UTF-8 decoder parsed all 887 and matched all 444 selected identities plus exact staged WebRTC path in the unchanged independent model. This reproduces the defect, not the unlogged actual Windows exception stack. The untouched historical `native.compiler_artifact_inventory` already reads UTF-8-sig explicitly.

R3 uses a single bounded strict UTF-8-sig text read of the metadata and trace, rejects raw control characters and ambiguous JSON-lines Unicode line separators, retains strict JSON duplicate-field checks and the historical separate projection, and shares the decoded metadata/trace with exact staged WebRTC bundle lookup. No locale fallback, replacement bytes, graph/feature or artifact relaxation. Cargo/Rust/LLVM version captures are explicit strict UTF-8 as well. See [Python Path.read_text encoding](https://docs.python.org/3/library/pathlib.html#pathlib.Path.read_text), [Python codecs error handling](https://docs.python.org/3/library/codecs.html#error-handlers). Fixed phase markers identify metadata match, Cargo return zero (explicitly not artifact proof), complete independently compared graph and checked PE identities, stock bundle, and shader reproduction; subsequent fixed stage/type failures never include paths, raw exception/source text or compiler logs. All are nonauthorizing. R3 excludes both previous refs/run/checkout IDs and remains an exact single child of the source-only observation. No prior red result is overwritten.

The ordinary checker runs a single fresh `cargo build --release` using
the same three-root normal/build selection as the actual prior inventory:
desktop stable-client, voice-vp8-only, server sfu-gateway and updater.
Both Cargo target and build directories are external and freshly empty.
Static CRT flags match the stock SDK. This deliberately does **not** call the
protected native builder, old .0 seal/selector, or final/installer gates.
A single Cargo invocation keeps feature unification coherent with the
observed graph. Exact package IDs and manifest target source paths are
matched to actual Cargo metadata, every compiler artifact feature instance
(including build scripts/proc macros) is retained and compared to the full
actual source matrix, both fresh binary version/features are matched,
and build-script execution coverage is checked. No feature or component is
dropped merely to obtain a match; a mismatch is a failed observation.

The same held x64 PE pair is hashed, with independently detected actual
stock bundled WebRTC member identity, exact existing icon resources, all 16
named renderer objects in mapped read-only PE bytes, independent Windows SDK
FXC reconstruction, and actual desktop `--self-check` for 0.2.1 GPUI native
voice without accessing devices. Source paths and original notices are
independently re-read after compile; stock archive/library and PE hashes
are rechecked. This is actual embedded-byte/ordinary compiler scope only:
no assertion that every compiled package survives linking, no actual
physical audio/capture/WAN, no installer, no license or patent decision,
no release clearance. A fresh exact compiled result remains unobserved
until the workflow runs. The local synthetic fixture tests only prove
strict refusal/shape, not native execution.

Historical .0 source/rights/package/workflows/models remain unchanged. The
final custom SDK, full linked-object/CRT/MAP evidence, independent rights
review, exact reviewed installer, restricted transfer and physical Windows
acceptance remain separate. References:
[Cargo JSON messages](https://doc.rust-lang.org/cargo/reference/external-tools.html),
[Cargo tree features](https://doc.rust-lang.org/cargo/commands/cargo-tree.html),
[MSVC runtime selection](https://learn.microsoft.com/en-us/cpp/build/reference/md-mt-ld-use-run-time-library),
[Windows PE format](https://learn.microsoft.com/en-us/windows/win32/debug/pe-format)
and [renderer source audit](GPUI-WINDOWS-SOURCE-AUDIT.md).
