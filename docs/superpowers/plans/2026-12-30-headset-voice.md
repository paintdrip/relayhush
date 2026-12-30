# Headset-first voice, v0.2.0

Decision (owner 2026-12-30): defer echo cancellation; members use headphones. No
speaker-mode claim, no upstream contact, no alternate DSP or changed numeric
gate. Noise suppression and automatic gain remain enabled. Choose a fixed
native device-track policy rather than an unreliable hardware preference
or a per-user configuration switch. Keep all existing consent, mixer and
device-isolation behavior. The historical unpatched developer build must not
advertise the staged headset profile; the ordinary member uses exact patched
source and never opens a mic on an unverified active configuration.

1. Red/green source test: reconstruct the immutable official SDK archive.
   Configure the actual native device track with AEC false, NS/AGC true.
   Expose a tiny read-only bridge to WebRTC's documented
   GetAudioProcessingState, checking active processing and not merely our request.
2. Enforce the checked policy in both SFU and direct DM before audible
   unmute, retaining existing epoch checks/fail-closed behavior, and explicitly
   label headphone mode in RU/EN (also before a call). No new member settings.
3. Independently reconstruct exact staged sources, preserve original notices,
   update reviewed patch postimages and explicit source projections only from
   the immutable archives and original validated graph. Never adopt a CI output
   as release expectation. Run strict tests, including existing gates.
4. Actual isolated ordinary GPUI clients must validate group/DM/SFU, local voice
   and stream faders, deafen/mute and real speech, including distinct quiet
   speech. The separate continuous endpoint room adds three quarter-level
   (-12.04 dB) utterances using the exact same speech matcher after its original
   turns. Preserve original failures and the separate virtual observer issue.
5. Exact frozen redistribution evidence, approval of the one-shot ref, physical
   Windows headset/WAN and independent review remain separate release gates.

## Approved follow-up, 09:46 MSK

The original AEC-off/AGC-on variant passed the speech rooms but repeatedly
amplified one unchanged sender at both independent listeners beyond the
original numeric band. The [exact 8b473ac group](
https://github.com/paintdrip/relayhush/actions/runs/52694543801/job/163079072767)
includes shared maxima 1.96/2.16. An independent [pinned native input-level
control](https://github.com/paintdrip/relayhush/blob/b4fd03e96c61093b0b4e2d552c8744ee196b5fa0/tools/headset-gain-control/README.md) retained all eight qualified speech cases, including
dry quarter-level complete phrases, with AGC off; both tested forms of AGC
had 54 failed windows each, vs zero without AGC. User explicitly approved
disabling automatic gain by default and using system microphone volume.
Keep NS, no speakers claim, no other gain/device changes, same test gates.
Repeat all original ordinary GPUI rooms and exact staged audit. A physical
headset/WAN and independent review remain separate checkpoints.
