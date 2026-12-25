# Actual desktop screenshots (development alpha)

These are lossless PNG captures of the actual native egui Relayhush desktop window, not generated visual mockups. Captured 2026-12-25 in an isolated Linux Xorg dummy display (1080×700 client window, software OpenGL). The actual Linux native media debug binary reported `Relayhush 0.1.0-alpha.1 | native voice compiled: true | OS: linux | no devices accessed`. Desktop binary SHA-256: `ddec52045183c7a45077b70fd29e6f159cf62a1ca02ed34dd763689c3a2f19e5`. X11 reported the window title `Relayhush — development preview` and size 1080×700.

- `sign-in.png`: clean launch; no account or credential entered.
- `private-chat.png`: authenticated synthetic demo identity Morgan, an invite-only room, three fictional members (Morgan, Jules, Riley), channels, a private DM entry and example chat messages. The isolated local server was populated through the public HTTP API; the desktop itself fetched and rendered that data. No tokens, invite codes, personal data or device/media access appear in the screenshots.

These illustrate the Linux text UI only. They are not evidence of physical Windows capture, microphone, codec, TURN/SFU or hardware performance tests.
