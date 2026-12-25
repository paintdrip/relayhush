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

## Public v0.1.0-alpha.2 (2026-12-25 19:08 UTC)

- [Release](https://github.com/paintdrip/relayhush/releases/tag/v0.1.0-alpha.2) is a public prerelease, not a draft/stable release. [PR #3 CI 51831737097](https://github.com/paintdrip/relayhush/actions/runs/51831737097) green: Linux default 100 and native 111 + 1 intentional SFU ignore; Windows default 97 and native 108 + 1 intentional SFU ignore. Strict Clippy, compiled actual self-checks, optimized Windows text-only PE/import/linker audit, actual localhost authorization/chat smoke and 224-crate exact Windows-host graph.
- [Main CI 51833066858](https://github.com/paintdrip/relayhush/actions/runs/51833066858), exact commit `a27f922b5b6585abfff5f4c884fd737a2b9d8c55`, exact Git tree `c988c37b1d48fa5a36dbeb021dd26249186b38a1`. All six jobs success. Publish job `160249359025` created official keyless SLSA/GitHub OIDC build provenance for both ZIPs and SHA256SUMS.txt with immutable pinned official action; official `gh attestation verify` succeeded for all three before release, on draft re-download and after public re-download (9 exact `PROVENANCE_VERIFIED` markers with pinned repo/owner/workflow/main/commit/runner/trigger/transparency). Tag verified as exact lightweight commit. No prior tag/asset replaced.

| Public asset | Bytes | SHA-256 |
|---|---:|---|
| relayhush-0.1.0-alpha.2-source.zip | 1,172,230 | `8028acfdd84794d8ab619afb3d46fd9f1b9e9f6b7649b8450bda33c0c19d0d72` |
| relayhush-0.1.0-alpha.2-windows-x64-text-preview.zip | 8,181,221 | `fb617e08309e994b107e3022e3a7a6e01c77e6d18cc9e44e04ab169285b94a5f` |
| SHA256SUMS.txt | 220 | `d21655fc39051a432b9cab4fd732b6df4bb64ef9cbae16f7ce2b2867eac01318` |

Independent public check without authentication: official release webpage labels prerelease and exact tag; `git ls-remote` verified exact tag SHA, separately cloned public main verified exact tree; public expanded asset HTML showed all three exact digests (unauthenticated GitHub REST from independent cloud was rate-limited with 403, not counted as REST validation). Direct public downloads matched official displayed digests and SHA256SUMS.txt. Both ZIPs CRC/path checked; source members exactly equal `git archive` of the independently cloned exact commit (147 files). Windows archive contains 428 files, 224 audited registry crates and **420 indexed crate/toolchain notices with every hash verified**, matching exact source lock/snapshots and Windows host variant. Project MIT LICENSE differs only by Windows checkout CRLF (normalized text identical), all pinned third-party notice bytes exact.

| Actual Windows executable | Bytes | SHA-256 | Architecture |
|---|---:|---|---|
| relayhush-desktop.exe | 9,331,712 | `c075169ca67ef00781ea060c5fca0d87735a5c0b411ad95cba678342d005e335` | AMD64 PE32+ |
| relayhush-server.exe | 3,190,272 | `b24ded1dd42eeb3d84dd648beedba8adfc9c56ec661a57f693b873c7c7e40767` | AMD64 PE32+ |

Official cryptographic provenance is observed in hosted CI; independent public bytes and digest integrity were checked separately. Do not equate this with a desktop runtime signer verifier or Windows Authenticode. No public linked native SDK, calls in the downloadable text binary, physical Windows installation or WAN/game/device acceptance.

- Post-release separately authorized read-only [Windows runtime updater lab 51834952536](https://github.com/paintdrip/relayhush/actions/runs/51834952536), exact test commit 54e6801d310f1bf2c933b46f12777b41a3013fd1: all nine actual fixed markers passed; verified official public alpha.2 offer/ZIP and exact rehash, real midstream cancellation/discard cleanup, untouched dummy previous install. No install or downloaded executable execution. This separate harness is not part of the immutable released source ZIP. [Lab details](UPDATER-LIVE-LAB.md).
