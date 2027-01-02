# Chat metadata

Native GPUI displays system-local chat time while keeping UNIX UTC seconds on
the wire. Same local calendar day uses HH:mm, previous calendar day uses
Yesterday/Вчера, and older timestamps include date and time. The copy button
copies exactly the message's text, without author, time or other metadata. The
current default GPUI and stable-client both select the pinned Chrono clock via
`gpui-shell`. The historical `--no-default-features` technical text fallback
keeps its original explicitly labelled HH:mm UTC without a timezone library.
It does not approximate local time using today's offset (which may be wrong
across daylight-saving changes). UTC transport fields and copying the exact
message are unchanged.

The current native chat displays one compact, keyboard-accessible ⋯ action per eligible message for Copy text and authorized Pin/Unpin. Escape closes the local disclosure and returns focus to its trigger. The disclosure is scoped to the current account, room, message and view generation; leaving or reselecting a room invalidates old actions. Reactions are not displayed or actionable in the current client.

For older clients the existing history array remains wire-compatible: messages have additive
`reactions` (emoji, count, mine) and `pinned` keys. The normal two-second
history poll refreshes these keys without clearing otherwise unchanged history; reaction data remains invisible in the current client.
On older servers the client defaults missing fields to empty/false.

- `POST /api/spaces/{room}/messages/{id}/reaction` accepts a whitelisted emoji
  and desired boolean `selected`. Repeated same requests are idempotent.
- `POST /api/spaces/{room}/messages/{id}/pin` accepts desired boolean `pinned`.
  Only the owner of the enclosing private group can pin/unpin; direct
  conversations do not imply owner privileges.
- `GET /api/spaces/{room}/messages/pinned` is readable by current authorized
  room members, up to 30 entries, even if a pinned item left the 100-message
  history window. The GPUI pin bar is visible only when the current history snapshot contains a
confirmed pin. The ordinary poll opts into `?include_pins=true`, which returns
`{messages,pinned}`: latest 100 history rows and up to 30 lightweight summaries
ordered by pin time. No additional poll is started, no full older text/image is
fetched merely to render the bar. Older servers continue returning the legacy
array; in this compatibility mode loaded-history pins display and opening the
list may use the pre-existing authorized pinned-list route. All-older pins
require a server supporting the new snapshot contract.

Click or Enter/Space on **Pinned message / Закреплённое сообщение** uses a
stable message ID to scroll the actual history, not a copied card. The numeric
selector **All pinned messages / Все закреплённые сообщения** appears for two or more pins and shows compact
previews and owner-only Unpin; for just one pin the original message menu retains owner Unpin without a redundant selector. Text previews are bounded to 96 Unicode scalar
values and one visual line; image pins read Photo/Фото with the short caption when present. If the confirmed target
is outside the latest history window, its explicit activation requests
`GET /api/spaces/{room}/messages/{id}/pinned-context`, at most 41 actual nearby
rows and the anchor ID. Current membership and active pin must be verified by
the server. A temporary context replaces only the timeline; **Back to latest /
К последним** or Escape returns to the latest history. Polls update pin metadata
without changing an anchored viewport. In the latest rolling window, if the
reader is away from the tail, the visible stable top row and its measured
in-row offset are preserved when the oldest rows fall out of the 100-message
limit. There is no assumed row height or sticky pin lock. A same-account
message sent from another device is still a normal poll, not a local send.
Only an actual current-window send receipt, the existing tail follow, or an
explicit navigation can move the reader to the tail. Removing an anchor discards its temporary
window, and navigation, denials, invalid/mismatched responses and stale request
tickets cannot recreate it. No arbitrary pagination, background context read,
reaction action, or additional permission is introduced.

All operations use the existing authenticated control origin, exact room
membership and message-to-room match. An old message ID grants no access.
Reactions expose only aggregate counts and the viewer's own selection.
The tables are created idempotently; no message history migration or deletion
is needed. No new backend endpoint fetches any public resource.

Verification:
`cargo test -p relayhush-server --test chat_metadata --offline --locked` exercises
two fictional members, an outsider and wrong-room mutation, aggregate counts,
idempotence, owner-only pinning and unpinning. The native desktop compiles
with `cargo check -p relayhush-desktop --tests --offline --locked`.

