# GPUI desktop: Windows source inventory (not a distribution clearance)

Auditing the old egui executable does not clear a new GPUI binary. [GPUI 0.3.0](https://docs.rs/gpui/0.3.0/gpui/) uses a [different Windows renderer](https://gpui.rs/docs/platforms/windows/). No executable, DLL, object, PDB, or SDK archive accompanies this inventory.

**Observed:** with the committed lockfile, Linux build host and Windows x64 MSVC target, the new normal/build package graph has 428 unique name/version pairs versus 337 with the previous Windows frontend. The difference is 126 additions and 35 removals. All 126 newly selected registry archive hashes matched Cargo.lock. They contain 202 files with notice-like names. A file matching a pattern is an audit input, not a decision about obligations, enabled features, or linked code.

Nine archives have no named license/notice text. Original texts for eight of these were recovered from their immutable, crate-recorded upstream commits: AccessKit, Lyon, profiling, svg_fmt and Taffy. [Author-provided texts and provenance](../tools/native-notices/gpui-referenced-notices/reference.json) include archive VCS commits and SHA-256; identical bytes are stored once. The original [svg_fmt repository license](https://github.com/nical/rust_debug/blob/93f414cd572b5c2781df93dbdc068ed13443d05a/LICENSE) is the author’s MIT text. Only [seahash 4.1.0](https://crates.io/crates/seahash/4.1.0) still lacks verified original supporting notice text here; the release metadata explicitly declares MIT. Do not fill the gap with a guessed copyright owner or modern text for an older version.

[Debian’s copyright record for this exact seahash package version](https://metadata.ftp-master.debian.org/changelogs/main/r/rust-seahash/rust-seahash_4.1.0-1_copyright) separately credits the two people named by its upstream manifest and supplies MIT text. It is the distributor’s attribution, **not an original notice recovered from the pinned upstream tree**. It is an additional reference for the independent reviewer, not a change to the eight-of-nine original-text count or a release authorization.

## Reproduce the modeled input

Use separate disposable checkouts of commit `b7d3e129898178b3914795eabdb41de7c44aa972` (legacy `stable-client` selected DX12/egui) and the GPUI PR checkout (new `stable-client`). On the same Linux host, with Cargo 1.101.0:

```sh
cargo tree --color never --locked -p relayhush-desktop --features stable-client --target x86_64-pc-windows-msvc \
  --edges normal,build --prefix none --format '{p}|{l}' > graph.txt
# Run in each checkout. Save these files separately as old.txt / gpui.txt.
cargo fetch --locked --target x86_64-pc-windows-msvc
python3 tools/native-notices/gpui_source_delta.py --old old.txt --graph gpui.txt \
  --lock Cargo.lock --cache /path/to/cargo/registry/cache/index.crates.io-1949cf8c6b5b557f \
  --output source-check.json
python3 -m unittest discover -s scripts -p 'test_gpui_source_notices.py'
```

[Complete source ledger](../tools/native-notices/gpui-source-delta.json). Local checkout paths in Cargo output are discarded. The script does not unpack or modify archives. Compare calculated data before any review, and investigate differences rather than replacing an expected ledger automatically.

## Gates still separate

The actual Windows host includes host build tools; the release build additionally uses patched, pinned no-FFmpeg/no-G722 SDK and reviewed gain shim sources. Validate final features, lld/link map and DLL imports; verify each linked component, native font, shader, icon, asset, generated code and required notice against the **same final EXE/MSI/ZIP bytes**. Observe consent/defaults in the actual GUI and test Windows install/update/rollback; obtain independent privacy review and physical two-computer headset/WAN evidence via [acceptance](ACCEPTANCE.md). An archive check does not authorize producing public diagnostic binaries, artifacts or a release.


The normal GPUI workflow independently runs `gpui_host_evidence.py` on an actual x64 Windows host with pinned Cargo 1.101.0. It records only the known package names, versions, declared licenses and Cargo.lock identities in a single JSON file. This is the current project's stock Rust graph before the separately reviewed gain-stage transformation; it is not the final Windows linker map. No uploads of diagnostic PE, PDB, libraries or SDKs are permitted.

**Actual Windows host, not the cross model.** [Observed 430 name/version pairs](https://github.com/paintdrip/relayhush/actions/runs/52408130061/job/162113136361), versus 428 on Linux targeting Windows: five Windows-host additions (schannel, vswhom, vswhom-sys, winapi-util, winreg) and three Linux-host-only names (linux-raw-sys, openssl-probe, rustix). The five registry archives were individually rehashed; [exact versions, legal input hashes and original Actions JSON identity](../tools/native-notices/gpui-windows-host-difference.json). The original Windows checkout converted Cargo.lock lines to CRLF; its hash exactly matched the Git file after that single transformation. Cargo.lock is now forced to LF at checkout; newly recorded evidence requires byte identity with the committed lockfile. A host graph neither tells which components survive linking nor clears their distribution.

**Accessible range-value input:** GPUI already uses AccessKit 0.24.1. The desktop now names that exact crate directly, without default/new features, to type-check native numeric payloads; the sole lock change is its one first-party dependency edge. A fresh Linux→Windows cross-target comparison across the two source trees matched all 455 distinct (package, license, feature-set) rows under normal+build edges; this is not a new Windows run. The previous Windows report remains immutable. Its archived JSON bytes were independently rehashed (SHA-256 `b328e924cc1cef4db729a6aadad62cc40a2b48a4b397567b369aeae9f2c627e9`); the canonical array of **all 430** name/version/license/registry-digest rows is `5602346d59fcf618cde4dfcf8380dffef7fc7df23a2a90f1b98021f94f3ddc8f`. `gpui_host_evidence.py` requires the exact new LF lock, exact historical preimage on removing just this edge, and a fresh ordinary Windows Cargo run matching every row. The separately verified source/license and final linked-byte/physical gates remain mandatory. [Upstream AccessKit numeric action](https://github.com/AccessKit/accesskit/blob/a55d3e1a18bb9ef0e4bccc9083fb13c3e0ad8969/common/src/lib.rs#L2926-L2930).

[Fresh Windows Server 2022 verification after the direct AccessKit edge](https://github.com/paintdrip/relayhush/actions/runs/52436991733/job/162210418082) passed the full 430-row equality requirement on the new lock, along with actual invitation, chat and preferences in the workbench. This is verified source identity on Windows, not the native final linker/notice or human privacy release gate.

**GPU assets are separate from collecting crate licenses.** The pinned [renderer build script](https://docs.rs/crate/gpui_renderer_d3d11/0.3.0/source/build.rs) compiles eight HLSL modules at vertex/pixel stages using Windows SDK fxc; debug cross-builds can contain empty placeholders. Our Windows proof checks the 16 exact, nonempty DXBC build objects against initialized, read-only mapped `.rdata` in the same held x64 PE. Appending objects outside mapped sections cannot pass. It exports no object or binary and does not determine legal obligations. See [Microsoft PE format](https://learn.microsoft.com/en-us/windows/win32/debug/pe-format) and [fxc](https://learn.microsoft.com/en-us/windows/win32/direct3dtools/fxc). The release build must repeat this on its **own** bytes.

The held diagnostic rejects inherited `GPUI_SHADERS_DIR` and `GPUI_FXC_PATH`; the final isolated builder sanitizes both before running Cargo. Thus the pinned GPUI code uses its native Windows SDK fxc discovery rather than incorporating caller-provided bytecode. Independent final compiler/SDK component review remains necessary.

[Real Windows shader check](https://github.com/paintdrip/relayhush/actions/runs/52411599823/job/162124739199): all 16 unique nonempty DXBC objects matched mapped bytes in the held **diagnostic**, desktop SHA-256 `bf83907d75e944564a496a0cc6ec886a7bffcf4e331ca8760c668f81f9ab7ae3`. The same job subsequently failed its older GUI capture test; this is only shader evidence, not a fully green job or final binary clearance.
