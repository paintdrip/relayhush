# Headset gain: source-only native APM controls

The ordinary candidate with AEC disabled, high NS and AGC enabled passed real
two-member SFU/TURN, group speech (including quarter-level speech), screen
and local mixer. Two numeric group windows still exceeded 1.45 at both
listeners with a clear unchanged input. This control compares three fixed
policies against the same invented inputs, not recorded voices or a release.

- policy 0: no AGC; policy 1: original adaptive analog; policy 2: fixed digital.
- All three use the exact same pinned SDK, AEC disabled, high NS enabled.
- `window.cc` derives the fixed original [window control](../apm-window-control/check.cc);
  it retains all input/phase/delay rules, adds first/second one-second resume
  windows, and tests three gain policies. The existing stricter diagnostic
  interval 0.65–1.45 and no more than one out-of-band tenth are unchanged.
- `speech.cc` derives the original [phrase control](../apm-speech-transfer/check.cc);
  it contains no microphone, network or file operations. Two voices are the
  original pinned Flite utterances; dry full/quiet, independent carrier full,
  noise full/quiet. The original source-qualification and whole/third matcher
  and minimum 20% source-band level remain required; do not score unqualified
  originals as successful.

With the verified original SDK/Clang, 144 windows per policy yielded:

| AGC mode | Rows exceeding the original 9-of-10 criterion | Global min/max |
| --- | ---: | --- |
| disabled | 0 | 0.778 / 1.222 |
| adaptive analog | 54 | 0.769 / 1.501 |
| fixed digital | 54 | 0.769 / 1.501 |

All three passed 8/10 phrase conditions. The two failures were quiet+noise
*source* qualification (original input scores 0.533 and 0.655), so none can be
counted as intelligible quiet-noisy coverage. With AGC disabled the two dry
quarter-level phrases passed both listeners' matcher thresholds: score 0.936
and 0.898, band level 0.927 and 0.871 of source, all three sections. This is
why the supported headphone profile can choose a fixed OS input level rather
than adaptive output gain; genuine client, physical/WAN, and license tests
remain required. Never infer that all noisy environments or loudspeakers work.

Use the archive/headers/compiler verification and commands in
[window control](../apm-window-control/run.py) and
[phrase control](../apm-speech-transfer/run.py), replacing only the compiled
check.cc with the applicable source here. The window executable prints only
numeric receipts. For speech, invoke synthetic_case for A/B, each of
(model, level)=(0,100),(0,25),(1,100),(6,100),(6,25), policies 0..2;
the original shape/section matcher and protocol.retained calculate the rows.
No binaries, PCM, secrets, or human data leave the private process.
