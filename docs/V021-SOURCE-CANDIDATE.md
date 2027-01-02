# Temporary local v0.2.1 source rehearsal only

The only admitted baseline is the actual [public main commit 8bae82b](https://github.com/paintdrip/relayhush/commit/8bae82bc79ce554d7222f5f1e0f613373ba2f5a3), exact tree `298e7d366778a62f5d2738ce1714ca0ff0067566`. The rehearsal must be a **single direct child** of that literal commit; the earlier synthetic tested merge was not a public main baseline. It changes only the seven workspace product versions,
their corresponding seven lock fields, source-wizard caption, and this
independent rehearsal script, regression tests and documentation.
The local compatibility crate `from_variants` remains version 1.0.2.
This work does not publish or authorize a native installer.

Use two clean local checkouts, pinned Rust/Cargo 1.101.0, complete existing
offline registry cache and the candidate's trusted script:

```sh
python3 -B -m unittest discover -s scripts -p test_v021_source_candidate.py
python3 -B scripts/check_v021_source_candidate.py --root . --baseline-dir /fresh/exact-baseline
```

The version-only source check compares committed bytes and exact changed-path
allowlist, including projection of only seven product rows from the new
Cargo.lock to the exact original preimage SHA-256
`757c3fc36d60c783c39eca19e9cd1cbd88e3888d987289ffeafbd1015ddd20db`.
It also checks compiled version sources and dynamic expected asset names
without executing or importing the release tools.

The local rehearsal runs Cargo metadata `--locked --offline --format-version 1
--filter-platform x86_64-pc-windows-msvc` and compares full package fields,
resolved dependency IDs/kinds/targets/features and workspace member identity
before and after. Only the exact seven first-party package versions/IDs and
known local/registry filesystem prefixes are projected to the prior identities;
build-output directory paths are not source identities. Actual normal/build
feature trees are separately compared for default GPUI, stable-client, server
SFU, historical no-default text and text+portable-provenance.
The original registry hashes/versions/source identities and all nonversion
source bytes must remain unchanged. The output contains aggregate digests,
no raw source paths or credentials.

The script is intentionally local-only; it refuses a GitHub Actions execution
and does not build, download, sign, create refs, invoke package gates, or
publish. `native_release_ready` is always false and the independently
reviewed exact source, SDK/linked PE/license/notice, installer/rollback,
provenance and physical separate-network acceptance blockers remain explicit.
The old r4, package names, review seals, protected references, old ordinary
source gate and all workflows stay byte-identical. Their existing historical
checks may reject the version candidate; do not broaden them to make a source
rehearsal green. An independently reviewed new source/rights scope and
separate owner decision must precede any future reserved refs or native
candidate. See [native review procedure](NATIVE-RIGHTS-REVIEW-PROCEDURE.md)
and [physical release gate](RELEASE-GATE.md). No existing release links are
changed and expected future asset names do not indicate that files exist.

Official references: [Cargo workspace package inheritance](https://doc.rust-lang.org/cargo/reference/workspaces.html#the-package-table),
[Cargo metadata format](https://doc.rust-lang.org/cargo/commands/cargo-metadata.html),
[Cargo tree feature selection](https://doc.rust-lang.org/cargo/commands/cargo-tree.html),
[SemVer](https://semver.org/).
