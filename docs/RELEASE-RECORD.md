# Published Relayhush v0.1.0-alpha.1 — 2026-12-25 UTC

[Public GitHub prerelease](https://github.com/paintdrip/relayhush/releases/tag/v0.1.0-alpha.1), published 17:50 UTC after [main CI 51823356423](https://github.com/paintdrip/relayhush/actions/runs/51823356423) passed all six jobs. Main merge and public tag point to commit `e2a7eb407d9b88f62874f80c93a9a46d33713973`; tested tree `3d7cc45679615d578c94eaff519eb5602b58d21f` independently verified by unauthenticated public Git clone. GitHub release job confirmed `isPrerelease=true`, `isDraft=false`, exactly three custom assets, correct tag target, then re-downloaded and checked both ZIPs against the checksum file. No duplicate or stable release.

| Asset | Bytes | SHA-256 |
|---|---:|---|
| [source.zip](https://github.com/paintdrip/relayhush/releases/download/v0.1.0-alpha.1/relayhush-0.1.0-alpha.1-source.zip) | 385,809 | `801ae145dfefc7b143808f86eb07c4311f1406f29ace90a89d25f4d5f9ac93e3` |
| [Windows x64 text preview.zip](https://github.com/paintdrip/relayhush/releases/download/v0.1.0-alpha.1/relayhush-0.1.0-alpha.1-windows-x64-text-preview.zip) | 7,846,628 | `222ec714ad0cb72cdb02c052a5ed16356be3bf26c4c870fca1edd6d7b269b4e6` |
| [SHA256SUMS.txt](https://github.com/paintdrip/relayhush/releases/download/v0.1.0-alpha.1/SHA256SUMS.txt) | 220 | Contains both ZIP hashes above |

Independently downloaded the direct public asset URLs without credentials; both SHA-256 matched, ZIP integrity passed, `git ls-remote --tags` confirmed exact release commit. Source ZIP contains 92 tracked files, no compiled outputs, database or credentials. Windows ZIP contains 403 files, including exactly two binaries:

| File | Bytes | PE architecture | SHA-256 |
|---|---:|---|---|
| `relayhush-desktop.exe` | 8,725,504 | PE32+ AMD64 | `c0ff327faf916e285909637d83b4b67d0c4aaf5edc8323d57933023883322715` |
| `relayhush-server.exe` | 3,190,272 | PE32+ AMD64 | `ea1d4f872565daeb4f9a72cb2edf7c1a56d2a36a3271245e40f23f90d9c548aa` |

Independently verified all 211 audited Windows-host crate records, 393 individual notice SHA-256 hashes, and exact Rust toolchain copyright document hashes against the actual public ZIP. No bundled DLL, `.lib`, `.a`, `.so`, native WebRTC or SDK binaries. The release executables were run on hosted Windows for text-only flags, loopback health, two identities, invite, outsider read denial, message round-trip; native voice is **not** present in this text-only package. The optimized exe files import standard Windows libraries and official Microsoft VC runtime, not bundled. File sizes are not Windows RAM, installed footprint or game metrics.

The native voice source is included and genuine pinned SDK code builds/checks on hosted Windows MSVC and Linux. Native media binary distribution is blocked pending statically incorporated LGPL FFmpeg relinking/corresponding source and codec audit: [technical details](WINDOWS-DISTRIBUTION-AUDIT.md). The release is unsigned development alpha, no production deployment or automatic updates. Physical Windows installation/device, WAN/TURN/P2P, GPU/HUD/game, group-scale and performance gates remain outstanding.

Post-tag, an independent actual same-host encoded SFU experiment passed on [run 51823143265](https://github.com/paintdrip/relayhush/actions/runs/51823143265), using pinned SDK/server and private isolated TEST-NET; see [actual test evidence](SFU-LOOPBACK-LAB.md). That follow-up adds the reproducible lab and evidence without moving the alpha tag, replacing its assets, or creating another release.
