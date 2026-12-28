# Native Gruvbox alignment and settings polish (v2)

Exact source: `80abe359ea4fa46c5fa4224c0a80724290ee2512`.
[Successful native Xvfb lab](https://github.com/paintdrip/relayhush/actions/runs/52291951442).
This is an isolated Linux text-build lab, not a physical Windows/voice/device screenshot.
All visible accounts, messages and room names are fictional controlled fixtures;
no private tokens, user data or invitation links appear in these captures.
The images below are original owned-window captures, not digital mock-ups.

| Actual capture | Size | SHA-256 |
| --- | --- | --- |
| [Dark conversation](gruvbox-polish-chat-dark.png) | 1600 × 900, 100% | `2f8be505dc22c6302c09f48d5aa9532f0dd68b930a3f570bca0ed28fc0103cbe` |
| [Light settings, Russian](gruvbox-polish-settings-light-ru.png) | 1400 × 900, 100% | `6bed3f3771418c69cdc7f46c48ffe796a1e4e5f1509ef6c233e1548469deeabd` |

Before: [previous Russian workspace](gruvbox-chat-ru.png) and
[previous appearance view](gruvbox-appearance-light.png). Differences:
44pt header; 34pt rows; uniform 20pt optical icons, larger text, rhythm
and full refresh label; consolidated group actions; single-close responsive
settings pane with a distinct vertical navigation and scrollable details.
Actual visual inspection caught a horizontal-layout inheritance mistake in the
first new settings panel: fixed by using a bounded, explicit vertical content
pane and rerunning both scale factors.

The successful artifact contains independently measured actual windows at
1600×900, 1000×700, 760×520 and 950×650 (125% logical 760×520), both themes;
the same scenario verified signed-out English and Russian, actual authenticated
chat delivery by Enter, actual dark/light settings switch, Voice settings
navigation in the text build (disabled unsupported controls), and actual
Russian appearance + chat by switching the language. Escape closed settings.
The screenshots were independently visually inspected for composer clipping,
navigation alignment, and actual settings reflow. The test did not simulate
voice hardware or a Windows picker; those use separate verification.
