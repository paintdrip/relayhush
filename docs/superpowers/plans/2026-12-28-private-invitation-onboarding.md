# Private invitation onboarding

Acceptance: a new member pastes one owner-issued link, sees the exact server origin, enters a display name, and explicitly joins its space. No manual token, media-server details, hidden network request on paste, or automatic call/capture. An already authenticated user can paste a link for the same origin; a different origin is rejected, never sent their session. The original advanced server and token entry remains available.

1. Test first: exact `/invite#<43-character base64url>` grammar, restricted HTTPS/loopback origins, rejection of ambiguity, origin comparison, raw legacy code only for an existing session. Signed-in and session-restoration paths must never copy a bearer to the invite destination.
2. Reuse the production worker/register/join routes; consume pending invitation only after the new account returns on its explicit destination. Distinct actionable invalid/expired notices; source credential data never logged or stored. Owner can copy the link without opening a browser.
3. A browser link serves a static, local, scriptless help page; fragment is not part of its request. Two-client server/worker test checks one use, membership and messaging and exposes no secret. Real hosts and media service deployment stay an administrator choice.

Primary references: [RFC 3986 §3.5](https://www.rfc-editor.org/rfc/rfc3986#section-3.5), [url::Url](https://docs.rs/url/latest/url/struct.Url.html), [axum routing](https://docs.rs/axum/latest/axum/routing/fn.get.html).
