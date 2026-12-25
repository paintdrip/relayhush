# Managed desktop production-binary lifecycle lab Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: use superpowers:subagent-driven-development or superpowers:executing-plans, TDD, systematic-debugging, independent review and verification-before-completion.

**Goal:** verify real production-built managed manager+desktop lifecycle and failure recovery on a disposable standard Windows x64 runner, not a real user install.

**Architecture:** private `#[cfg(test)]` fixture initialization/staging using shared exact manifest/held ZIP extraction and trusted fresh UUID root. Production token gates unchanged. Use actual production `ChildSession`/`StoreSwap` runtime and real eframe GUI binary process lifecycle plus installed stable manager executable. Separate isolated no-publish workflow creates two actual compiled desktop versions and an intentional version mismatch.

**Tech Stack:** Rust 1.101 MSVC, egui/eframe 0.31.1, Windows Job Objects/known-folder, rusqlite journal, existing package/notice scripts.

**Spec:** [design](../specs/2026-12-25-managed-desktop-e2e-design.md).

## Global constraints

- Standard hosted Windows only, one explicit branch trigger `managed-desktop-e2e-lab`, timeout ≤45 minutes, contents read, no upload/release/tag, no owner PC, no real data, no voice.
- No production unsigned fixture acceptance, no public token constructor, no arbitrary path writes, stable manager copied only from actual verified fixture inventory. Test bootstrap compiled only under `#[cfg(test)]`, explicit `GITHUB_ACTIONS=true` + `RELAYHUSH_MANAGED_E2E_ALLOWED=1`.
- Actual old alpha.2 and new alpha.3 managed desktop PE; intentional alpha.4 manifest with alpha.3 desktop proves mismatch rollback. Source manifests restored exactly. Production verification remains exact official GitHub repo/workflow/main/commit; prior successful corrected verifier evidence separately required.

## Tasks

1. Store: refactor `extract_artifact` to private exact held file+version/digest/manifest function; `#[cfg(test)] pub(crate) ManagedStore::fixture_initialize_archive(path:&Path,version:&str,digest:&str)` and `fixture_stage_archive(&mut self,path:&Path,version:&str,digest:&str)` share production extraction+layout without public bypass. Test fixtures malformed manifest/hash/path and preserve actual production preexisting tests, strict lint; independent review.
2. Runtime: refactor thin manager main to library runtime module (same real functions), add `#[cfg(test)]` fixture-only source in `StoreSwap::stage`, no flag or release API. Ignored library lab function consumes exact env OLD/NEXT/BAD ZIP and SHA. Actual owned processes, nonce/version READY, test-only exact owned HWND WM_CLOSE stimulus after production signal (not a real Install click), active candidate canonical prefs rewrite/reopen and mismatch rollback/restart. Production stable manager boot/restart observed with fresh mailbox/writer lock and only test-owned manager Child terminated for Job cleanup. Synthetic endpoint and unrelated dummy SQLite/portable sentinels. Bounded failure stages, no arbitrary cleanup. Review actual eframe preference storage format and activation/close conditions.
3. Packaging: `scripts/build_managed_e2e_fixtures.ps1`, exact Windows workflow `managed-desktop-e2e-lab`; actual baseline release package existing audit, workspace package version alpha.3 temporary + exact restore + actual desktop build/audit, next package and mismatched alpha.4 fixture manifest, all production ZIP validators and exact SHA. Invoke exact ignored test only on disposable standard runner. No assets/upload.
4. Integration: local Rust fixtures/strict Clippy/Python policy, Windows exact source types if available, independent review of no production bypass; upload exact tree once to trigger bounded CI. Pass only on real built PE+GUI READY/restart/rollback/managed prefs and external dummy bytes unchanged. Any actual GUI/renderer/IPC failure is blocker until diagnosed and separately approved; no nominal release.
5. Release only if actual full integration PASS and additional exact managed alpha.3 release build/attestation/public assets verified on fresh versioned pipeline with source, README and acceptance matrix. No alpha.2 asset overwrite, voice remains blocked, release is managed text-preview only with explicit initial installation and no automatic portable/server migration.
