# Exact v0.2.1 ordinary prepared-source observation, not rights approval

This is a non-publishing diagnostic child of the temporary source-only 0.2.1 preview (local commit `c5bc090642780e5910eb2e372523e4c394f0250c`, exact tree `b516c99532cb2f0e1f218ffd68271497dc458e50`). Its only admitted 0.2.0 baseline is the actual [public main commit 8bae82b](https://github.com/paintdrip/relayhush/commit/8bae82bc79ce554d7222f5f1e0f613373ba2f5a3), tree `298e7d366778a62f5d2738ce1714ca0ff0067566`. The diagnostic runner requires the exact public baseline as the preview's sole parent and exact preview as the harness's sole parent. The earlier synthetic tested merge and diagnostic branches, and old draft #15, are historical and untouched.

## Newly regenerated local source facts

Pinned Rust/Cargo 1.101.0, offline public registry archive cache, no product
compiler/SDK. In separate clean checkouts the
[version-only rehearsal](V021-SOURCE-CANDIDATE.md) matched the full 489-package
Cargo metadata and resolved dependency graph (projected digest
`852b317c341bc7ccbc72ab673e15b3ea1e0723853fa33b19a936e5c7e825eaa1`),
all five full Windows-target normal/build feature graphs (345 default GPUI,
456 stable, 150 server SFU, 232 legacy text, 233 legacy portable; no added or
removed registry/feature row), and the unchanged original lock preimage
`757c3fc36d60c783c39eca19e9cd1cbd88e3888d987289ffeafbd1015ddd20db`.
The actual product source lock is
`382b321c8c2a58e34e2ad30ba921d98b918049b530563de88516c02e89d239f0`.

The existing source-only producer and independent readback verifier
reconstructed all three reviewed modified upstreams from exact cached public
archives. GPUI tree
`bd0308801dc31273ed0df636257a0f7e8d79b57b847896623b27c9e4362d7b1c`,
172 original files / three exact source changes; two modified media crates
were independently verified. Linux-host Windows-target ordinary desktop
stage graph 429→428, only seahash removed. Complete original/prepared
three-root registry inventories 433→431 plus eight workspace packages and
three modified upstreams; every unrelated row equal, original seahash legal
blocker and Linux-host blocker retained, prepared side Linux-host blocker
retained.

The tracked [NONAUTHORIZING raw model](../tools/native-notices/evidence/v021-prepared-source-model-NONAUTHORIZING.json)
was **freshly generated**, not copied, using the existing
[query-only compiler wrapper](GPUI-WINDOWS-SOURCE-AUDIT.md#reproduce-the-modeled-input).
The result happens to match the old diagnostic model byte-for-byte:
SHA-256 `647136c83bb002350c447e2454a53ee72c390cd2c49b84e9b63d91c525ce4a19`,
canonical `1fd15ff7f354bab71e086e92cb08d0289c39c737535123d335b244bf926b863c`.
433 registry, eight workspace, three modified upstreams; **both** explicit
query-only compiler and cross-host blockers remain. No actual Windows
result or linked-byte claim comes from this model. Expanded lock
`99a07cb88dbc3c73d3ec9cdacc87dd3e3e0b117c97dec7dbb627e5bf76ba9495`,
expanded manifest
`6f25aa2e967dd3d7d57bfce135d67b37fab261a192b3a8fefeb6eca465e67163`,
local media proof
`8f525389026561ddb725b44125c62fff0fcaeb76118eb2c1f2039e6c6dbd6203`,
and local renderer proof
`1d77947c0ae6b4ca295881ed30a2b84ca29157353f52f809af63b2a1ca3ad293`.
The actual host independently verifies its raw commit-specific proofs first
and projects only the verified commit ID and its dependent proof hash to
the local twin for exact byte comparison. Both actual and projected digests
are retained in its bounded report.

## Single ordinary actual Windows source-host job

The [ordinary source observation workflow](../.github/workflows/v021-prepared-source-observation.yml)
runs only on an owner push to the unique non-reserved diagnostic branch
`review/v021-source-observation-20270102-8bae82b`, attempt 1. It checks out
the exact pushed harness SHA, checks both single parents and exact trees,
detaches the immediate product commit, fetches locked **public Rust source
archives** with pinned Cargo, and then compares the actual complete prepared
source inventory offline on standard Windows Server 2022 x64 with no
compiler override. The unchanged original source-only verifier checks
all input and modified upstream bytes; all source/legal/feature rows must
match the fresh model, no count-only approval. It never invokes a prepared
candidate selector, final binder, SDK build, binary build, package, signer,
rights review record or release. A separate intermediate stage and all
source/notice material remain on the ephemeral runner. Retain at most one
bounded (256 KiB) comparison JSON for one day; no binaries, audio, user
data, SDK, raw source material or registry archive leaves that job.
20-minute hard cap, estimated 4–10 minutes; no larger runner.

The report always has `native_release_ready:false` and
`release_clearance:false`, including a match. Historical r4, package guards,
expected native graphs, release workflows and independent reviewer decisions
remain unchanged. Future changes (including the separate passive auditor
or a merged UI correction) require a newly explicitly anchored product
preview and regenerated observation from that exact tree, not moving this
branch or accepting a different product silently. Actual Windows source
observation is only one dependency of future independent exact rights,
custom SDK/linked PE, package/signature, WAN/privacy and release acceptance.
See [native review procedure](NATIVE-RIGHTS-REVIEW-PROCEDURE.md) and
[release gate](RELEASE-GATE.md). Official [Cargo metadata](https://doc.rust-lang.org/cargo/commands/cargo-metadata.html)
and [GitHub-hosted runner documentation](https://docs.github.com/en/actions/using-github-hosted-runners/about-github-hosted-runners).
