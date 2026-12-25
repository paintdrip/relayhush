# Preliminary Linux lab measurement — Relayhush development alpha

Recorded 2026-12-25 UTC using the actual unoptimized Linux development alpha native voice-feature GUI and local server. `--self-check` reported `Relayhush 0.1.0-alpha.1 | native voice compiled: true | OS: linux | no devices accessed`. Desktop executable 91,533,056 bytes (87.293 MiB), SHA-256 `c590458b00c5f1260f461856de036cc49e53c224ca444a8e49af33e7374c9e5a`. Server executable 7,935,704 bytes (7.568 MiB), SHA-256 `d67a1702297a84e5b1b66af1b648c634bb3ec4951276d711af00af412266a26a`.

Environment: isolated virtualized Linux x86_64 Debian 13, kernel 6.18.64, 9 logical CPUs available, AMD EPYC 9V74 host-reported CPU model, software OpenGL, dummy Xorg display (actual 1080×700 Relayhush window), local SQLite test server. No microphone, real graphics capture, video, audio, WebRTC network call or physical device accessed. GUI and server processes measured separately; Xorg, OS and measurement harness excluded. Values are not whole-system or Windows process-tree results.

Two sequential scenarios in the same process lifetime: idle sign-in, followed by authenticated local synthetic room with three identities and five messages; actual GUI rendering of synthetic chat confirmed by screenshot/OCR, ordinary periodic local HTTP polling during measurement. Each scenario: 60 seconds warmup, 60 samples at 1 Hz (elapsed 60.0001 seconds, 120 seconds per phase). No load/throughput benchmark and no independently repeated process lifetime.

| Scenario | Process | RSS MiB p50 / p95 | Private MiB p50 / p95 | PSS MiB p50 / p95 | CPU all visible CPUs mean / p95 |
|---|---|---:|---:|---:|---:|
| Idle sign-in | GUI | 92.488 / 92.488 | 72.418 / 72.418 | 78.591 / 78.591 | 0.011% / 0.111% |
| Idle sign-in | Server | 5.559 / 5.559 | 4.711 / 4.711 | 4.731 / 4.731 | below sample resolution |
| Local text polling | GUI | 93.797 / 93.797 | 73.625 / 73.625 | 79.817 / 79.817 | 0.447% / 1.110% |
| Local text polling | Server | 6.000 / 6.012 | 5.129 / 5.141 | 5.150 / 5.162 | 0.006% / 0.000% |

Memory read from `/proc/<pid>/smaps_rollup`: RSS, PSS and private = Private_Clean + Private_Dirty + Private_Hugetlb. KiB converted to MiB. CPU sampled from per-process utime+stime jiffy deltas divided by aggregate `/proc/stat` CPU delta (visible logical CPUs); one-core normalized CPU also recorded in raw samples. CPU sampling granularity means zero indicates below measurement resolution, not proof of no CPU use. p50 uses median; p95 uses nearest-rank. Raw sample CSV and summary JSON contain only synthetic phase labels and measurements. The process-specific CPU metric excludes Xorg's own CPU consumption.

These are preliminary lab observations only; not a claim that the Windows app meets target budgets, hardware codec support, device/call latency, in-game performance, installation size or security. Binary sizes are single executable file sizes, not installed footprint. Independent runs on fixed real hardware remain required.
