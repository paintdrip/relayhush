# Final path recovery

> **For agentic workers:** Follow systematic debugging and TDD; execute the ordinary source-only checks before considering a separately authorized exact final run.

**Goal:** Correct the two identified path assumptions in first-attempt final run [52787601432](https://github.com/paintdrip/relayhush/actions/runs/52787601432/job/163392221509), without changing a codec, entitlement, acceptance, evidence, recipient or release gate.

**Architecture:** Keep the real Cargo `compiler-artifact` record as the only archive identity, and require a canonical local file in the exact isolated target/profile/package unit. Use a canonical absolute sibling build root for the exact three already allowlisted upload destinations. Do not retry or edit the first frozen ref.

**References:** [Cargo build-directory layout v2](https://blog.rust-lang.org/2026/03/13/call-for-testing-build-dir-layout-v2/), [Cargo build cache](https://doc.rust-lang.org/cargo/reference/build-cache.html), [Cargo JSON messages](https://doc.rust-lang.org/cargo/reference/external-tools.html#json-messages), [pinned uploader](https://github.com/actions/upload-artifact/tree/ea165f8d65b6e75b540449e92b4886f43607fa02).

- [x] Reproduce the old `release/deps` guard with Cargo 1.101.0 on an ordinary Windows-2022 job using an own inert path dependency and the real Rust JSON output. It does not link WebRTC or prove the actual candidate.
- [x] Reproduce the old `workspace/../` upload rejection using three tiny own text fixtures; independently observe exact canonical absolute single-file, tree, and three-file uploads. One-day retention, no native bytes.
- [ ] Update `relayhush_rlib` to accept the exact observed nested layout and preserve strict unique successful fresh artifact/package/filename/canonical-root checks. Reject adjacent/outside package, wrong profile/target, symlinks, malformed JSON, fresh/duplicate rows, unapproved names. Explicitly pin intermediate build dir to the fresh exact target for desktop/server and their same-host recheck.
- [ ] Reuse exactly the preflighted canonical sibling root in the final workflow; no `..`, broader glob, stage/recipient changes, or additional file export. Re-test all scoped workflow controls and the real ordinary Windows probe.
- [ ] Run ordinary CI, document exact proof and any limitation, and source-only merge if green. No special ref creation, approval record, or release without a fresh exact user authorization and actual independent gates.


Historical exact host proof: [run 52797160167, job 163425128867](https://github.com/paintdrip/relayhush/actions/runs/52797160167/job/163425128867). The actual local Rust compiler record showed a nested build unit and 3150-byte own fixture archive; the old resolver rejected exactly `fresh release deps root absent or redirected`. The real uploader reproduced the same `Invalid pattern ... Relative pathing '.' and '..' is not allowed.` Three harmless text artifacts succeeded (189, 336, and 517 bytes, one-day retention). This does not certify candidate rights/installer. All `-r2` lanes are only prepared in source until separately authorized; old runs and refs remain untouched.
