# Actual native GUI mixer: numeric edit and receiver scope QA

A dedicated hosted Linux test drives two separate ordinary Relayhush GUI
processes, each in its own authenticated software-rendered X11 display with
private virtual PulseAudio, against an isolated first-party control server and
pinned SFU. A third ordinary media-session fixture separately publishes a
900 Hz microphone and a 1300 Hz synthetic application-audio track. The GUI
clients use different synthetic mic frequencies. No real microphones,
credentials, user media, public server, or Windows/WAN result is involved.

Historical [run 52282264739](https://github.com/paintdrip/relayhush/actions/runs/52282264739)
proved the two GUI receivers heard the two distinct tracks, but **did not
complete numeric percentage acceptance**. The revision now uses explicit
native percentage TextEdit controls. See [egui TextEdit documentation 0.31.1](https://docs.rs/egui/0.31.1/egui/widgets/text_edit/struct.TextEdit.html)
and the [Tesseract TSV documentation](https://tesseract-ocr.github.io/tessdoc/Command-Line-Usage.html).

## Intended acceptance gate (not yet a report of success)

- Open the actual Sound popup of the named synthetic participant; require its
  unique local-only label and ordered voice/stream captions and their distinct
  mute controls. Crop only the numeric region of the corresponding lane, no
  whole-window matching of duplicate "100" values. Click the actual number in
  the PID-owned window, Ctrl+A, type 40 or 35, Enter, and read the actual
  visible result; reopen to validate committed values.
- Measure both distinct remote spectra from each receiver simultaneously at
  baseline, voice 40, stream 35, each zero→restore, each mute→restore,
  global deafen→listen, receiver-only Stop→Listen, publisher stop→fresh
  publication→separate explicit reselect, and final restore. Other listener
  receives unchanged voice/stream except when the publisher actually stops
  the track or its newly published source has not yet been authorized; the
  unrelated mic spectrum is checked as well. A numeric OCR match or marker
  alone never passes the gate.
- Maintain bounded third-source authorization via ordinary lease heartbeats;
  finite synthetic tone files and lab deadlines prohibit an indefinite test.
  Both GUI clients use the private default devices; this lab does not claim
  device-picker acceptance. The test-only source fixture uses real media
  APIs, not a GUI injection path.
- Save only cropped, already authenticated fictional mixer controls from the
  owned app window after checked values, or the precisely anchored numeric
  crop on failure. CI records safe fixed labels, ratios, and image hashes;
  no raw PCM, full native logs, credentials, or executable upload.

Local offline checks:
```sh
python3 -B -m unittest discover -s scripts -p 'test_gui*.py'
python3 -B -m unittest discover -s scripts -p 'test_run_*media_lab.py'
git diff --check
```

The hosted workflow `.github/workflows/native-participant-mix-gui-lab.yml`
builds the exact reviewed staged source and runs the native GUI path in an
isolated network namespace. The actual result must be recorded with its
workflow run and source SHA; CPU/driver behavior, hardware, real game,
physical Windows/WAN, and distribution readiness remain separate gates.
