# Alpha.2 Windows text preview — updater dependency licensing review

**Scope only:** the locked Windows x64 MSVC normal/build dependency closure of `relayhush-desktop`, `relayhush-server`, `relayhush-updater` (and workspace `relayhush-platform`) without optional native voice, target `x86_64-pc-windows-msvc`. No native binary release clearance, no patent or legal opinion, and no assertion of successful actual Windows build or signature. Native collector hard-refuses unchanged, as the original pinned SDK statically incorporates FFmpeg LGPL. Alpha.2 text release still requires actual hosted Windows release build, PE architecture/import/map review, smoke tests, verified package/asset hashes, and exact hosted notice collection. The manual updater verifies digest integrity, not a publisher signature.

## Exact graph and host provenance

Actual integrated alpha.2 manifests/lockfile copied only into detached audit worktree, lock SHA-256 `b642100002ea62a2d30ad3ab3e05208d7c51a336c21c03144e3282b1c522d287`; baseline alpha.1 exact audit lock had 211 external packages per host. Pinned Rust 1.101.0 commit `4fe83d837d4fb63f0c49e9bf5c74ea07cb8ced25`. Query:

```sh
cargo tree --locked --offline --target x86_64-pc-windows-msvc -p relayhush-desktop -p relayhush-server -p relayhush-updater --no-default-features -e normal,build --prefix none --format '{p}'
```

- **Actual Linux host:** 225 external registry packages, 4 expected workspace packages. Compared to alpha.1 Linux-host Windows-target graph, 14 external additions, no removed packages. `tempfile` adds its Windows implementation and both relevant getrandom versions are already in the resulting graph; no native SDK package. Updated lock pins name/version/source checksum/license expression, not a wildcard allowlist.
- **Windows-host modeled graph:** 224 external registry packages, exact delta of Linux-host graph minus `libc 0.2.192`; no new additions because `getrandom 0.4.4` now occurs on both hosts. Independently computed via **query-only** `RUSTC` wrapper: reports the Windows host triple in `rustc -vV`, delegates actual compiler `--print` queries to the pinned compiler with explicit `--target x86_64-pc-windows-msvc` when no target is provided, rejects all actual compilation commands. Same Cargo 1.101 toolchain resolver and real Windows cfg (not fabricated graph edges). Reproduced the previously actual hosted alpha.1 Windows graph **exactly** (211, no mismatches versus old locked host variant) before computing alpha.2. This is resolver evidence only; **no actual alpha.2 Windows-host invocation yet**. The production collector reads actual `rustc -Vv` and requires exact matching graph for that host, refusing any divergence or unreviewed host. Do not change the variant simply to pass CI; re-audit actual discrepancy first.
- Actual integrated `tempfile 3.27.0` lock dependency edge is `getrandom 0.3.4`, not a guessed 0.4 dependency; `getrandom 0.4.4` is present directly through `zip 9.10.1 → relayhush-updater → relayhush-desktop` (verified by `cargo tree -i getrandom@0.4.4`). Audit includes both via actual resolver, no manual dependency assumptions.

## New registry dependencies and original licenses

