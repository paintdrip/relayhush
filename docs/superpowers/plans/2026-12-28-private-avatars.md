# Private avatars — implementation plan

1. Server tests first: anonymous/foreign denied; upload/get/reset own and change;
   friend and shared-private-group allowed; blocked relationship denied even in
   same group; stale DM alone is not membership; malformed/oversize PNG rejected.
2. Dedicated bounded PNG route in `server/src/avatar.rs`: auth, safe DB blob keyed
   by account, strict dimension/allocation limits, original never retained,
   render into canonical 128-square PNG. No public image URL or filename.
3. Desktop dedicated avatar worker and session-scoped, bounded texture cache.
   Settings explicitly applies only selected PNG path or dragged PNG, or resets.
   Show profile, account footer, contacts, message authors and known voice user
   identities, use initials when absent. Never persist avatars or local paths.
4. Verify exact Windows text package dependency graph remains unchanged; run
   locked tests, strict Clippy, source archive guard, native text UI fixture
   using synthetic raster and actual two authorized account views. Record limits
   and evidence in docs; do not claim physical voice or Windows visual proof.
