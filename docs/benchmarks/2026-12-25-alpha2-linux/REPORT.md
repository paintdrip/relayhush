# Preliminary Linux lab measurement — Relayhush 0.1.0-alpha.2

Recorded 2026-12-25 UTC using the actual previously built integrated Linux development alpha native voice-feature GUI and local server, without rebuilding. `--self-check` reported `Relayhush 0.1.0-alpha.2 | native voice compiled: true | OS: linux | no devices accessed`. Desktop file 93,585,944 bytes (89.251 MiB), SHA-256 `fd27db27b9033ebc89cd07b9605a5a175458a68eebc0fd77b5d1ea40b54388d7`. Server file 7,913,944 bytes (7.547 MiB), SHA-256 `25a1b134a1d89cce45611758372a179668f0582bccee00e0bac34ec47b460ad8`. These are single executable file sizes, not installed footprints.

Environment: isolated virtualized Linux x86_64 Debian 13, kernel 6.18.64, 9 logical CPUs available, AMD EPYC 9V74 host-reported CPU model, software OpenGL, dummy Xorg display (actual 1080×700 Relayhush window for both sampled phases), local SQLite test server. Startup updater was disabled in the disposable profile; no external service check, microphone, real graphics capture, video, audio, RTC call or physical device accessed. GUI and server processes measured separately; Xorg, OS and measurement harness excluded. Values are not whole-system or Windows process-tree results.

Two sequential scenarios in one process lifetime: idle sign-in, followed by authenticated local synthetic room with three identities and five messages; actual GUI rendering of synthetic chat confirmed by screenshot/OCR, ordinary periodic local HTTP polling during measurement. Each scenario: 60 seconds warmup, 60 samples at 1 Hz (elapsed 60.0001 seconds, 120 seconds per phase). The new default-size 1180×760 GUI was resized to 1080×700 before each warmup; temporarily returned to 1180×760 for scripted login, outside sampled windows. No load or throughput benchmark, no independently repeated process lifetime, and no controlled A/B performance comparison with alpha.1.

| Scenario | Process | RSS MiB p50 / p95 | Private MiB p50 / p95 | PSS MiB p50 / p95 | CPU all visible CPUs mean / p95 |
|---|---|---:|---:|---:|---:|
| Idle sign-in | GUI | 93.391 / 93.391 | 73.316 / 73.316 | 79.423 / 79.423 | 0.020% / 0.111% |
| Idle sign-in | Server | 5.562 / 5.562 | 4.715 / 4.715 | 4.731 / 4.731 | below sample resolution |
| Local text polling | GUI | 98.984 / 99.039 | 78.824 / 78.879 | 84.954 / 85.009 | 0.540% / 1.226% |
| Local text polling | Server | 5.953 / 5.957 | 5.082 / 5.086 | 5.100 / 5.104 | 0.009% / 0.111% |

Memory read from `/proc/<pid>/smaps_rollup`: RSS, PSS and private = Private_Clean + Private_Dirty + Private_Hugetlb. KiB converted to MiB. CPU sampled from per-process utime+stime jiffy deltas divided by aggregate `/proc/stat` CPU delta (visible logical CPUs); one-core normalized CPU also recorded in raw samples. CPU sampling granularity means zero indicates below measurement resolution, not proof of no CPU use. p50 uses median; p95 uses nearest-rank. Raw sample CSV and summary JSON contain only synthetic phase labels and metrics. The process-specific CPU metric excludes Xorg's own CPU consumption.

These are preliminary lab observations only; not a claim that the Windows app meets target budgets, hardware codec support, device/call latency, in-game performance, installation size or security. Independent repeated runs on fixed real hardware are still required.
