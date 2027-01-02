# GPUI first-run sign-in

The default invitation form has only an invitation and display name. Its placeholder
uses the reserved `.invalid` example origin with an ellipsis, not a valid token.
The real invitation is `<https-origin>/invite#<43 URL-safe base64 characters>`;
loopback HTTP is supported for development (only). The UI never transmits example
text and only exposes a parsed server origin in the validation hint. Display names
follow the existing server's trimmed 64 UTF-8 byte limit. Errors appear after an
explicit paste or attempt to join; correcting input clears an old form notice.
The manual-recovery path still requires a separately entered plain origin and a
user-copied recovery key: an invitation cannot serve as that destination.

When the OS credential vault is available, a new signed-out form selects Remember
by default. The user can uncheck it before submission. The opt-out does not erase
an independently existing saved credential. Continue is a separate primary action
for the saved origin before entering another invitation; it never consults that
invitation to choose a token's destination. Signing out or forgetting a saved
login follows the existing exact-origin vault rules. A new login on a different
server will not overwrite the old one automatically; the form explains how to
forget the previous login. On platforms without a vault the choice is not shown
and there is no attempt to persist a token. Tokens remain in the native Windows
credential vault (not preferences), and recall still validates the canonical origin.

Run `cargo test -p relayhush-desktop --locked --features gpui-shell` and the
synthetic Linux `scripts/smoke_gpui_window.py` workbench fixture documented by
`gpui-workbench.yml`: that fixture now verifies errors stay hidden until submit,
a corrected invitation removes the warning, and invitation entry reaches a real
private loopback group. Linux screenshots are not Windows credential-vault proof;
verify remembered continuation, unchecking Remember, independent previous origin,
error correction and keyboard navigation on the actual Windows build under its
normal user profile, without exposing keys or invitations in screenshots.

References: [GPUI accessibility](https://gpui.rs/docs/app/accessibility/),
[GPUI focus](https://gpui.rs/docs/concepts/focus/),
[Windows Credential Management](https://learn.microsoft.com/en-us/windows/win32/secauthn/credential-management),
[reserved example names (RFC 2606)](https://www.rfc-editor.org/rfc/rfc2606).
