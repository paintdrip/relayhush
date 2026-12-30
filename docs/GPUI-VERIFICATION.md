# GPUI evidence ledger — development, not a release

**Group voice remains blocked:** [controlled sender-processing experiment, distinct listener-only failure, and how to reproduce the original-interval checks](GPUI-GROUP-VOICE-DIAGNOSIS.md). This is separate from signed-in Windows controls, release licensing and physical-device acceptance.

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

**Friend avatar entry point.** The independent `avatars` pass uses two ordinary member windows in the same isolated runner but no RTC room or microphone. One member uses the normal profile controls to upload, replace and delete locally generated solid-color PNGs. The other remains in Contacts: successful verification requires the correct two colors in the named avatar in the friend’s own window, then disappearance and readable initials. A third, unrelated account must not receive the PNG. The fixture never uploads screenshots, personal photos or test audio. The scenario’s source is not an announcement that a particular run passed.

**Friend-to-friend entry point (not the group SFU).** The separate `dm-relay` scenario in [the two-native-client workflow](../.github/workflows/gpui-voice-lab.yml) is required to exercise both actual contact lists and two normal mic/deafen controls. It does not create the DM or join the call on behalf of the workbench, or grant direct address sharing. A successful result requires scoped relay-only signaling, received duplex tones, no capture on join, quiet in both directions while deafened, explicit mic consent after resuming sound and final revocation. No service is exposed to the host; the private TEST-NET relay is not physical WAN proof. Older low-level DM worker results alone do not satisfy this GUI check.

