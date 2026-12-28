# Native Gruvbox, signed-in synthetic evidence (2026-12-28)

[Exact source tree](https://github.com/paintdrip/relayhush/tree/1e20debd502dacf8e6e044eb5cd58789118564f2), plus [test-only commit](https://github.com/paintdrip/relayhush/commit/cc0602f98eedd19255f4aa95231ebca290e980f6). [Native Xvfb workflow run 52275257542](https://github.com/paintdrip/relayhush/actions/runs/52275257542), **success**. It built the real Rust/eframe client and local control server and acted through the visible desktop. Two clean profiles (English Nora / Russian Lena) separately entered complete synthetic, one-time invitations, created accounts, saw the same authorized Moon Crew welcome channel and actually sent a new message. The owner's independent API read verified both messages. The actual theme changed from dark to light in settings. Captures used an owned X11 window verified by process PID.

## Selected public pictures (unmodified original PNGs)

| Capture | Actual viewport | SHA-256 |
|---|---:|---|
| [Dark RU conversation](gruvbox-chat-ru.png) | 1180×760 | `b820330a85bc63d1c1cf5502e6db3ebe1967e158c0110bb9d4dc621638ef3357` |
| [Light EN appearance settings](gruvbox-appearance-light.png) | 1180×760 | `49d4a41604ee8686802f24ab2044340aaeaa1fed8483bc3e82dbe71e2638eb16` |

Only fictional accounts and synthetic posts are visible. No real identity, endpoint, invite code or token is shown. No login capture or private raw artifact is committed here.

## Visual review / critique

The four additional native renders, wide 1600×900 and compact 760×520 for both dark and light, were inspected without altering their pixels. Flat rail/divider, cream text, warm light and dark surfaces and restrained amber current selection produce an editor-like layout. Compact view retains actual chat text, Send control, localized text-only media status and user navigation; settings retains the native theme and reduced motion controls. A focused channel has an independently visible stroke. Login's previously distracting concentric rings were removed in the integrated sign-in iteration.

Two minor remaining issues observed in these exact captures: the message composer border reaches under the call strip despite all primary controls and Enter shortcut being visible; the compact sidebar may scroll below the final line of a long empty Direct Messages hint. Further polish reserves the complete composer frame and gives the empty hint a shorter line measure. These pictures document the successful **pre-follow-up-polish** source, not a newer unverified layout. Scope: actual text client running on Linux virtual X11 at scale 1.0; this is not physical Windows DPI, audio, or accessibility-conformance certification.
