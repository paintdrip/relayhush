# Chat metadata

Native GPUI displays system-local chat time while keeping UNIX UTC seconds on
the wire. Same local calendar day uses HH:mm, previous calendar day uses
Yesterday/Вчера, and older timestamps include date and time. The copy button
copies exactly the message's text, without author, time or other metadata.

The existing history array is wire-compatible: messages now have additive
`reactions` (emoji, count, mine) and `pinned` keys. The normal two-second
history poll refreshes these keys without clearing otherwise unchanged history.
On older servers the client defaults missing fields to empty/false.

- `POST /api/spaces/{room}/messages/{id}/reaction` accepts a whitelisted emoji
  and desired boolean `selected`. Repeated same requests are idempotent.
- `POST /api/spaces/{room}/messages/{id}/pin` accepts desired boolean `pinned`.
  Only the owner of the enclosing private group can pin/unpin; direct
  conversations do not imply owner privileges.
- `GET /api/spaces/{room}/messages/pinned` is readable by current authorized
  room members, up to 30 entries, even if a pinned item left the 100-message
  history window. Open pin lists refresh with the existing history poll.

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

References: [Chrono local timezone](https://docs.rs/chrono/0.4.46/chrono/struct.Local.html),
[SQLite unique constraints](https://sqlite.org/lang_createtable.html#uniqueconst),
[GPUI clipboard](https://docs.rs/gpui/0.3.0/gpui/struct.ClipboardItem.html).
