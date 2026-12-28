# Actual Linux desktop: signed in and in a duplex SFU call

[Hosted run 52282170270](https://github.com/paintdrip/relayhush/actions/runs/52282170270)
used two **separate ordinary Rust desktop clients**, each with its own X11/Mesa
software renderer and private PulseAudio server, and an isolated same-host
LiveKit/control server. Both clients joined using actual UI clicks, chose the
non-default Juniper microphone and Cobalt output; A sent 400 Hz, B 700 Hz.
Each peer’s output contained the other frequency immediately before and
after the active sampling window. The measurements below are successful
individual stages; a **later negative control after abrupt SFU shutdown failed**.
The run did not verify recovery; it is not a green release test.

| State | A: RSS p95 | B: RSS p95 | A: mean CPU, one core | B: mean CPU, one core |
|---|---:|---:|---:|---:|
| Signed in, idle | 139.09 MiB | 140.11 MiB | 1.75% | 1.85% |
| Confirmed two-way voice | 162.75 MiB | 162.94 MiB | 17.50% | 16.35% |

21 samples per window over ~20 seconds each. RSS measured using each visible
desktop PID’s smaps_rollup; CPU is its own user + kernel ticks, **100% = one
logical core**, not all allocated cores. No per-frame GUI instrumentation,
OCR or clicks during measurement, no server/Pulse/X11/renderer subprocess
costs included. This is a Linux dev binary (symbols removed), software GPU,
and stock SDK, not final Windows installer bytes or a physical headset/game.
No comparable Discord data; do not infer savings. [Sampling source](../../scripts/gui_lab_footprint.py),
[Windows signed-out baseline](WINDOWS-NATIVE-IDLE-2026-12-28.md),
[physical acceptance protocol](../WINDOWS-WAN-ACCEPTANCE-RU.md).