[Two real contact-list windows reached a private TURN-only call](https://github.com/paintdrip/relayhush/actions/runs/52422268818/job/162160873912): no automatic mic on entry, independently received duplex Opus, both directions silent on deafen and listened without opening the mic on resuming sound. The *entire* scenario failed later: A’s incoming reference was outside bounds after A explicitly restored its own microphone. The earlier intervals are actual evidence, not a complete recovery pass. A failure now reports both original receiver windows and both known generator bands without retry or recording.

[A subsequent complete DM and friend-photo run passed](https://github.com/paintdrip/relayhush/actions/runs/52424298703/job/162167804951). The normal GPUI contacts entry established a private relay, independent Opus, deafen, listen-only, explicit return to duplex, one-direction mute, then revoked both leases and closed the named captures. In a separate pair of ordinary windows, opening the account strip’s profile, explicitly uploading one invented marker, replacing it, then removing it changed actual pixels and fallback initials in the friend’s window; an unrelated authenticated observer saw neither upload. These virtual results neither erase prior failed DM intervals nor establish physical WAN.

**Independent local mixer (Linux).** [Verified from separately recorded frequencies on two actual GPUI clients](https://github.com/paintdrip/relayhush/actions/runs/52406785946/job/162108647014), with a third synthetic publisher. Receiver A measured 0.40 voice/0.35 stream, B remained at 1.00/1.00. Voice and stream mute/restore, global deafen, late republish requiring fresh per-receiver consent and final restoration all passed. This proves received sound, not video, external WAN or physical devices.

**Incoming screen visibly received in both clients.** [The private VP8/source, two native GUI receivers and audio-mixer run](https://github.com/paintdrip/relayhush/actions/runs/52408788989/job/162115368410) passed. Two distinct fixed marker colors were measured in the exact process-owned preview of each GPUI receiver after its own explicit watch; neither subscribed to stream sound by watching, and each actual preview disappeared after stop. The separate stream-audio and gain phases still passed afterwards. The synthetic source was not a real desktop, the network was private/contained, and no screen image or PCM recording was uploaded.

**Visuals and DPI:** [actual final dark room, 620×680 chat and light preferences](gpui-screens/README.md). The [real Linux windows](https://github.com/paintdrip/relayhush/actions/runs/52409969415/job/162119298395) measured 1375×913 at native 125% and 1650×1095 at 150%; accessible preference hit targets measured 45 and 54 physical pixels, or 36 logical pixels in either case.

**Normal member entry:** [Linux/X11](https://github.com/paintdrip/relayhush/actions/runs/52408130061/job/162113136609) and [Windows Server 2022](https://github.com/paintdrip/relayhush/actions/runs/52408130061/job/162113136361) passed the ordinary owned native-window sign-in, invitation, actual server-confirmed message, settings switch and clean close. Linux also passed 620×680 navigation/return to chat and language/theme persistence after a restart. The 45,621,248-byte Windows **text** diagnostic measured an idle working-set p95 of 58,978,304 B initially and 68,767,744 B in signed-in settings (eight half-second samples). This is not a voice client, call/stream measurement or installer size.

**Windows prepared media client, internal diagnostic.** [The stock-SDK Windows-2022 run](https://github.com/paintdrip/relayhush/actions/runs/52408789343/job/162115369240) built the native desktop with matching static CRT and real receiver-gain support. Its unoptimized EXE was 81,039,872 B; normal UI invitation, server-confirmed message and settings passed. Working-set p95 at startup/signed in: 62,062,592 / 68,665,344 B over eight half-second samples. Private commit was 34,922,496 / 37,609,472 B (not resident RAM). No binary was uploaded. The run failed **before capture** when the old test-source PowerShell process did not expose a matching window; no WGC, WAN or physical media conclusion follows.

**Windows 2022 isolated-window refusal (positive compatibility result, not a screen frame).** [The real prepared desktop on build 20348](https://github.com/paintdrip/relayhush/actions/runs/52412892956/job/162129083220) found the unique synthetic HWND, selected it through ordinary controls, explained that no capture was possible, offered neither a preview nor publishing, and closed normally. Real invitation and server-confirmed chat passed. Held unoptimized PE 81,062,912 B (77.31 MiB), SHA-256 `584252d1f9e397de4fece28633698479d7532eb9beff4922ae6e128101c65df3`; working-set p95 62,152,704 B initially and 68,993,024 B signed in (8 samples/4 s each; no physical call). Its 16 shaders also matched actual PE bytes.

**Windows 2025 positive window capture, separately observed.** [The stock-SDK GPUI member client actually painted both colors from the selected synthetic HWND](https://github.com/paintdrip/relayhush/actions/runs/52412892956/job/162129082858) inside its own local preview. It offered no publication outside a call; closing the selected process genuinely removed the image. Real invite/chat/close and all 16 shader matches passed. Held PE 81,060,864 B, SHA-256 `51bab63acc3f0bb6fb5abd1f3a4c65189b26017e8c73f95fe57cfb715f3c9e10`. p95 working set 66,904,064 B / 76,525,568 B before/after sign-in (8 samples/4 s each). This is not a consumer device, WAN or proof that a remote received this exact Windows source.

**Receiver measurement caveat.** One later [mixed-audio run](https://github.com/paintdrip/relayhush/actions/runs/52411599811/job/162124739045) reported 0.01× from A's microphone at B in its first adjustment phase, even though its baseline had all required tracks. That run did not pass. A separate deterministic control reproduces a false zero in the former single-bin/one-second projection when a continuously present tone changes phase: this alone does not establish why that hosted run failed. The checker now compares ten 100 ms windows, rejects even a single above-limit muted interval, and requires sustained received audio on the intended frequency. No automatic retry, tolerance increase or known failed phase is treated as a pass.

[Repeating the guarded measurement](https://github.com/paintdrip/relayhush/actions/runs/52414880319/job/162135764023) separately recorded the known synthetic input and saw 0–1% of A's reference 400 Hz tone at B in all ten blocks of one second after the first level change. The input itself remained present. This cannot be attributed solely to phase cancellation. Earlier successful receiver runs stay specific to their conditions; the private third participant's independent speaker is now monitored in parallel with both sender inputs to localize any repetition. A failure remains a failure.

**True restart, same held Windows PEs.** [The Server 2025 stage passed](https://github.com/paintdrip/relayhush/actions/runs/52415261875/job/162137079682) using the actual GPUI 0.3.0 D3D11 renderer: invite, server-confirmed chat, local two-color WGC preview and source close, dark then light surfaces, clean native close, fresh process in English with light paint. Owned-palette hits: 106/106/114 of 117 checked positions; desktop SHA-256 `9b54956a28dcf97e8d5d8223a708acc7f9c45cfb28b909a25a53b3e74bb88053`, server `c5e8855f3477a56e2cd4be2c09789500cda5a5bcbb19b63f15c247b1bf8b636c` rechecked after shutdown. These are stock-SDK diagnostic bytes, never uploaded.

**Three-peer interruption remains a release blocker.** The [two-receiver witness](https://github.com/paintdrip/relayhush/actions/runs/52416625640/job/162141747575) passed eleven distinct local-gain/mute/listen phases. After explicit microphone resume, both unrelated monitoring processes received only 0–1% of A's reference for every 100-ms interval, while A’s generated input and B’s voice stayed present. Both launched GUI PIDs still held the named virtual microphone, uncorked and unmuted. This is not explained by a single receiver, the display, or whole-second transform cancellation. The contained lab separately witnesses the server's *reported* publication/mute state via read-only [LiveKit RoomService](https://docs.livekit.io/reference/other/roomservice-api/), the actual known virtual remap, and what both receivers hear before/after, without recording audio or retrying a failed assertion. Publication metadata is not evidence that speech reached a receiver.

The [next independent full run](https://github.com/paintdrip/relayhush/actions/runs/52418640378/job/162148619517) genuinely passed: the SFU reported one unmuted microphone per active member, and receiver B heard A at 1.02× after explicit mic resume **before** the next volume change, then 1.01×. This successful run establishes intermittence, not a fix. The GPUI mixer also has a strict six-cycle role-crossover: A and B alternately deafen, resume listen-only, then explicitly enable the mic. Every original and new receiver interval must pass on the first attempt.

[All six alternating A/B cycles subsequently passed in one complete run](https://github.com/paintdrip/relayhush/actions/runs/52420840482/job/162156091433), including both independent receiver checks and teardown. That one run is not a resolution of the intermittent failures.

For a failing interval, the ordinary member clients are unchanged. Only the private third peer’s Rust **test** harness can read two successive receiver-scoped WebRTC reports for its already-subscribed microphone tracks. It reports exact-track packet/byte/concealed-sample deltas and decoded RMS derived from energy/duration if available. A new SID, stale timestamp, absent stat or missing duration yields “unknown”, not zero. No PCM, credentials, IDs or generic stats report are exported. These counters do not replace either audible checks or the failing interval.

A [later three-peer trace](https://github.com/paintdrip/relayhush/actions/runs/52420553685/job/162155123841) lost part of B's 700-Hz marker at **both** A and C before either changed their own microphone; both original mic publications remained unchanged, sources/remaps were at reference. During the *following* 1.16 seconds, C's already-authorized receivers counted 57 packets from each sender, no added concealed samples and nonzero decoded energy (A 103756 ppm / B 57929 ppm RMS). These are not measurements of the missing individual 100-ms intervals, and decoded energy does not prove a specific tone or words arrived intact. The optional in-memory frequency witness now distinguishes nearby pitch from actual band energy and records numbers only, without modifying pass/fail, saving audio, or exporting stream identifiers. A complete green run does not erase the observed regressions.

In the [first exact-window frequency run](https://github.com/paintdrip/relayhush/actions/runs/52423385028/job/162164735535), C’s original fixed-bin test failed at 1.40× peak (1.35× ceiling). This interval was **not a dropout**: B and C both had clearly tonal 400 Hz in all ten windows, median band RMS 1.10× and 1.05×. At the same time A’s intended independent local lanes were 0.00× voice and 0.35× stream. The original failure and the distinct earlier nearly inaudible intervals remain on record.

In a [different failing interval with untouched microphone publications](https://github.com/paintdrip/relayhush/actions/runs/52424298693/job/162167804795), A’s source stayed at its reference, while A’s 400-Hz tone remained correctly pitched but truly quieter at both B (median band RMS 0.28×) and C (0.44×). Both had all ten windows. The unrelated B-to-A/C marker held at ~1.00×. C's monitored RTP from A still had 57 packets, zero added concealed samples and nonzero energy during the next 1.16 seconds. This is not a pitch-estimation artifact; a subsequent test-only observation can separately reduce each **already subscribed** C decoder to seven bounded numbers (total, original four bands, other energy, other peak). When track/source/consent changes or fewer than 48,000 frames arrive, it returns unknown. No sample is persisted; this observation comes after, not inside, the original failed interval.

**A speech-shaped witness, not a human listening test.** The private group/DM fixtures also feed two different, newly synthesized [eSpeak NG](https://github.com/espeak-ng/espeak-ng) spoken phrases, one at a time, into the already enabled test microphones. Ten short-time bands outside the four original carriers compare temporal speech shape against a reversed foil on each authorized receiver. Wrong phrases, silence, carriers alone and weak delayed speech are independent controls. A supplemental result after a failed original interval cannot relabel it as passing or retrospectively describe that interval; it deliberately uses a *different, later* stimulus. No real person, microphone recording, speech recognition service or uploaded audio is involved. Both original tone gates remain required independently.

**Open engineering proof:** Physical Windows headset voice, selected Windows source-to-remote pixels across independent consumer PCs, verified updates and release distribution remain separate. Do not equate any source graph with final linked bytes or an independent review.

**Still mandatory for release:** exact no-FFmpeg/no-G722 SDK and final PE/installer notices, ordinary Windows install/update/rollback plus [two physical Windows machines with separate networks and independent privacy review](ACCEPTANCE.md). Do not publish a candidate's media binaries (including public CI artifacts) before its redistribution gates. The public alpha remains the old text release.


### Three normal member applications, speech only

The supplemental eSpeak witness above is deliberately superimposed on the existing four private carriers; it does not establish how a call behaves with no tones. The independent `bash scripts/run_isolated_gpui_mix.sh speech` CI scenario starts an empty TEST-NET namespace, three native authenticated member windows and three silent virtual microphones. One previously unknown-to-receivers synthetic phrase per speaker is delivered in turn. Both other apps must receive its temporal speech bands or remain independently quiet as selected. The native Casey voice slider must lower the received level only in A. Local mute, deafen, listen-with-mic-still-closed, explicit mic resume for A and B, and server-side leave are checked separately. No speech recording, window image, token, personal device or address is logged. A loud wrong utterance is neither success nor silence. The original, narrower independent tone and stream privacy gates remain mandatory even if all speech-only paths pass. Source coverage is not a passing result.


[The first full speech-only run](https://github.com/paintdrip/relayhush/actions/runs/52427705803/job/162179201214) passed all 19 turns. Three ordinary member windows each heard the other two, local mute stopped Casey only at A, and the two tested deafen cycles stopped both directions without reopening capture on return to listening. The same Casey utterance at 40% gave A 0.57× and B 1.43× respective baselines, or **0.40× normalized against the simultaneous untouched listener**. On the exact same source, the independent carrier/stream test still failed: B's 700 Hz at A fell to 0.06× median in one interval. Later captures recovered without control changes; the earlier interval still failed. These are isolated Linux virtual devices, not a physical headset or a fix.

### Same-byte member controls

[Server 2022](https://github.com/paintdrip/relayhush/actions/runs/52456537564/job/162275027630) and [Server 2025](https://github.com/paintdrip/relayhush/actions/runs/52456537564/job/162275027846) both changed the two real shortcuts, rejected conflicts, cancelled and cleared a binding, captured the app-close chord without closing the app, and verified the resulting bindings after restart. Each also opened real update settings in the unmarked RU/EN build and in two digest-matched copies with the distinct portable/MSI installation markers and startup checking off. Neither newer-offer discovery, publisher download, installation nor an in-game headset was exercised by this check.

The ordinary direct Windows child and the protected candidate use the same acceptance parser, with a fresh end-of-test SHA-256 re-read of **both** original files. The protected builder deliberately places its server in its own separate, canonical Cargo release target; keep that actual layout distinct from the ordinary adjacent debug PEs. Only the exact affirmative shortcuts, both update-family/markerless states, old-OS refusal or target-OS chosen-window result, server-confirmed Unicode paste, persisted themes, process close and held-file hashes qualify. The bounded source rehearsal and the exact binary/physical gates are separate.

### The call-sound switch and assistive technology

A [real Server 2022 GPUI run](https://github.com/paintdrip/relayhush/actions/runs/52463907706/job/162299133265) opened the genuine preference panel and found “Call sounds: On”. Invoking it did not produce the required Off state. In pinned GPUI 0.3.0, an unhandled accessible Click simulates a pointer at the layout centre; for a clipped preferences row that is not a reliable target. The member now handles this one row's named action explicitly, from its current displayed state and only in Settings. It neither requests voice permission nor generates a preview. The Windows acceptance test demands the unique owned button's actual [UI Automation Invoke](https://learn.microsoft.com/en-us/dotnet/api/system.windows.automation.invokepattern.invoke), then its observed new state, ordinary process restart and inverse action. No fallback coordinates, synthetic preference-file edits or audio claims. See the [GPUI accessibility action API](https://gpui.rs/docs/app/accessibility/). The failure above is not a pass on the corrected source.

### Isolated Linux desktop fixture lifecycle

At 2e09378, the [original Linux workbench](https://github.com/paintdrip/relayhush/actions/runs/52751346085/job/163268819946)
missed the first named invite clipboard round-trip. Its fixture replaced
the initial X11 selection with an independent sentinel immediately after
the asynchronous paste dispatch. A single unchanged ordinary
[retry](https://github.com/paintdrip/relayhush/actions/runs/52751346085/job/163271989703)
passed invite, name and authenticated chat copy-back, narrow switching,
two independent one-use invitations and replay refusal, but the normal
relaunch panicked while connecting to the disposable X server. The
production desktop source had not changed. The fixture must keep its
Xvfb process stable between normal application exits:
[Xserver `-noreset` manual](https://manpages.debian.org/bookworm/xserver-common/Xserver.1.en.html)
prevents reset after the last client disconnects. The private paste owner
uses xclip 0.13's foreground `-loops 1` request completion, which
[does not count the TARGETS query as contents](https://github.com/astrand/xclip/blob/0.13/xclib.c#L345-L401);
only after the actual content transfer does the fixture write the fresh
independent copy sentinel and require the exact original field value
through ordinary Ctrl+C. There is no relaxed field, authenticated server,
normal process exit, restart, theme, language or DPI assertion. Both
original red attempts remain recorded; a fresh actual Linux result is
required.

### Windows binary-only terms dialog

The [ordinary actual Windows 2025 3772f diagnostic](https://github.com/paintdrip/relayhush/actions/runs/52758896452/job/163295064992)
passed the existing authenticated member, shortcut, settings/restart and
selected-window WGC assertions and found the real process-owned native terms
dialog. The new fixture stopped because its UI Automation Text projection
did not return the expected words. This is not a consent or full native
pass. Windows uses a classic MessageBoxW static child; the fixture now
reads the entire actual visible own process child text through the documented
[WM_GETTEXT](https://learn.microsoft.com/en-us/windows/win32/winmsg/wm-gettext)
with [SendMessageTimeoutW](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-sendmessagetimeoutw),
bounded buffer and timeout, and verifies the whole canonical text before
invoking the exact PID-owned IDYES/IDNO native control with its actual
caption. The [a3bb tiny actual dialog](https://github.com/paintdrip/relayhush/actions/runs/52761979559/job/163304770672)
passed full-text readback and native ID lookup but failed UIA button metadata.
Use the documented [BM_CLICK](https://learn.microsoft.com/en-us/windows/win32/controls/bm-click)
normal native button notification on the visible enabled Button HWND only
after exact PID, ancestry, caption and foreground checks. The actual choice
must still produce its distinct process/receipt/normal GUI outcome.
It cannot pass by reading the receipt or source alone, setting a preference,
clicking an arbitrary coordinate or lowering any normal GPUI proof.
A separate cheap real native MessageBoxW fixture with the same canonical text
and both actual choices precedes the full SDK diagnostic; neither synthetic
fixture nor native binary is exported. An actual product decline, normal
affirmative first launch and persisted restart remain required on the exact
held member executable.
