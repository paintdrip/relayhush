# Relayhush v0.2.1: isolated source candidate only

This version candidate starts from exact integrated development commit `e9957196cde73d46ea423809f87742d39ed626f9`. It changes only the seven workspace product versions and local source wizard caption plus this separate rehearsal machinery/documentation. The first-party compatibility crate `from_variants` remains 1.0.2. The updater already uses the compiled `CARGO_PKG_VERSION` and builds stable product names from SemVer. Existing public v0.2.0.2 is a historical unsigned 0.2.0 personal build; do not replace it or fabricate a new release link. A future stable MSI must follow [the manual transition and rollback guidance](WINDOWS-FIRST-STABLE-MIGRATION-RU.md). A source build or an updater asset name does not authorize distribution.

## Reproducible, fail-closed harmless rehearsal

With pinned Cargo 1.101.0 and two fresh local source checkouts, run:

```sh
# Source-only exact Git delta and lock preimage; no Cargo build at all.
python -B scripts/check_v021_source_candidate.py --root .
# Pinned compiler-source model for desktop stable-client and server sfu-gateway.
git worktree add --detach /fresh/source-baseline e9957196cde73d46ea423809f87742d39ed626f9
python -B scripts/check_v021_source_candidate.py --root . --mode cross --baseline-dir /fresh/source-baseline
```

The `cross` mode compares Cargo metadata, explicit target-feature normal/build source graph rows, and hashes after mapping **only** the seven unchanged local product names' 0.2.1 versions to 0.2.0. All registry rows, source checksums, dependencies and feature sets must match. It reports differences without accepting a changed model. The exact source Git delta is allowlisted, not the protected release lane. Original `Cargo.lock` preimage is `757c3fc36d60c783c39eca19e9cd1cbd88e3888d987289ffeafbd1015ddd20db`; only the seven local package version fields may change. The new [ordinary Windows source-only rehearsal workflow](../.github/workflows/v021-source-candidate-rehearsal.yml) repeats the comparison on an actual Windows Server 2022 MSVC host, requires the unchanged baseline ordinary Windows graph guard, and can emit only a bounded JSON source comparison. No compiler/build, native SDK download, package assembly, signing, protected ref, independent review record, approval or candidate binary artifact is generated. This workflow must actually be run on the exact new source before reporting a Windows result. The `native_release_ready` flag is always `false`, even if the source rehearsal passes.

The eligible **future** stable channel asset names, not presently existing files, are `relayhush-0.2.1-windows-x64-client.msi`, `relayhush-0.2.1-windows-x64-client.zip` and a matching new `SHA256SUMS.txt`; the immutable existing v0.2.0.2 assets remain untouched. Source wizard keeps developer builds private and historical source-download links accurate. No automatic application or marker replacement is enabled.

## Required new native evidence (not supplied by this branch)

| Stage | Old protected lane | New required work before a v0.2.1 native candidate |
| --- | --- | --- |
| Source and prepared inventory | `tools/native-notices` historical original/three-source models, `scripts/prepare_gpui_member_sources.py`, exact old lock | Independently compare actual native Windows normal/build feature identities for desktop and server, regenerate separately reviewed **new** expected graph and exact prepared source route/notice inventory. The ordinary source graph match alone does not clear changed first-party code or renderer inputs. |
| Version and frozen identity | `scripts/build_noffmpeg_windows.py` r4 final ref, `scripts/final_native_candidate.py` `FINAL_VERSION=0.2.0`, `scripts/final_native_review_rendezvous.py` r4 reference/review refs | Do not reuse, retarget, rerun or rename r4. Obtain explicit owner authorization for a new distinct source/version/ref scope, and independently reviewed proof contract before creating any new reserved ref. No such scope or ref is created here. |
| Actual native link and rights | `scripts/final_evidence_preflight.py`, `scripts/final_gpui_contract.py`, exact pinned SDK/no-FFmpeg/G.722 filters, link/COFF/CRT/FXC/notice review | Fresh actual Windows compiler/SDK/archive/source/shader/link-map evidence on exact new built PEs; independent full archive and generated/linked-object review with all original notices, license/patent/toolchain obligations and authenticated new record. Never use old review bytes or self-create approving support files. |
| Installed/published version | `scripts/build_verified_member_packages.py` fixed 0.2.0 names, `tools/windows-installer/package.py` requires approved exact product version and candidate inventory; restricted transfer seals | Only inside the newly authorized and independently reviewed lane, bind the actual new PE/SBOM, exact new reviewed package stage, product version and asset names; prove MSI/portable install/migration/rollback/marker/signature/provenance on the same held bytes. The old packager intentionally refuses this version. |
| Actual use and release | existing exact media/privacy and ordinary GUI checks; [physical WAN](WINDOWS-WAN-ACCEPTANCE-RU.md) | Fresh call/stream/selected capture, game/keyboard/DPI, physical Windows headsets across separate networks, migration and identical tested artifact hashes; current rights and physical gates must all pass. Publish only new immutable tag/assets with verified provenance and checksum re-download after explicit release authorization. No automatic update install. |

The old r4 lane, seal files, pending rights records, package guard, approved filenames and all historical pinned hashes stay byte-identical on this branch. Their tests are historical, and the old ordinary source lock gate/old native assembly must **refuse** the version candidate rather than be rewritten to green. The only new source proof is the separate version comparison and actual host rehearsal above. No claim is made that any older incomplete candidate is a new stable installer.
