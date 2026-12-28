# Private profile avatars

In Settings → Account & appearance → Profile avatar (Настройки → Аккаунт и
оформление → Аватар профиля), drag a local PNG into the profile controls or
paste its full local path. On Windows, **Choose file… / Выбрать файл…**
opens the native system PNG file dialog and fills the selected path; nothing is
uploaded by the dialog itself, and cancellation leaves the previous selection
and avatar unchanged. Click **Upload avatar / Загрузить аватар**.
**Remove avatar / Удалить аватар** restores initials. In this alpha, JPEG,
SVG, remote image URLs and other file types are intentionally unsupported.
Use a PNG up to 2 MiB, at most 2048 × 2048 pixels; the server center-crops
to a 128 × 128 static raster. Nothing uploads when merely selecting a path.
The path is cleared on success and never persisted, logged or sent to the server.

Avatars appear in the account/profile, friend contacts, message authors, and
known authenticated peer or SFU user identities in the voice UI. Unknown
identities and unavailable pictures fall back to initials. Old servers
without this API continue to display initials. Images are not public URLs.

## API and storage

All routes require the existing bearer session:

- `POST /api/me/avatar`, exact `Content-Type: image/png`, raw PNG body;
  returns 204 on successful replacement. No foreign user ID is accepted.
- `DELETE /api/me/avatar`, 204 idempotently resets the authenticated account.
- `GET /api/avatars/{user_id}` returns canonical PNG or an indistinguishable
  404 for absence or no access. Invalid/expired credentials return 401.
  Access is self, accepted friend, or membership of the same top-level private
  group; blocks in either direction override other relationships. A pending
  friend request or old DM row does not grant access. Every GET rechecks ACL.
  Responses are `Cache-Control: no-store` and `nosniff`.

The server authenticates before reading the bounded body, permits only two
concurrent avatar uploads, applies an eight-second read timeout, checks the PNG
signature/IHDR dimensions before decoder allocation, strips ancillary metadata
chunks before decoding, rejects unknown critical chunks, applies decoder bounds,
crops before resizing, and writes a freshly encoded RGBA PNG into a SQLite
BLOB keyed by user ID (max 128 KiB). The original file is not retained. Existing
databases gain the avatar table idempotently. Removal is logical deletion;
operators still control SQLite WAL, snapshots and backups, and this does not
promise forensic erasure or end-to-end encryption.

The desktop uses two bounded background workers and a memory-only cache of at
most 128 textures (128×128 RGBA each). Cached images expire after 12 seconds;
the app never displays expired textures while refreshing. Current account,
endpoint or observed relationship changes clear the cache, stale responses
cannot restore it, sign-out clears paths/images, and no credentials are
put into URLs. A formerly authorized viewer could previously have saved a
picture; access control cannot retract copies already obtained.

## Verification

- `cargo test -p relayhush-server --test avatar_api --locked` exercises actual
  authorized routes with synthetic PNGs (upload/get/change/reset, cross-user
  access, relationship changes, private group membership, stale DM, block,
  metadata/size/type validation and DB restart).
- `cargo test -p relayhush-desktop --bin relayhush-desktop avatar_ui::tests --locked`
  exercises bounded canonical decode and cache generation/expiration.
- `scripts/smoke_avatar_ux.py` drives two separate fictional native text clients over
  the isolated local server, tests profile upload, contact/chat display,
  replacement and reset using actual owned window pixel checks. The branch CI
  records only synthetic screenshots; no physical Windows/voice proof.
- PNG uses the already pinned `image=0.25.10` codec with default features disabled;
  the Windows notice scope is intentionally unchanged. The separate Windows
  branch job runs the existing fail-closed exact graph/license/notice collector.
  The normal release workflow still audits PE linkage and the final text ZIP.

