# Actual GPUI member windows

The four chat/settings images are genuine Linux/X11 GPUI pixels from the ordinary
workbench fixture on source commit
[0c27637fc6635003c82d92a4fe58c329a0c956cb](https://github.com/paintdrip/relayhush/commit/0c27637fc6635003c82d92a4fe58c329a0c956cb).
The fixture joined with an invitation, and the private server verified the sent
message. Finch and Rook are invented test users. No account credentials,
invitation link, real member data, native binaries or recorded media are exported.
These four are **text-mode screenshots**, not a depiction of live voice.

| Wide dark conversation (RU) | Light settings (EN) |
| --- | --- |
| [![Real native Russian group conversation](conversation-ru.png)](conversation-ru.png) | [![Real native light theme settings](settings-light-en.png)](settings-light-en.png) |
| 1100 × 730 | 1100 × 730 |

| Compact conversation (RU) | First-run invitation screen (RU) |
| --- | --- |
| [![Real compact native group conversation](conversation-narrow-ru.png)](conversation-narrow-ru.png) | [![Real empty native invitation screen](join-ru.png)](join-ru.png) |
| 620 × 680 | 1100 × 730 |

**Provenance:** [actual GPUI run 52711711378 / Ubuntu job 163135328456](https://github.com/paintdrip/relayhush/actions/runs/52711711378/job/163135328456), exact four-PNG artifact ZIP SHA-256
`c6b7b4ef000f9cee4ccf3f1ecbf1689438c1db8283701cc3a87f7a7138788872`.
All four original PNG bytes were separately visually inspected and verified by the
strict raster guard before this refresh. The source archive admits only these
reviewed exact PNG hashes, not arbitrary images or executables.

## Actual connected voice call

[![Real GPUI participant view after duplex audio](voice-connected-ru.png)](voice-connected-ru.png)

[Open the PNG](voice-connected-ru.png) · 1180 × 760

Captured in the ordinary [d87e618 real GPUI default-device pair / job 163157172624](https://github.com/paintdrip/relayhush/actions/runs/52718229495/job/163157172624).
Both native users' selected voice-room headings were observed after a second
independent positive duplex reception. The actual participant action then
showed the invented remote member Jules and the connected Lobby dock; the
default-device scenario completed loss/rejoin/mic/leave checks.
The independently named-device scenario had positive duplex but initially
failed the added selected-room heading observation because its fixture had
only navigated back from Audio to Settings, not back to the room. That
separate test must be rerun; it does not turn the default-device screenshot into
a full workflow pass.

Exact artifact ZIP SHA-256
`a6c2d5834d9f83aa3bea7871f24ce408c4fc8b0d675291e1feb77b3b1567b9cd`;
PNG SHA-256
`7180968f62167815bb7e04d25058731bbae84e3feb90b335f196754caab99513`.
The actual lossless pixels were visually reviewed (only synthetic names,
no token/invite/private information); the exact hash is pinned to the source
archive guard. No real PCM or native executable is exported. This is actual
virtual-device duplex, not a physical headset/WAN claim.

The [previous actual capture and DPI ledger](https://github.com/paintdrip/relayhush/blob/7f11665f21961deb7ac3fef218e9f9b954e1c435/docs/gpui-screens/README.md)
records the earlier 125%/150% native DPI windows. This refresh is not a new
physical DPI, device, game or release test. [Independent received audio and screen
evidence](../GPUI-VERIFICATION.md).
