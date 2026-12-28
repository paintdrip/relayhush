# GPUI evidence ledger — development, not a release

Use one verified executable for each claim. Verification on a previous egui build, a fresh GPUI window, checked-in source or a synthetic device does not establish a working physical Windows call/stream.

| Observed | Scope | Not established |
| --- | --- | --- |
| [Windows hosted GPUI test](https://github.com/paintdrip/relayhush/actions/runs/52399679198/job/162084639538) opened the real owned HWND and closed it with native WM_CLOSE, exit 0. | GPUI text build, Windows Server, own process/window identity. | Authenticated call, captured screen, consumer PC. |
| [Genuine 1100×730 first-run window](gpui-screens/join-ru.png), [source run](https://github.com/paintdrip/relayhush/actions/runs/52404735954); SHA of fixture ZIP `f901d11132c24fd0e032a6b0ddd1957a35066aa1317ef4cf8bd750b58774b076`. | Actual drawn Linux/X11 pixels; synthetic environment, before entering link or private data. A black initial frame is rejected. | Successful login solely from this image. |
| Fresh, separately staged Linux GPUI+native voice+real receiver gain diagnostic (unoptimized, 202,416,024 B, SHA-256 `3ed9dae27f972df61a18d831650467055d068ae6f6709f1c55f1df3395a660a5`). | Each compiled-feature marker true after the two pinned source patches and a clean Cargo build. This executable was not uploaded. | ZIP/MSI size, call delivery, right to distribute the SDK. |
| [GPUI license/source delta](GPUI-WINDOWS-SOURCE-AUDIT.md): 126 newly selected registry archives independently rehashed. | Source graph and original upstream notice inputs. | Final Windows linker/asset/notice review. |

**Actual two-client duplex voice (Linux).** [Private-virtual-device run and per-phase results](https://github.com/paintdrip/relayhush/actions/runs/52406405157/job/162107378778) passed twice on the ordinary GPUI executable: untouched system devices, then independently selected nondefault inputs/outputs. Normal UI sign-in and call join, genuinely received opposite 400/700 Hz tones via SFU/Opus, mute-to-silence, forced transport interruption, clean rejoin requiring fresh microphone consent, and exit revocation were observed. This was not a physical headset, Windows or a WAN measurement. The unoptimized diagnostic executable for this run was 201,926,352 bytes, SHA-256 `3ab9b636cd28475010c2afdb4a9b113a319d7d26e357571a54a194e54ba58f18`; it was not distributed.

| Linux software-rendered GPUI; p95 samples across 20 s (21 samples) | Default devices, A / B | Selected devices, A / B |
| --- | --- | --- |
| Idle RSS (MiB) | 236.56 / 233.29 | 233.19 / 232.26 |
| Idle CPU (% of one logical core) | 1.30 / 1.35 | 1.25 / 1.20 |
| Duplex RSS (MiB) | 259.12 / 254.60 | 256.54 / 255.74 |
| Duplex CPU (% of one logical core) | 5.90 / 5.95 | 6.15 / 6.10 |

Do not infer a Windows GPU measurement, memory improvement over the previous UI, or a Discord comparison from these numbers.

**Independent local mixer (Linux).** [Verified from separately recorded frequencies on two actual GPUI clients](https://github.com/paintdrip/relayhush/actions/runs/52406785946/job/162108647014), with a third synthetic publisher. Receiver A measured 0.40 voice/0.35 stream, B remained at 1.00/1.00. Voice and stream mute/restore, global deafen, late republish requiring fresh per-receiver consent and final restoration all passed. This proves received sound, not video, external WAN or physical devices.

**Incoming screen visibly received in both clients.** [The private VP8/source, two native GUI receivers and audio-mixer run](https://github.com/paintdrip/relayhush/actions/runs/52408788989/job/162115368410) passed. Two distinct fixed marker colors were measured in the exact process-owned preview of each GPUI receiver after its own explicit watch; neither subscribed to stream sound by watching, and each actual preview disappeared after stop. The separate stream-audio and gain phases still passed afterwards. The synthetic source was not a real desktop, the network was private/contained, and no screen image or PCM recording was uploaded.

**Visuals and DPI:** [actual final dark room, 620×680 chat and light preferences](gpui-screens/README.md). The [real Linux windows](https://github.com/paintdrip/relayhush/actions/runs/52409969415/job/162119298395) measured 1375×913 at native 125% and 1650×1095 at 150%; accessible preference hit targets measured 45 and 54 physical pixels, or 36 logical pixels in either case.

**Normal member entry:** [Linux/X11](https://github.com/paintdrip/relayhush/actions/runs/52408130061/job/162113136609) and [Windows Server 2022](https://github.com/paintdrip/relayhush/actions/runs/52408130061/job/162113136361) passed the ordinary owned native-window sign-in, invitation, actual server-confirmed message, settings switch and clean close. Linux also passed 620×680 navigation/return to chat and language/theme persistence after a restart. The 45,621,248-byte Windows **text** diagnostic measured an idle working-set p95 of 58,978,304 B initially and 68,767,744 B in signed-in settings (eight half-second samples). This is not a voice client, call/stream measurement or installer size.

**Windows prepared media client, internal diagnostic.** [The stock-SDK Windows-2022 run](https://github.com/paintdrip/relayhush/actions/runs/52408789343/job/162115369240) built the native desktop with matching static CRT and real receiver-gain support. Its unoptimized EXE was 81,039,872 B; normal UI invitation, server-confirmed message and settings passed. Working-set p95 at startup/signed in: 62,062,592 / 68,665,344 B over eight half-second samples. Private commit was 34,922,496 / 37,609,472 B (not resident RAM). No binary was uploaded. The run failed **before capture** when the old test-source PowerShell process did not expose a matching window; no WGC, WAN or physical media conclusion follows.

**Open engineering proof:** Full Windows prepared-member voice and native selected-window preview (exact desktop CRT), Windows source-to-remote pixels across independent consumer PCs, verified updates and release distribution remain separate. Do not equate any source graph with final linked bytes or an independent review.

**Still mandatory for release:** exact no-FFmpeg/no-G722 SDK and final PE/installer notices, ordinary Windows install/update/rollback plus [two physical Windows machines with separate networks and independent privacy review](ACCEPTANCE.md). Do not publish a candidate's media binaries (including public CI artifacts) before its redistribution gates. The public alpha remains the old text release.