Primary references: [image 0.25.10 decoder limits](https://docs.rs/image/0.25.10/image/struct.Limits.html),
[PNG decoder](https://docs.rs/image/0.25.10/image/codecs/png/struct.PngDecoder.html),
[egui 0.31.1 texture loading](https://docs.rs/egui/0.31.1/egui/struct.Context.html#method.load_texture),
[Axum 0.8 body caps](https://docs.rs/axum/0.8.9/axum/body/fn.to_bytes.html),
[SQLite BLOB storage](https://www.sqlite.org/datatype3.html).

## Actual two-client evidence (2026-12-28)

[Hosted run 52259379199](https://github.com/paintdrip/relayhush/actions/runs/52259379199)
at [source 29451c19e4639a2698171b306e0d5fd9d44ea357](https://github.com/paintdrip/relayhush/commit/29451c19e4639a2698171b306e0d5fd9d44ea357)
passed both jobs: Linux formatting, all locked workspace tests, strict Clippy,
compiled native text GUI, and the actual two-client Xvfb interaction; Windows
avatar API tests (3 passed) and exact reviewed text scope collector
(224 packages and pinned Rust toolchain notices). The Windows notice graph is
unchanged; this was not Windows GUI, native voice, or a full PE package build.

The real desktop selected and uploaded a synthetic solid magenta PNG from
Morgan's profile, without directly uploading through the fixture API.
The API returned the normalized 128×128 image. A separate Jules native
desktop signed in, opened the contact window and private chat, and rendered
the same pixels next to Morgan's messages. Morgan used the real profile
controls to replace it with a cyan image and then remove it; the already-open
Jules chat displayed cyan after cache revalidation and returned to initials
after removal. Both clients were separate native processes, isolated profiles,
fictional identities and one loopback server. We visually inspected the profile,
contacts, chat, replacement and initials images; all are unedited dark-theme
Linux/Xvfb captures, not physical Windows or media-device evidence.

| Actual 1180×760 PNG | SHA-256 |
| --- | --- |
| [Morgan's updated profile](screenshots/avatar-profile-uploaded.png) | `6455c91a897674bd7caccce7da44870bb157fca601562eb406f4b3fd5c8e3fa6` |
| [Jules sees Morgan in chat](screenshots/avatar-peer-chat.png) | `1ded96e6d8819495f7ee42b2412be80ef3dc9f3cb15064acf52f092a293838c0` |
| [Jules sees replacement](screenshots/avatar-peer-changed.png) | `110b7d360e8462957305250f10a46a0dbb03bcedbf225ac742de9b0e1f04d121` |
| [Jules sees initials after removal](screenshots/avatar-peer-removed.png) | `77b26db47b9cfc8b9fa51917aaca3427544014e25ced4d73776e02ee92298fa1` |

The artifact also contains the actual contact image (SHA-256
`c9585d7174abeb5795cbec2f3e25c1b452f1b93904ebefad2dab41cd8b2f321e`),
profile before upload and pre-chat home. [Exact original artifact
18035163189](https://github.com/paintdrip/relayhush/actions/runs/52259379199/artifacts/18035163189)
SHA-256 `0d6fdcbb3dc1d1ae7d19f115347bdd9a3351cffedcbacee13ff10199bb9b8f2a`.
No real faces or personal files were used.

## Windows native picker

The Windows picker uses the already pinned windows-rs 0.62.2 Common Item
Dialog (`IFileOpenDialog`), a single PNG filter, an existing filesystem path,
no recent-document addition, and the no-current-directory-change option.
It verifies the parent HWND belongs to the running application, runs on a
dedicated STA COM worker and returns only a selected path to the current
session. No shell command, third-party file-picker package, automatic upload
or logging of selected paths is involved. The regular path/drag-and-drop
fallback remains available if the dialog cannot open; Linux keeps that fallback.

The isolated Windows CI test opens the real system dialog with a unique
synthetic title, interacts only with a verified test-owned HWND/control and
checks cancel and selection of a synthetic file. It captures no user desktop or
screenshots. The same job runs the existing exact PE import and notice audit;
normal release packaging remains its own gate.

References: [Microsoft Common Item Dialog](https://learn.microsoft.com/en-us/windows/win32/shell/common-file-dialog),
[windows-rs 0.62.2 IFileOpenDialog](https://microsoft.github.io/windows-docs-rs/doc/windows/Win32/UI/Shell/struct.IFileOpenDialog.html).

### Windows picker evidence (2026-12-28)

- [Windows build, tests, Clippy, PE imports and notices, run 52262601221](https://github.com/paintdrip/relayhush/actions/runs/52262601221/job/161619904207)
  at production picker source [05e2579](https://github.com/paintdrip/relayhush/commit/05e2579c6d0242bb1177f7a898cb73982a2a8670)
  passed the platform and desktop cancellation-selection tests, strict Windows
  Clippy, both actual text EXE builds, linker maps/import allowlists and the
  exact 224-package reviewed notice collector. Its isolated dialog opened,
  cancelled and activated Open, but the first selection fixture's literal
  pathname check failed, so that job as a whole was red.
- [Corrected isolated dialog fixture run 52264539696](https://github.com/paintdrip/relayhush/actions/runs/52264539696/job/161626263733)
  at source [cb92ab3](https://github.com/paintdrip/relayhush/commit/cb92ab3c60a95fc9556d8f8bdd1de4a8b2d880d3)
  passed formatting, locked Windows platform tests, strict Clippy and the
  actual system dialog test. The test-only refinement opened a known synthetic
  folder with the PNG basename, verified the owned Open control and canonical
  selected-file identity, and bounded the modal duration. The real system
  dialog reported `NATIVE_PICKER_CANCEL_PASS` and `NATIVE_PICKER_SELECT_PASS`
  (1.51-second lab). Both actions left process working directory unchanged.
  No personal paths, photos, user desktop or audio were captured.
- The unchanged production path was PE/notice-verified in the earlier job;
  the retest modified only the fixture and its CI harness. Actual Windows
  egui rendering of the profile button remains distinct from this verified
  Windows system-dialog behavior. The final normal release workflow retains
  its independent PE/package gates.
