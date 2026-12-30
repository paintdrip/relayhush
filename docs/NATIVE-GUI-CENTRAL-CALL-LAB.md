# Native egui central Call GUI QA

This isolated branch begins at `46acb83bb815fa611cfa1f3a90970d7265cdec53`.
It tests the actual production central **Join group call** control added by
the integration owner, not a harness-generated button or backend call action.
The [earlier GUI QA](https://github.com/paintdrip/relayhush/blob/media-native-gui-evidence-20261228/docs/NATIVE-GUI-VOICE-LAB.md)
proved two actual native windows, login and voice-room selection, but did
not locate a safe call CTA. Native window startup required explicit XKB X11
runtime and verified software GLX; reuse those known prerequisites.

Exact Cargo compiler artifact paths, actual two independent native egui
apps, private Xauthority Xvfb with no TCP listeners, distinct virtual
PulseAudio endpoints, verified local SFU and control server in the established
no-uplink TEST-NET namespace. API setup creates only fictional accounts,
group/invite/channel. For each client, token is typed into actual GUI,
private group/channel selected, central voice-room heading located and
**exact** visible central call control read from that private image region.
Before click, read-only route must return 403. After click it must show
the real SFU route and expected authenticated participant. No harness
`call/join`, `call/token`, or any other control lease mutations. The real GUI
performs its own call API sequence.

The exact native input/output controls and Unmute/Mute/Leave are driven by
GUI actions. Private crop OCR is allowed only on these own fixture windows.
All screenshots deleted immediately; no raw OCR, logs, bearer/JWT, audio,
full pixels or native artifacts uploaded. Verify initial silence,
remote 400/700Hz spectra distinguish peer from local signal, muting one
side silences only that peer's outgoing audio, and real lease removal on
GUI leave. Stop all processes and delete temporary data. Only an observed
`NATIVE_GUI_VOICE_PASS` is a full pass. Lower-level native media evidence
does not substitute for this GUI test.

This is Linux virtual X11 and PulseAudio with same-host isolated SFU,
not physical devices, Windows app GUI, WAN/TURN, direct DM or screen
share proof. No integration/production edit or release.

Earlier central-CTA candidate [52255335422](https://github.com/paintdrip/relayhush/actions/runs/52255335422) did not compile (native desktop exit 101, one compiler error); runtime was skipped. This corrected integration base is tested independently.

[Run 52256860367](https://github.com/paintdrip/relayhush/actions/runs/52256860367) opened two native GUIs, selected English from each actual login, clicked the central group call on each, acquired independently verified new real SFU leases and observed both initially muted. Its OCR later failed to select the first private fixture mic, so duplex through these GUIs was not yet proven by that run. Use simple OS-verified synthetic device labels and tightly cropped native controls for the same unchanged peer-signal acceptance.

The next [run](https://github.com/paintdrip/relayhush/actions/runs/52258290027) verified both named private output/input device selections and initial acoustic silence, but did not observe the expected dock label after clicking mic with Settings still open. The combined test explicitly dismisses Settings via the user-facing localized control, checks the actual named virtual capture before/after every toggle and retains the original independent two-way spectral and mute acceptance.

**Accepted actual GUI path**: [two-client hosted result 52266887611](https://github.com/paintdrip/relayhush/actions/runs/52266887611), later a required main release job. Both actual GUI processes obtained their own call leases. Each chose a named input/output and produced the other peer’s distinct signal, initially silent. On mute the selected source closed, only the matching remote signal stopped, and the still-active direction remained audible. Leaving invalidated both leases. The GUI’s mute toggle is identified by its exact initial label, stable owned-window position, changed visible pixels and independently open/closed virtual source, not a guessed coordinate or a synthetic click hook. The lab uses virtual Pulse and isolated networking, not a physical headset, game, or public deployment.

**Resource probe and redesign regression.** The Gruvbox version finds the visible
sign-in tab, server-address/session-token labels and connect CTA before using
the same two real signed-in windows. The separate visual suite covers language,
theme persistence, window scaling, chat and a wide viewport; it is not media proof.
Between controls (no OCR or input during sampling), the Linux lab records each
owned desktop’s resident memory from `smaps_rollup:Rss` and user+system process
CPU ticks over 20 seconds using monotonic wall-time. RSS p95 uses nearest rank;
CPU is percent of a **single logical CPU**, not a percent of the whole computer.
No other process, names, private data, captures, cmdlines or environment are
sampled. Both peer frequencies are checked immediately before **and after** the
call sample. Each successful run prints the measured desktop size/digest and
per-client signed-in idle / duplex JSON aggregates. Values exclude the server,
Xorg and Pulse processes. This is a debug-without-symbols software-rendered
virtual Linux desktop, not a shipping Windows/physical-game benchmark and not a
Discord comparison.

The current runner uses distinct, *non-default* named Pulse endpoints: the system defaults are intentionally silent alternatives. Both device controls must be selected inside their correctly labeled native settings sections; both real remote frequencies, microphone open/close, and initially silent output are independently measured. The recovery gate then stops **only the owned isolated SFU child**, not the control server, requires actual capture/output to stop, and explicitly rejoins the same room from the two surviving authenticated clients. Fresh leases and additional explicit activation before two-way sound are required. No raw bearer, raw OCR, screenshots or sound recordings leave this process. A written gate is not proof: only a corresponding passing hosted run qualifies.

For abrupt SFU shutdown, both selected virtual microphones must close within a common 35-second deadline. One contiguous six-second output capture is acquired per participant without retries. The last four full seconds must all meet the same strict RMS <120 and peer magnitude <70 thresholds as explicit mute. Only rounded metrics of generated tones are logged; explicit mute and initial/rejoin silence still require every sampled cell.

The same exact compiled desktop/server each run two **independent required** scenarios with fresh identities/private isolated namespaces: ordinary users leave the system microphone/speaker unchanged; the other scenario starts with silent, wrong defaults and must select Juniper/Cobalt through the actual device UI. Both must demonstrate duplex, mute and abrupt-loss/rejoin; a successful default route never substitutes for the explicit named-device test. Each step still runs if its sibling fails and the overall release job remains red.
