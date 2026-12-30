# Local call-control sounds

Native Windows and Linux voice builds include four original, short, non-pitched noise
transients for microphone mute/unmute and deafen/undeafen. Each is generated
from deterministic pseudo-random noise shaped by tapered envelopes at runtime.
No recordings, external samples, downloaded sounds, recognizable application sounds or bundled audio libraries are used. Linux uses the OS-provided optional PulseAudio client.

## Integration contract

- Only explicit successful current-session button or hotkey toggle completions
  may call `CallCues::confirmed_change(enabled, before, after)`.
  Take the pre-action snapshot before an immediate safety mute; retain the
  session/consent epoch and verify successful authoritative completion. Do not
  announce optimistic UI changes, queue acceptance, PTT press/release, initial
  state, reconnect, forced mute, failure, stale or teardown events.
- The dispatcher folds a deafen+mute change into one deafen cue and ignores
  unchanged state. Persist an enabled-by-default preference, and call
  `CallCues::set_enabled` on load/change. Disabling invalidates pending cues;
  a cue already playing finishes (at most 151 ms audio).
- Native voice enables the platform feature
  `local-call-cues`. The Linux backend uses the system-provided /usr/bin/paplay (PulseAudio or pipewire-pulse): an explicit local playback-only process, absolute executable path, bounded lifetime and in-memory input. Only a single explicit local Unix-domain Pulse socket is accepted; remote/TCP, multi-endpoint, relative and unsupported settings are rejected. The OS may still independently route its chosen sink to external hardware. Relayhush never selects a remote server or opens a microphone for cues. Missing paplay disables local playback without affecting call controls. Other platforms and text-only builds have no local playback backend. On Windows, the backend uses the system default waveform output, respecting Windows/session
  volume and mute, independently from WebRTC voice playout and its deafen gate.
  It does not route PCM into microphone, voice, or screen-share media streams,
  open capture endpoints, touch the mixer, request network access, or write WAV files. The Linux transport only starts one local output stream and adds 55 ms of silence before the unchanged PCM and 30 ms after: a newly opened sink cannot attenuate or truncate the short transient. A user's chosen loopback device or acoustic loudspeaker/mic coupling can
  still feed audible local sound into their own selected capture. This is not a
  guarantee against acoustic echo.
- One shared lazy worker plays synchronous WinMM in-memory buffers off the
  UI/RTC thread. The queue is bounded (4 items), drops excess and stale (>300ms)
  cues rather than replaying obsolete actions. Missing output or a busy playback
  device fails silently; no fallback to Windows system sound aliases.

## Verification

Pure test: `cargo test -p relayhush-platform --locked`. The tests verify
four transitions, combined deafen priority, unchanged suppression, duration,
bounded waveform peak, nonzero broadband transient activity, WAV framing and
distinct samples, plus unsupported build behavior.

For an explicitly isolated, authorized Windows playback endpoint only:
```powershell
$env:RELAYHUSH_ISOLATED_CUE_LAB = "1"
cargo test -p relayhush-platform --features local-call-cues --locked real_local_playback -- --ignored --nocapture
```
This checks endpoint availability and synchronous WinMM acceptance for each
buffer, not physical audibility or acoustic isolation. Do not enable a device,
override mute, install drivers, or capture unrelated audio to make the test pass.
No native binaries or recorded audio are distributed.

Primary source: [Microsoft: Playing WAVE resources, SND_MEMORY and
synchronous buffer lifetime](https://learn.microsoft.com/en-us/windows/win32/multimedia/playing-wave-resources).
WinMM is a legacy but built-in Windows API; its narrowly scoped playback here
avoids adding an audio dependency or binding UI feedback to the RTC ADM.

On [Windows hosted run 52253820487](https://github.com/paintdrip/relayhush/actions/runs/52253820487) format, platform tests and strict Clippy passed. The runner reported **zero** WinMM waveform-output endpoints, so its independent real-playback test correctly failed **before** calling PlaySoundW. No drivers, devices or OS settings were changed. This is not a hearing test.

Linux end-to-end: the isolated workflow starts a private one-sink Pulse daemon with no hardware modules, runs the actual native dispatcher and measures each of the four expected signals in the virtual sink monitor. It also checks silence outside the four cues and never uploads private audio. [PulseAudio paplay](https://manpages.debian.org/bookworm/pulseaudio-utils/paplay.1.en.html). This does not substitute for testing a physical Windows endpoint.

**Measured end-to-end:** on [run 52257251946](https://github.com/paintdrip/relayhush/actions/runs/52257251946), the four actual production dispatcher outputs were observed in order with normalized reference correlations of 1.000, 1.000, 1.000 and 1.000, and a quiet disabled/idle interval. An earlier unpadded implementation [failed the same unchanged ≥0.95 threshold](https://github.com/paintdrip/relayhush/actions/runs/52256485768). This is a private Linux virtual sink, not physical perception, an acoustic isolation test, or a successful Windows output-device test.

### GPUI setting after a quiet start

Both native UIs use the same setting operation. Previously the GPUI control updated the saved value but didn't change the live, generation-gated dispatcher: opening with sounds off and enabling them could leave the call silent until another launch, while disabling them didn't immediately invalidate a queued old cue. The shared setter updates both; it never produces a test sound or opens a device. Each actual call still needs its own successful, current mute/deafen command. The held Windows member test now really disables sounds, restarts the same EXE with saved settings off and uses the ordinary Settings action to re-enable them. This is native UI/persistence evidence, not proof of an audible headset signal.

The normal GPUI preferences row uses one explicit accessibility action for its displayed state. A stale On/Off label or a closed preferences pane must not change the setting. The OS witness invokes the exact unique button twice across a normal restart; this tests the setting, not a physical audio endpoint. [Failure on the previous build and acceptance method](GPUI-VERIFICATION.md#the-call-sound-switch-and-assistive-technology).
