# Ordinary GPUI Windows source-only review: direct dependencies

Scope: e9f46fa adds direct `chrono = 0.4.46` (`clock`, no default features) and optional Windows-only `arboard = 3.7.0` (`image-data`, no default features, selected by `gpui-shell`). It does **not** establish fresh Windows build rights or a prepared/frozen native package. The old build-2 lock `c3b493eddc2d65781bc732766f34496d975f4b0d67d27780a44c71efd428057f` is exactly restored by removing only those two dependency lines in the unique desktop v0.2.0 package block of current lock `757c3fc36d60c783c39eca19e9cd1cbd88e3888d987289ffeafbd1015ddd20db`. Every package row, registry URL, version, checksum and remaining edge is byte-identical. The earlier TLS/gateway/AccessKit projections and their exact hashes remain unchanged.

## Independent evidence, January 2

* Re-downloaded the original [ordinary actual Windows source graph artifact](https://github.com/paintdrip/relayhush/actions/runs/52408130061/artifacts/18097456274), not a diagnostic executable. ZIP SHA-256 `fb5a6a1a183413c514851450fbf2d22d460609f0b55cb9310724b15d52abfbee`; sole historical JSON SHA-256 `b328e924cc1cef4db729a6aadad62cc40a2b48a4b397567b369aeae9f2c627e9`; canonical 430 rows SHA-256 `5602346d59fcf618cde4dfcf8380dffef7fc7df23a2a90f1b98021f94f3ddc8f`. All match the original immutable record. The original actual Windows host already includes both exact crates, each declared MIT OR Apache-2.0. The previously accepted exact core-row expansion to 431 is a separate model, not a fresh Windows host observation.
* `arboard` 3.7.0 registry archive SHA-256 `aeb9553e62312c8756a5979254fc6d7da8bbeb5986a1e17037fab932f7037917`, actual historical Windows row and exact current lock agree. The downloaded pinned archive's original named notices rehash to MIT `f35468024534e0f4f16bb94cd0e88c87fbd1314f919c2645a07d350fb77b40c0`, Apache `0d542e0c8804e39aa7f37eb00da5a762149dc682d7829451287e11b938e94594`, matching the existing modeled candidate inventory. Its previous normal Windows-target path is desktop → eframe 0.31.1 → egui-winit 0.31.1 → arboard; the new desktop edge adds no selected features. [Pinned arboard API](https://docs.rs/arboard/3.7.0/arboard/struct.Clipboard.html#method.get_image).
* `chrono` 0.4.46 registry archive SHA-256 `5431821880927e54cba8ee9780c01a498b96e7ae3e8fc9916bdd85c073c1e8cb`, actual historical Windows row and exact current lock agree. Its archived `LICENSE.txt` rehashes to `946c9835d8034d24404f8cfec5f4654cee5dad17e944afc3d06d742cf2882831`, matching the existing modeled inventory. Existing normal path includes desktop → relayhush-media → livekit 0.15.0 → chrono, with additional already selected livekit-data-stream and pbjson-types edges. [Pinned chrono local time](https://docs.rs/chrono/0.4.46/chrono/offset/struct.Local.html).
* On pinned Cargo 1.101.0, compared the exact 4c1219d manifests and lock (build-2 follow-up) with e9f46fa on Linux **targeting Windows x86_64-pc-windows-msvc**, using normal+build edges and `cargo tree --locked --color never -p relayhush-desktop --features stable-client --target x86_64-pc-windows-msvc --edges normal,build --prefix none --format '{p}|{l}|{f}'`. Remove only the ` (*)` suffix and local path suffix; compare sorted distinct full name/version/license/feature strings. Both runs had 456 unique rows, canonical newline-terminated SHA-256 `50e6f25c0dbb5f04a209c61c88e3a8e8f08265309bbdb4f5afc705ceb7f65f1d`: **zero additions, zero removals, zero changed feature rows**. `arboard`: `core-graphics,image,image-data,windows-sys`; `chrono`: `alloc,clock,default,iana-time-zone,js-sys,now,oldtime,std,wasm-bindgen,wasmbind,winapi,windows-link`. This is a cross-target comparison, not a fresh Windows build-host result or evidence about actual linked outputs. See [Cargo tree feature selection](https://doc.rust-lang.org/cargo/commands/cargo-tree.html).

## New ordinary host gate, still pending on actual Windows

The ordinary `gpui_host_evidence.py` gate accepts only this exact complete LF current lock hash before projecting the two exact desktop edge lines; it still requires all previous historical preimages and the actual fresh 431-row Windows source graph (the exact previously approved additional core row plus the unchanged 430-row digest). It refuses extra/missing edges, archive checksum edits, duplicate/missing core row and row/declared license changes. It also checks the actual committed desktop declarations and unique `dep:arboard` activation against exact syntax; the working manifest must be identical bytes or the uniform Windows CRLF checkout. This current host record separately requires the two exact feature sets as actually returned by Windows Cargo and records only nonbinary facts. It is not approval based on the cross-model alone.

Local regression tests reject tampered source-lock rows, changed selected feature subsets, unknown version/license, unapproved direct features, modified working manifest and alternate feature activation. The original 430-row artifact passed the existing canonical row validator; tampering either focal row or removing/duplicating the modeled core row failed. No source notice, archived reference, protected prepared three-source graph, binary rightsholder decision, installer or release gate was changed. The actual current Windows source host job and any separate updated exact native legal/packaging evidence remain mandatory; if the host selects any new package or focal feature, fail and obtain a fresh independently reviewed model instead of broadening the old one.

## Feature scope narrowing

The historical unconditional Chrono declaration above is the prior baseline,
not the new source contract. A separate Windows text-only notice CI correctly
refused a newly selected Chrono row. The direct dependency is now optional,
selected only through the existing `gpui-shell` feature, with unchanged
version/default/clock features. Default GPUI and `stable-client` both select
GPUI; the legacy no-GPUI clock reuses the historical explicit HH:mm UTC
presentation. This is actual dependency removal from the legacy compile graph,
not an exemption in notice/rights policy. Neither the old archive/package
guard, prepared/native references, workflows, nor any historical graph hash
was changed.

On pinned Rust/Cargo 1.101.0, exact integration baseline
local `2c494ec9304972c5d7d896b855668c7b669e7143` (public integration
[50a36bf](https://github.com/paintdrip/relayhush/commit/50a36bf))
and separate candidate were queried locally **targeting Windows x86_64-pc-windows-msvc**
with `--locked --offline --edges normal,build --prefix none --format '{p}|{l}|{f}'`.
The Git LF Cargo.lock was byte-identical:
`757c3fc36d60c783c39eca19e9cd1cbd88e3888d987289ffeafbd1015ddd20db`.
After removing only empty Cargo root separators, local package path suffixes,
and duplicate rows/duplicate marker, the sorted newline-terminated full rows
are as follows (includes first-party and repeated license/version rows with
distinct feature sets):

| Selection | Baseline → narrowed | Candidate SHA-256 |
| --- | --- | --- |
| desktop defaults (GPUI) | 345 → 345, identical | `dda9b4d3806f56c628d81769d4db6eb46fb109240ba382d1b4b6bf6798278f25` |
| desktop stable-client | 456 → 456, identical | `50e6f25c0dbb5f04a209c61c88e3a8e8f08265309bbdb4f5afc705ceb7f65f1d` |
| desktop/server/updater no-defaults | 233 → 232 | `a96af36fbc6efe9e93930be22acbd4c82f317560c013ad871306b593c3ef1855` |
| same roots + desktop/portable-provenance | 234 → 233 | `f6ae5e3e5b4c581c9538644531116bf14e3fb32f279db6cfc765e0e3caf0cc5d` |

Both legacy scopes remove **only** the Chrono 0.4.46
`alloc,clock,iana-time-zone,now,std,winapi,windows-link` row, with zero additions
or other changed feature rows. The unchanged historical
`collect_notices.verify_audit_graph` matched the current Linux-host
Windows-target registry identities/licenses/Cargo.lock checksums exactly:
227 base and 228 portable unique registry packages, with the original optional
delta only snap. The stable graph's Chrono and arboard focus feature sets
match their existing validator exactly. These are Linux-host cross-target
facts, not actual Windows-linked output.

Current ordinary Windows host evidence checks the exact committed optional
declaration and unique `gpui-shell -> dep:chrono` edge (reject aliases,
unconditional declarations, and other selectors), retains both existing stable
focus feature checks, and independently queries the actual no-default text and
portable graphs to reject Chrono there. Actual Windows text packaging still
has to pass its existing exact package/notice/PE/smoke/archive checks; ordinary
GPUI host evidence has no binary-approval capability. References:
[Cargo optional dependency features](https://doc.rust-lang.org/cargo/reference/features.html#optional-dependencies),
[Cargo tree feature selection](https://doc.rust-lang.org/cargo/commands/cargo-tree.html),
[pinned Chrono Local](https://docs.rs/chrono/0.4.46/chrono/offset/struct.Local.html).
