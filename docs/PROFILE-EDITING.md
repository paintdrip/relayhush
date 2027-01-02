# Profile editing (native GPUI)

The signed-in **My profile / Мой профиль** pane edits the current account;
there is no GPUI clipboard path or drag-and-drop upload action. Choosing a
PNG uses the existing owner-bound Windows Common Item Dialog (single PNG
filter) or GPUI's Linux platform chooser (a working desktop file-picker
portal is required). Other file types fail validation. Legacy egui is kept
only for the historical developer renderer and is not the native member UI.

The selected local file is read once on a worker, with the same 2 MiB and
2048×2048 limits as the private avatar API. Only bounded static PNG raster
chunks are decoded. The circular preview displays a square cropped from
those immutable decoded pixels; use drag or the named direction and zoom
buttons. Zoom is clamped between 1× and 8× and the crop never extends
beyond the image. Only **Save photo / Сохранить фото** starts mutation;
canceling either chooser or crop leaves the remote image unchanged. Leaving
the profile or signing out discards pending selections; a stale selection
cannot open a crop in another login. The worker encodes a fresh canonical
128×128 PNG capped at 128 KiB and calls the existing authenticated private
avatar endpoint. The original source path and image metadata are not
transmitted. The Windows and Linux completion paths both reject obsolete picker
responses using the same account generation and selection serial. The regression
`replacing_a_native_avatar_pick_rejects_the_original_worker_reply` supplies an old
reply and verifies that the replacement selection stays pending. Removal is a separate action. The existing bounded authorization
cache, session generation and HTTP 401 handling remain in use.

Display name submits authenticated `PATCH /api/me` with a name of 1–64 UTF-8
bytes after trimming and no control characters. The server updates only
the authenticated user row's name; the response contains the same user ID
and no token. The control client does not reinitialize the call, account or
avatar session. Existing API queries join the user row for historical messages,
friend lists, direct-message titles and voice membership. Messages/call members
use their existing polling; the authorized friend and group lists refresh
alternately every eight seconds when the control queue is free, behind the
existing heartbeat. Reopening or recovering the account reads its persisted
name from the same server. An older server that lacks the endpoint rejects
renames; update the private control server before using this feature.

Implementation references: [GPUI platform path prompt](https://docs.rs/gpui/0.3.0/gpui/struct.App.html#method.prompt_for_paths),
[Windows Common Item Dialog](https://learn.microsoft.com/en-us/windows/win32/shell/common-file-dialog),
[image PNG decoder](https://docs.rs/image/0.25.10/image/codecs/png/struct.PngDecoder.html),
[SQLite UPDATE](https://www.sqlite.org/lang_update.html).

## Verification

Run the desktop and server test suites with the pinned Rust toolchain:

    cargo test --locked -p relayhush-desktop -p relayhush-server

The profile rename API regression checks unauthorized/invalid names,
attempted target-ID override, preserved account ID, peer account untouched,
and historical chat name convergence. The crop regression checks bounded
input, immutable decoded pixels, clamped panning and scaling, canonical
dimensions and malformed format rejection. The existing private avatar
API tests still cover access, normalization and cache/privacy behavior.

The Linux private avatar GUI scenario now invokes the ordinary GPUI file
chooser action against a test-only XDG FileChooser D-Bus service on the
existing isolated fixture bus; no production test bypass or alternate
path input is added. Only the authenticated owned synthetic client can
invoke that fixture service, and it returns only files authored inside
the disposable lab root. The test verifies picker and crop cancellation,
no upload before confirmation, replacement/removal, private access, and
peer display name convergence. This is a simulated desktop portal
response, not physical Windows Common Item Dialog or hardware evidence.
