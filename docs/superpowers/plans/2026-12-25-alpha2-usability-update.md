# Alpha.2 usability and update Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: use superpowers:subagent-driven-development or superpowers:executing-plans, TDD and verification before completion.

**Goal:** polish the native UI, persist EN/RU switch, deliver fail-closed verified compatible update discovery/download, and publish an accurately scoped new alpha after verification.

**Architecture:** separate UI/rendering from locale preferences and existing async control state; secure update crate does bounded release/asset validation outside UI thread and returns staging-only result; packaging and review remain separate CI gates.

**Tech Stack:** Rust 1.101, egui/eframe, serde, locked HTTPS client/semver/ZIP/SHA dependencies, Axum SQLite unchanged, Windows hosted CI.

**Spec:** `docs/superpowers/specs/2026-12-25-alpha2-usability-update.md`.

## Global constraints

- Separate branch from verified main `0188660a...` exact tree, no no-FFmpeg experiment merge, version alpha.2 new tag only after green CI. Preserve alpha.1.
- No user PC access, no paid services, no native SDK binary, no unsafe game injection or weakened media/auth privacy.
- No unsigned automatic installation; verified staging and explicit manual fallback, no signer secret in Git. Exact updater source/flavor/digest/ZIP scope.

## Tasks

- [ ] Locale: `crates/desktop/src/lib.rs`, `i18n.rs`, non-main platform/voice/peer/appaudio/key UI. Persist `Language::{English,Russian}` and startup check; old preference migration test RED/GREEN; known static messages translated, user content preserved; native HUD Unicode status only, no game injection.
- [ ] Main UI: `main.rs`, `theme.rs`; preserve non-rendering logic, modern login/nav/chat/controls; integrate update_ui and locale API; focused layout/composer tests RED/GREEN; actual synthetic screenshots EN/RU, check contrast and keyboard/narrow layout.
- [ ] Updater crate: typed offers/results/strict official transport, matching alpha semver/assets, digest/checksum/ZIP guards, one cancellable staging operation, rollback of partial staging and existing files untouched; unit fixture tests RED/GREEN. No unsigned apply.
- [ ] Update UI controller: `update_ui.rs`, one background job generation, settings/startup/manual checks, banner, progress/cancel/error, safe verified folder open and explicit manual rollback/apply guidance. Stale/duplicate/cancel test RED/GREEN, localized labels.
- [ ] Integration: version/lock/notice graph, complete local default/native checks, actual GUI captures, independent code/security/UX review, inspect public text build package and update provenance. Hosted Windows/Linux PR CI green; merge/re-run main, new alpha tag only if verified assets/downloads/names/hashes, no native binary.

## Review focus

- Old prefs without new fields and RU↔EN changes while settings/voice status visible; no bearer/TURN persistence.
- Narrow UI and keyboard input focus including multiline composer; no hidden active room/share/mute controls or disabled fictional features.
- API draft/equal/older/wrong flavor/wrong URL, missing/corrupt digest/manifest, redirects, races and error recovery; no auto-execution of an unsigned ZIP.
- Malformed ZIP with traversal/ADS/duplicates/symlink/oversize and canceled/failed staging; do not touch current install/database, preserve manual rollback.
- New Rust dependency notice audit exact Windows-host scope; actual public package smoke and version; alpha.1 unchanged.