References: [GPUI ScrollHandle stable-child index](https://docs.rs/gpui/0.3.0/gpui/struct.ScrollHandle.html), [Telegram multiple-pin interaction (behavior only, not assets or permission model)](https://telegram.org/blog/pinned-messages-locations-playlists#multiple-pinned-messages), [Chrono local timezone](https://docs.rs/chrono/0.4.46/chrono/struct.Local.html),
[SQLite unique constraints](https://sqlite.org/lang_createtable.html#uniqueconst),
[GPUI clipboard](https://docs.rs/gpui/0.3.0/gpui/struct.ClipboardItem.html).

## Private PNG screenshots and photos

Use the **paperclip / Прикрепить изображение** at the chat composer or Ctrl+V with the focused conversation field, then inspect the local preview. Ordinary text pastes exactly once in all text fields; mixed text/image content exposed by the platform prioritizes text. Image-only PNG or the native Windows bitmap fallback is read only after the explicit paste action, never on hover/focus/timer. Only **Send image / Отправить изображение** uploads. Cancel or switching account/room destroys the draft;
a late picker/decoder completion cannot recreate it. Windows uses the existing
owned native PNG picker; native-image clipboard input can be RGBA via the
existing pinned arboard image-data support. Other platforms use GPUI's
clipboard PNG and native file-selection APIs.

Only static PNG is accepted. Original and canonical PNG payloads are capped at
8 MiB, 4096 pixels per side, 12 million pixels total, and 8-bit channel depth.
Original filenames, paths, metadata, color profiles and animation chunks are
never uploaded or stored. The client previews bounded decoded pixels and
re-encodes before sending; the server independently validates and re-encodes.
There is no general-file upload or arbitrary remote image URL feature.

- `POST /api/spaces/{room}/messages/image` accepts a raw PNG body and inserts
  the message and canonical PNG/thumbnail as one SQLite transaction. No
  upload occurs while preparing a draft. Server authorizes before reading
  and again before committing after decode. Room image quota: 256 MiB.
- `GET /api/spaces/{room}/messages/{id}/thumbnail` and
  `GET /api/spaces/{room}/messages/{id}/image` recheck current authenticated
  room membership and exact message-to-room association. Both are PNG with
  `Cache-Control: no-store` and `nosniff`. Thumbnail fits 320×240, max 512 KiB.
  Message history contains only dimensions and size, not image bytes.
- Preview/open fetches are explicit (lazy). Full view uses the conversation
  area; there is one viewer and one draft in memory, no disk cache. Actual
  account/room denial or navigation clears displayed image and local draft.
  Images stored by the server are covered by the same private-room and
  operator trust model as text, not end-to-end encryption or forensic erasure.

The actual server fixture covers approved upload, malformed, oversized and
wrong MIME refusal, thumbnail/full retrieval by another room member, outsider
and cross-room denial. Desktop fixtures cover static PNG bounds, exact scoped
draft generation and approved image transport without accessing user files,
clipboard, audio devices or physical Windows. The desktop uses existing locked
Chrono/arboard/image dependencies; Windows binary/package acceptance and exact
updated rights graph still require their separate gates.

References: [Axum bounded body](https://docs.rs/axum/0.8.9/axum/body/fn.to_bytes.html),
[image PNG decoder](https://docs.rs/image/0.25.10/image/codecs/png/struct.PngDecoder.html),
[image limits](https://docs.rs/image/0.25.10/image/struct.Limits.html),
[arboard image read](https://docs.rs/arboard/3.7.0/arboard/struct.Clipboard.html#method.get_image).

Leaving the chat surface (settings, profile, another pane, or switching from
the text view to the call grid) abandons the unconfirmed image draft and current
viewer and invalidates pending local selection/fetch results. An upload already
confirmed by the Send image action is not silently retried or falsely claimed
canceled. Escape closes an open or still-fetching chat image before ordinary
back navigation; screen-sharing fullscreen/selection-specific handlers retain
their own precedence.

Attachment download permits remain owned by the response bytes until the body
and all transport clones are consumed/dropped. This is verified with two
unconsumed responses, rejection of a third, drop/recovery and a held body-data
clone. The pinned [Bytes owner API](https://docs.rs/bytes/1.12.2/bytes/struct.Bytes.html#method.from_owner)
supports this without adding a dependency.

Send and Cancel use the exact locally displayed image generation; a delayed
activation from an older preview cannot send or erase a replacement in the same
room. Pin actions carry the desired state from their displayed label rather than blindly inverting a newer synchronized value. Legacy reaction storage, access rules, and endpoint remain unchanged for older clients.

The ordinary owned Xvfb fixture seeds a legacy reaction, checks that the current chat shows no reaction controls or old dual attachment buttons, exercises Enter/Space/Escape and exact message copy, then transfers a synthetic PNG via Ctrl+V. It observes the local preview, cancels and proves no server message appeared, then pastes again and explicitly sends. The conversation screenshot is captured in the ordinary compact state.

The active chat surface is the actual resolved native layout, not merely a selected room. Narrow `NavigationOnly` (including entering it by resizing) closes ⋯, discards unconfirmed image draft/view, and revokes late paste/picker/fetch scope; collapsing or reopening the wide sidebar does **not** close the still-visible chat. A confirmed upload is not silently retried or claimed canceled. The ordinary Xvfb fixture verifies both narrow navigation and resize transitions against the private server.

For the Windows native bitmap fallback only, capture the [GetClipboardSequenceNumber](https://learn.microsoft.com/windows/win32/api/winuser/nf-winuser-getclipboardsequencenumber) value before the focused GPUI paste read. Zero, changed or unavailable snapshots cancel the fallback. The deferred read checks the original sequence before locking, again after the pinned arboard `get()` opens and owns the clipboard and before consuming any image bytes, then checks after the locked read before decoding/preview. Changed data is discarded, never displayed or uploaded; owned GPUI PNG and ordinary text are unchanged. The ephemeral sequence is never logged or saved.

Windows GPUI 0.3.0 already reads `CF_DIB` under its platform clipboard lock and prepends `BITMAPFILEHEADER`: the current client consumes those event-owned BMP bytes directly, with no deferred native clipboard access for this route. Only bounded uncompressed BI_RGB 24/32-bit raster data (the standard screenshot case) is accepted, including top-down and bottom-up rows with DWORD padding; the unused high byte of BI_RGB32 is opaque, not alpha. This normalizes to the same static PNG preview and explicit Send workflow, retaining the existing PNG-only picker and transport. A separately exposed `ExternalPaths` entry is not a copied text string and never becomes chat content or an attachment path; actual copied text still wins mixed image/text input. References: [pinned GPUI Windows clipboard source](https://docs.rs/crate/gpui_platform_windows/0.3.0/source/src/clipboard.rs), Microsoft's [BITMAPINFOHEADER](https://learn.microsoft.com/windows/win32/api/wingdi/ns-wingdi-bitmapinfoheader) and [BITMAPFILEHEADER](https://learn.microsoft.com/windows/win32/api/wingdi/ns-wingdi-bitmapfileheader). Local regressions verify the owned bitmap classification, path rejection, color channels, padding, orientation, reserved alpha and invalid dimensions/headers. Native Windows acceptance still uses an actual `Clipboard.SetImage` bitmap and Ctrl+V, not a PNG substituted by the fixture.

The native Windows synthetic fixture localized the remaining failure to an owned `BI_BITFIELDS` DIB, after a real scoped Ctrl+V (plain text paste/clear passed independently). The bounded parser now accepts standard 16-bit RGB555/RGB565 and 32-bit RGB/BGR888 masks. It checks the external masks for the 40-byte BITMAPINFOHEADER and embedded masks in extended headers; the pinned GPUI 0.3.0 CF_DIB converter always adds twelve bytes to `bfOffBits` for bitfields, including headers with embedded masks. The parser derives the actual packed DIB raster offset, tolerates only that precise offset discrepancy, rejects ambiguous gaps, unsupported masks, linked/embedded profiles, truncated rasters and nonopaque explicit alpha (straight-versus-premultiplied interpretation is not established by this clipboard representation). Without a declared alpha mask the raster is opaque. The resulting preview/send workflow and PNG-only file picker/transport are unchanged. See Microsoft's [BITMAPINFOHEADER](https://learn.microsoft.com/windows/win32/api/wingdi/ns-wingdi-bitmapinfoheader), [BITMAPV4HEADER](https://learn.microsoft.com/windows/win32/api/wingdi/ns-wingdi-bitmapv4header), [BITMAPV5HEADER](https://learn.microsoft.com/windows/win32/api/wingdi/ns-wingdi-bitmapv5header) and [pinned conversion source](https://docs.rs/crate/gpui_platform_windows/0.3.0/source/src/clipboard.rs). Correctness of actual Windows preview pixels, cancellation and send is still a native CI acceptance gate.

The native image preview has a dedicated accessibility `Label` for its visible caption (Windows UIA `ControlType.Text`, Linux AT-SPI `label`), separate from the preview `Image` role and Send/Cancel controls. Small canonical PNGs display and announce `Предпросмотр PNG-вложения · <1 КБ` / `PNG attachment preview · <1 KB` instead of `0.0 MB`; larger sizes use localized KB/MB captions. Both hosted desktop smoke paths check the exact tiny-caption role and visible bounds, independently of image pixels and consent/server-row checks. See [AccessKit Windows role mapping](https://docs.rs/crate/accesskit_windows/0.34.0/source/src/node.rs) and [AT-SPI role mapping](https://docs.rs/crate/accesskit_atspi_common/0.19.1/source/src/node.rs).

The pinned AccessKit `Role::Label` exposes its text from `Node::value` rather than `Node::label`: both Windows UIA Name and AT-SPI Name use that value. Consequently GPUI sets `aria_value` to the exact rendered caption. This is the documented static-label contract, not an editable control. See [AccessKit 0.24.1 text property contract](https://docs.rs/accesskit/0.24.1/accesskit/struct.Node.html#method.set_label), [consumer 0.38.0 label source](https://docs.rs/crate/accesskit_consumer/0.38.0/source/src/node.rs), and each pinned platform adapter above. The hosted synthetic caption check still requires the exact complete localized Name, native label/text role and positive bounds. On failure it emits only fixed Exact/Empty/Other name counts from owned synthetic controls, never their contents.
