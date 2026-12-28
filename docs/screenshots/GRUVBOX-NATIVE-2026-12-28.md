# Native Gruvbox, signed-in synthetic evidence (2026-12-28)

[First exact integrated source tree](https://github.com/paintdrip/relayhush/tree/1e20debd502dacf8e6e044eb5cd58789118564f2), plus [test-only commit](https://github.com/paintdrip/relayhush/commit/cc0602f98eedd19255f4aa95231ebca290e980f6), produced [successful native Xvfb run 52275257542](https://github.com/paintdrip/relayhush/actions/runs/52275257542). [Polish commit](https://github.com/paintdrip/relayhush/commit/ba8b56c965a6d21f81db605a00b747a377e49bcf) then repeated the entire real workflow in [successful native run 52277546946](https://github.com/paintdrip/relayhush/actions/runs/52277546946). The workflow built the real Rust/eframe client and local control server and acted through the visible desktop. Two clean profiles (English Nora / Russian Lena) separately entered complete synthetic, one-time invitations, created accounts, saw the same authorized Moon Crew welcome channel and actually sent a new message. The owner's independent API read verified both messages. The actual theme changed from dark to light in settings. Captures used an owned X11 window verified by process PID.

## Selected public pictures (unmodified original PNGs from the second run)

| Capture | Actual viewport | SHA-256 |
|---|---:|---|
| [Dark RU conversation](gruvbox-chat-ru.png) | 1180×760 | `5f917a8d54b205d2b37ce12be3902faa1f7be7731cb54bbc6b7970c7884d1659` |
| [Light EN appearance settings](gruvbox-appearance-light.png) | 1180×760 | `d8482ec7de573538b9397564c6297e02298ff92603e8f4edfac2737e3c34f5c8` |

Only fictional accounts and synthetic posts are visible. No real identity, endpoint, invite code or token is shown. No login capture or private raw artifact is committed here.

## Visual review / critique and polish

Four additional native renders, wide 1600×900 and compact 760×520 for both dark and light, were inspected without altering their pixels in each run. Flat rail/divider, cream text, warm light and dark surfaces and restrained amber current selection produce an editor-like layout. Compact view retains actual chat text, Send control, localized text-only media status and user navigation; settings retains the native theme and reduced motion controls. A focused channel has an independently visible stroke. Login's previously distracting concentric rings were removed in the integrated sign-in iteration.

Pass one exposed two actual issues: the composer border reached under the call strip despite visible buttons; a long empty Direct Messages hint disappeared partly into the compact navigation scroll. Following the visual critique, the layout computes the reserve from the native font row/spacing, bounded editor and frame rather than the earlier fixed estimate; removes the expanding inline layout and shortens the empty hint. Pass two repeats the actual registration/message workflow and visual switch at both widths. The bottom border and shortcut hint now remain fully visible above the separate call strip at 760 and 1600, and the empty hint fits. For the visual-reviewed second-run wide/compact captures not committed here, the SHA-256 values were: wide dark `71f81ccb2fcc41144f6c47c7a8808c94e02d0a4b4cd8f44389989ea072946604`, wide light `3b880e4a8708c0b14d94a6fa30f698fb9504bcdeabf760c1ff0cb271e25a34e0`, compact dark `c4ef6a688766c0d7f62b48246515cdae50688b776c8091d37e996457bb8b5840`, compact light `7d9a4879bb29a4e89ef7558b6369878bc9dd28141adf33004ea4f4d3d43b3d61`.

Scope: actual text client running on Linux virtual X11 at scale 1.0; this is not physical Windows DPI, audio, or accessibility-conformance certification.