All 14 **original crates.io `.crate` archives** exist in local Cargo cache. Their compressed SHA-256 was compared directly to actual `Cargo.lock` checksum, then each original license/notice tar member was read and compared byte-for-byte to the unpacked registry crate. Archive `Cargo.toml` license metadata, repository URL, `.cargo_vcs_info.json` exact revision and `path_in_vcs` recorded. The archive is authoritative; no mutable Git branch or substitute license copy used. `scripts/alpha2-registry-notice-lock.json` contains exact official static registry `.crate` URLs, archive SHA-256, license expressions, respective upstream repositories and source revision, every original notice path and SHA-256. `scripts/notice-sources/registry-alpha2/` stores 27 byte-exact notices. Existing `.gitattributes` prevents CRLF normalization of these bytes. Registry archives themselves are not checked in or republished. See [Cargo registry index/checksum and download protocol](https://doc.rust-lang.org/cargo/reference/registry-index.html), [Cargo license and license-file manifest fields](https://doc.rust-lang.org/cargo/reference/manifest.html#the-license-and-license-file-fields), and [Cargo tree features/host target selection](https://doc.rust-lang.org/cargo/commands/cargo-tree.html).

| Added crate (relative to alpha.1 Linux host) | Declared terms |
|---|---|
| `constant_time_eq 0.6.2` | CC0-1.0 OR MIT-0 OR Apache-2.0; retain all three original texts, don't imply patent clearance |
| `equivalent 1.0.3`, `fastrand 2.5.0`, `indexmap 2.15.0`, `zeroize_derive 1.5.0` | Apache-2.0 OR MIT |
| `getrandom 0.4.4`, `hashbrown 0.17.2`, `rustversion 1.0.23`, `semver 1.0.28`, `tempfile 3.27.0`, `typed-path 0.13.0`, `windows-sys 0.101.0` | MIT OR Apache-2.0 |
| `zip 9.10.1` | MIT (original Mathijs van de Nes notice) |
| `zlib-rs 0.6.10` | Zlib (original Trifecta Tech Foundation notice) |

`zip` uses `default-features=false`, `deflate-flate2-zlib-rs`; actual selected graph contains Rust `zlib-rs`, not a bundled FFmpeg or additional native WebRTC codec. All dual-license packages include both root notices; `constant_time_eq` has three root texts; ZIP and zlib-rs each has one. Checked for nested notice file names and source license markers. Retain all original notices, copyright and warranty disclaimers. Apache 2.0 includes applicable patent/contributor grant terms and redistribution conditions (including NOTICE if present; mark changed files where required); MIT attribution as distributed; Zlib requires accurate attribution of origin, clear altered-source marking and preserving original notice in source; existing untouched crates unchanged. Primary license texts: [Apache 2.0](https://www.apache.org/licenses/LICENSE-2.0), [MIT](https://opensource.org/license/mit), [MIT-0](https://opensource.org/license/mit-0), [CC0](https://creativecommons.org/publicdomain/zero/1.0/legalcode), [Zlib](https://www.zlib.net/zlib_license.html). Exact upstream repositories/revisions/actual original license bytes are in manifest. No new copyleft link restriction identified in this **incremental text crate graph**, but not unrestricted rights outside audited scope. Prior native SDK archive FFmpeg LGPL issue, Microsoft Redistributable constraints, external patents and separate actual PE checks unchanged.

## Collector and evidence

`collect_notices.py` explicitly requests updater and all expected workspace packages, compares exact registry graph/host variant and toolchain with the reviewed lock; validates the original archive SHA for each newly audited dependency, package metadata/revision, original tar members, unpacked notice bytes and checked-in snapshot hashes, rejects missing/extra/tampered archive/notice or snapshot rows. Includes new registry provenance in `crate-notice-index.json` while preserving existing inherited upstream/font/ANGLE/SQLite/etc. checks. `check_notice_snapshots.py` now independently validates all 9 original inherited notice/evidence snapshots and 27 new registry license files.

Local evidence (no network, no binary compilation):

```sh
python scripts/check_notice_snapshots.py
python -m unittest discover -s scripts -p 'test_collect_notices.py'
python scripts/collect_notices.py /new/empty/notice-pack --scope text --platform x86_64-pc-windows-msvc
# Must fail before writing anything:
python scripts/collect_notices.py /new/empty/native-pack --scope native --platform x86_64-pc-windows-msvc
```

All 27 offline Python tests passed, including 8 notice tests, including explicit updater scope, exact host variant, missing root license, snapshot/archive tamper, joint tamper of unpacked and snapshot bytes (original verified tar rejects), missing snapshot package lock. Actual Linux-host collector succeeded with 225 external packages, 420 crate notice files, 22 inherited notices, 14 registry provenance rows, plus exact Rust toolchain copyright files; all 27 new source notices checked. Native request rejected with existing LGPL message, no destination created. Package review is not approval for publication. The actual Windows host should yield 224 external packages with the independently modeled exact variant; any actual mismatch blocks packaging. On Windows retain Cargo's `.crate` cache for the new source archive verification, and exact Rust docs component as before. No modifications to integrated alpha.2 or no-FFmpeg branch by this audit.
