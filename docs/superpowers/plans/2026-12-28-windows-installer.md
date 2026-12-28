# Windows installer implementation plan

**Goal:** test a no-admin native MSI lifecycle on hosted Windows while keeping native redistribution blocked.

**Architecture:** Python validates fixed explicit payload inventory and generates WiX source, Windows SDK/WiX compiles one offline MSI; production and fixture identities never overlap.

**Spec:** docs/superpowers/specs/2026-12-28-windows-installer-design.md

- [ ] RED: unittest fail-closed native mode, fixture rejects tamper/extra/unsafe paths, generates only fixed per-user MSI, no arbitrary custom code.
- [ ] GREEN: deterministic generator and CLI, reviewed fixture/native identities, immutable hash inventory, strict gate failure.
- [ ] Run tests; add branch-only Windows lifecycle lab; fixture build/upgrade/uninstall as independently created standard local account, exact file digest, shortcut/launch, preserve data, reject downgrade.
- [ ] Verify and document exact evidence/limits; no release or uploaded installer.
