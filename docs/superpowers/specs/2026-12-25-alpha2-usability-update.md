# Relayhush alpha.2 — native usability, Russian language, secure updates

## Approved outcome

Improve the real Rust/egui desktop from alpha.1 with a clean original dark graphite/mint native UI, Russian/English switch with nonsecret persisted preference, and a user-visible version check/download workflow for new compatible releases. Windows x64 text preview remains the supported public binary; experimental native media source remains available, but legal native SDK distribution gate is unchanged. No paid infrastructure, external accounts, user PC access, or mixing the separate no-FFmpeg experiment into this release.

## User experience

- Stable identity and clear login card with display name, server origin and optional session recovery, well-labeled rounded inputs, focus/hover, contrast, restrained spacing, helpful validation and language control. Never display credentials except explicit reveal; persist style/language/update preference, not bearer/TURN/session content.
- Original comfortable spaces rail, channel/friend navigation, current room and explicit call destination, grouped messages/avatars and readable composer. Useful loading/empty/error states, keyboard navigation, responsive/narrow layouts, dialogs instead of exposed debug controls. Preserve all working private-space/friend/channel/text, call/capture/hotkey/overlay control behavior and permission epochs. No fake controls or claimed media not in build.
- All fixed desktop labels and known status text localized EN/RU; unchanged user-created names/messages and clearly identified raw technical errors. Native overlay status localized when supported. Actual GUI screenshots in both languages and safe isolated synthetic local demo, not rendered mockups; record provenance. No physical Windows/gaming/device claim without devices.

## Update safety

- Official `paintdrip/relayhush` GitHub release metadata only, explicit alpha channel; semver strictly newer, Windows x64 and matching text/native flavor, no downgrade, source archive or cross-flavor. Verify metadata asset digest and exact SHA256SUMS entry/file, TLS + bounded validated GitHub CDN redirects. Version discovery and download run outside render thread; cancellable progress/errors/retry, at most one operation, stale result rejection; automatic startup check is user-visible/optional.
- Download into a new owned isolated temp folder; bounded HTTP and ZIP entries/bytes, no absolute paths, traversal, backslashes/ADS/Windows-reserved names or case-insensitive collisions, symlinks/nonregular files, no forged executable architecture or unexpected executables; discard own incomplete staging on error/cancel, preserve installation/database. Never execute arbitrary downloaded executables or overwrite existing installation without independently trusted signature/provenance.
- Current alpha release artifacts have GitHub digest/SHA256 integrity but no independent trusted publisher signature. Therefore current executable provides **verified download, not automatic install**: explicit action, verified path/open-folder and clear manual back-up/extract into a new folder/use previous build as rollback. No silent install, no secret signing key in source. Future trusted signed/provenance-authorized separate updater can apply transactionally only after current client exits, only known app-owned files; backup/rollback required. Do not fake automatic application or label hash as signature. Linux download/update explicitly unsupported for now.

## Verification/release

Separate core update fixtures (semver/flavor/release scope, bad digest/checksum, redirects, cancel, archive hazards, stage rollback/no existing files overwritten); language migration/switch; layout/keyboard and actual screenshot smoke; default and native workspace tests/lint Linux + Windows hosted; independently review locked dependency/notice graph for new text dependencies. Version `0.1.0-alpha.2` only after green CI and actual public asset verification; preserve alpha.1 tag and assets. Existing voice SDK and physical/WAN gates remain.
