# Native egui voice GUI: private two-client acceptance

Independent branch-only QA based on `b6694414923043aedb24b97e76cb4261daa0c0fa`.
Builds exact native Linux egui voice and real control-server executables from
Cargo artifact JSON. The existing pinned production media-lab tooling creates
a verified, no-uplink network namespace with only loopback + no-peer TEST-NET
dummy, two private virtual PulseAudio instances, and distinct 400/700Hz
generated microphone stimuli. The official checksum-pinned SFU runs locally
inside that namespace. No host-network fallback or production changes.

Two independent native application processes run in separate authenticated Xvfb
displays, TCP disabled, using distinct temporary XDG profiles. API setup
creates only fictional accounts, parent group, invite and voice channel.
The harness **does not call call/join or mint SFU tokens**: real user-facing
egui login, group selection, voice-channel selection, Join group call, explicit
virtual input/output selection, Unmute, Mute and Leave controls are driven by
xdotool in each test-owned window. Only read-only call-route queries verify the
native GUI's actual leases, both participant IDs and SFU route. The initial
mute negative control, actual bidirectional virtual remote spectra, and
remote silence after muting one side use the proven private Pulse capture
and spectral matcher. The other side must keep hearing the still-unmuted peer.
No mock SDK callbacks or UI state injection.

OCR captures solely the two lab-owned X11 windows in transient private files
and immediately deletes every image. Login input uses the exact previous
native UX lab's 1180×760 login geometry; synthetic bearer is typed through
stdin, not logged or put in a command-line parameter. Subsequent clicks require
the expected visual label and bounded region. Missing/ambiguous labels fail
closed with fixed stage markers, not raw OCR text, token values, screenshots,
or native logs. No artifacts uploaded. The test stops all native processes,
PulseAudio, Xvfb and servers, removes temporary profiles and credentials.
Only a fully observed `NATIVE_GUI_VOICE_PASS` proves the requested synthetic
two-app GUI voice path.

This is Linux virtual X11 + PulseAudio and local isolated SFU, not Windows
app behavior, physical audio, WAN, direct P2P/DM/TURN, or GUI screen-share proof.
Do not infer production readiness from a compiling binary or the lower-level
native production peer lab. The exact branch workflow is
`.github/workflows/native-gui-voice-lab.yml`.

References: [X11 xdotool](https://github.com/jordansissel/xdotool),
[X11 authorization](https://www.x.org/X11R6/),
[Rx private SFU setup](SFU-LOOPBACK-LAB.md),
[server API](../crates/server/README.md),
[official LiveKit grants](https://docs.livekit.io/frontends/reference/tokens-grants/).

## Observed hosted run — 2026-12-28 UTC

[Run 52251235512](https://github.com/paintdrip/relayhush/actions/runs/52251235512),
job 161582753542, commit `27cd85371bab6e3bf98de51ce0731630a65c069f`: **RED**.
Pinned SDK/Clang/SFU verification and exact native egui voice executable plus
production control server builds passed. The strictly isolated runtime reached
`GUI_PRIVATE_FIXTURES_REGISTERED_NO_CALLS_MINTED`. Both private virtual Pulse
endpoints were set up; role A's private Xvfb passed the readiness query.
Immediately afterwards, its actual desktop process exited before a visible
Relayhush window was found: `FAIL_GUI_NATIVE_EXIT_BEFORE_WINDOW_A`.
No GUI login, join, device selection, unmute/mute audio evidence, or GUI leave
was observed. The exact startup/renderer cause was not established; native
stderr was intentionally discarded to avoid accidental secret logging. A
minimal next diagnostic is to capture a bounded pre-login startup log into
the temporary private directory, classify only safe fixed error markers and
process exit code, and test GLX readiness on the same authenticated private Xvfb.
Do not start a real user's GUI or bypass network isolation. This result is an
unresolved harness/native startup blocker, not proof of an application
functional defect.

### Bounded follow-up

- [52251987155](https://github.com/paintdrip/relayhush/actions/runs/52251987155)
  observed missing XKB X11 runtime and Mesa diagnostic utility packages. After
  installing the same explicit prerequisites as the prior successful native UX
  lab and requiring GLX software rendering, both independent private Xvfb
  displays passed their GLX probes and **both actual native egui windows
  became visible**. Role A authenticated through the real GUI with its fixture
  account and clicked the voice channel. The harness failed at the Join group
  call label; no native call action was observed.
- [52252679466](https://github.com/paintdrip/relayhush/actions/runs/52252679466)
  reproduced both actual windows, A authentication, 1400×900 observed viewport
  and displayed **Voice room** heading after channel selection. Exact call CTA
  was not located. 
- [52253380208](https://github.com/paintdrip/relayhush/actions/runs/52253380208)
  independently reproduced the same progress and exact 1400×900 image size,
  matching actual viewport. Only known `Join` in the navigation and known
  `group` / `Private call` in the central explanatory text were detected,
  not a safe exact call control. No guessed click or backend join was performed.
  The original native app launch blocker is resolved by the known X11 runtime
  prerequisites, but current GUI call-control detection remains unresolved.
  These runs do not establish GUI voice, device selection or mute proof and
  are not evidence of failed native media transport.

Raw screenshots, OCR content and native startup logs were never published.
The successful separate real-control native-peer SFU result remains independent.
