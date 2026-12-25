# Actual desktop screenshots (development alpha)

These are lossless PNG captures of the actual native egui Relayhush desktop window, not generated visual mockups. Captured 2026-12-25 in an isolated Linux Xorg dummy display (1080×700 client window, software OpenGL). The actual Linux native media debug binary reported `Relayhush 0.1.0-alpha.1 | native voice compiled: true | OS: linux | no devices accessed`. Desktop binary SHA-256: `ddec52045183c7a45077b70fd29e6f159cf62a1ca02ed34dd763689c3a2f19e5`. X11 reported the window title `Relayhush — development preview` and size 1080×700.

- `sign-in.png`: clean launch; no account or credential entered.
- `private-chat.png`: authenticated synthetic demo identity Morgan, an invite-only room, three fictional members (Morgan, Jules, Riley), channels, a private DM entry and example chat messages. The isolated local server was populated through the public HTTP API; the desktop itself fetched and rendered that data. No tokens, invite codes, personal data or device/media access appear in the screenshots.

These illustrate the Linux text UI only. They are not evidence of physical Windows capture, microphone, codec, TURN/SFU or hardware performance tests.

## Alpha.2 native UI (2026-12-25)

Actual screenshots of the integrated Linux **text-only** development build, captured from an isolated Xorg dummy display using the native egui window, software OpenGL, and a fresh local server database. The GUI reported `Relayhush 0.1.0-alpha.2 | native voice compiled: false | OS: linux | no devices accessed`; desktop SHA-256 `06c2ce94afa008262afc4a11d02e50b89982e2814de012305579ee6eb235c58c`, server SHA-256 `477466f846fc53f255d90ce0232b48ac5400d6493d29ec30939eacffec079ff6`. Automatic startup update checks were disabled in the disposable demo profile; no tokens or invite codes are shown.

- `alpha2-login-en.png`, `alpha2-login-ru.png`: centered authentication card and the same app's real language switch.
- `alpha2-chat-en.png`, `alpha2-chat-ru.png`: 1180×760 native window with fictional Morgan, Jules and Ирина, a private room, four channels, two DM entries and real locally served synthetic chat. User-authored messages and channel names are unchanged by switching the UI language.
- `alpha2-composer-focus.png`: focus border and active send state on the real text editor. X11 key events exercised Shift+Enter and plain Enter; the server returned exactly the two-line synthetic message, including the newline.
- `alpha2-compact-en.png`: actual minimum 760×520 window after the same composer smoke. Shared navigation scrolls; Friends and account footer remain visible.

- `alpha2-updates-signed-out.png`: actual update-only settings opened before entering any identity, correctly showing that automatic checks/package downloads are available only on Windows x64. No check or download was made in this Linux capture.

All were visually inspected and PNGs losslessly optimized; no screenshots are generated mockups. The demo does not certify screen readers, DPI scaling, Windows media devices, network calls, updater delivery, or hardware performance.

### Exact PNG SHA-256

```text
b80c037dc0b442b6c1779135d3d33eb83ec9a2b53c80a1deb5f646d47ebe32f8  docs/screenshots/alpha2-chat-en.png
0715ec92ad95c76c3475a31b9d57a1e6e39a324e39615b6a072aec77a2aba500  docs/screenshots/alpha2-chat-ru.png
72db07fadbeacb6b214150069061e39e56cc5447fc88127f1ac668ef8bc55e1b  docs/screenshots/alpha2-compact-en.png
9e0a99273858c67ceecaa08875ab5d0812f6998cb758fbc27e2097690285ef57  docs/screenshots/alpha2-composer-focus.png
bc826be91e8a25f35925127a08e429056d64e2a67db429013f23d7e68de6328c  docs/screenshots/alpha2-login-en.png
6e01a4eae902fb182582ee68a346b57ab2387452799b23d3ab6007a60260a232  docs/screenshots/alpha2-login-ru.png
```

`1ccf7b385a3015f6d1e68ad968ab6842fe46e3948ccf8d6325ee8bd6b21efd4a` — `alpha2-updates-signed-out.png` (actual capture).
