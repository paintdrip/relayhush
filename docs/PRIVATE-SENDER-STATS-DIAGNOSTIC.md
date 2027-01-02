# Isolated synthetic sender-source statistic witness (diagnostic branch only)

The normal numeric media gate is unchanged and remains mandatory. This optional
diagnostic does **not** make a failed run pass, establish a stable release,
or diagnose an ordinary member's microphone. Do not execute it following an
ordinary success or use it to retry until green. This branch is not for
distribution.

The exact numeric failures on [e5bf731](https://github.com/paintdrip/relayhush/actions/runs/53232260088/job/164847840081)
and [7a4ab54](https://github.com/paintdrip/relayhush/actions/runs/53237299903/job/164864188809)
plus a [passing unchanged run](https://github.com/paintdrip/relayhush/actions/runs/53233451800/job/164851701468)
localize an intermittent 400 Hz A-microphone amplitude excursion to a common
path heard at two independent receivers, including a separate selected decoder
on C. They do not prove an APM, codec, or hardware fault. The headset profile,
gain, mute, consent, signal stimuli, timing, numeric thresholds, and original
workflow have not changed.

## What this optional witness measures

Only if the dedicated `synthetic-sender-stats` feature is compiled for Linux,
**not** with `isolated-media-evidence`/stable-client, and a private synthetic
fixture explicitly sets its scope, the actual A/B GUI member can query its
currently granted local microphone's existing SDK sender. No new capture,
sample access, subscription, gain, microphone, or processing operation is
introduced. Default and stable builds omit the observer entirely, including
ordinary `--all-features` builds (which select isolated-media-evidence).

The isolated fixture validates its private TEST-NET namespace, dedicated
virtual Pulse socket per role, and creates a short private scope marker using
real synthetic registration IDs and the exact room. The observer separately
checks loopback gateway endpoint, namespace inode, private interface names,
private owned directory/socket, exact room, assigned account ID and authenticated
lease suffix. Before and after every asynchronous query the same current local
published microphone, enabled/unmuted gate, current consent epoch, publication SID
and RTC track ID must still match. IDs stay in memory and are never output.
A missing or non-current track produces Unknown without a new capture/query.

Pinned LiveKit 0.15.0's `LocalAudioTrack::get_stats()` uses its own transceiver
sender, and pinned libwebrtc 0.5.2 exposes `RtcStats::OutboundRtp` with
`media_source_id` and `RtcStats::MediaSource` with track identifier, audio
energy and total samples duration. One audio outbound row, one matching
MediaSource row, same track/SID/source/outbound and consent generation,
newer timestamps, positive duration, nondecreasing cumulative counters and a
finite bounded energy delta are all required. The observer checks observed
duration against elapsed bracket wall time, then calculates
`sqrt(delta energy / delta duration)` as parts per million. No raw samples
or user names, tokens, track/source IDs, raw stats or arbitrary strings are
serialized/logged. Output is only the fixed role A/B and bounded scalar
duration, elapsed time, RMS ppm, packet and byte counts or **UNKNOWN**.
SDK serde-defaulted zero counters are not treated as silence: a positive prior
cumulative duration, energy, packet and byte count is required for the active
synthetic source. Missing rows, ambiguous mapping, muted/withdrawn track, absent SDK source
link, changed epoch, resets, incomplete timing and malformed data all stay
unknown, never interpreted as silence. See the [W3C WebRTC Stats source definition](https://www.w3.org/TR/2026/CRD-webrtc-stats-20261210/#dom-rtcmediasourcestats).

This is a sender-reported track source statistic, not direct APM internal
processing stages, sample-aligned timing, codec causality or a human/WAN
proof. A stable sender measure while receiver energy shifts would narrow
investigation; a shifting sender source energy would support an upstream
source-path variation, not prove noise suppression causally responsible.

## How to verify, without scheduling a hosted run

Pure metrics and actual pinned SDK type adapter:
```sh
cargo test --locked --offline -p relayhush-media -p relayhush-desktop \
  --no-default-features \
  --features relayhush-desktop/gpui-shell,relayhush-desktop/synthetic-sender-stats \
  --lib --bins sender_stats_lab
python -B -m unittest discover -s scripts -p 'test_gui_sender_stats.py'
python -B -m unittest discover -s scripts -p 'test_gui_mix_bracket.py'
bash -n scripts/run_isolated_gpui_sender_diagnostic.sh
```

Actual native compilation needs the verified existing pinned SDK, compiler and
normal Linux dependencies. The receiver-gain lab's separately staged exact
reviewed upstream bridge must still be used for any future hosted execution;
a stock SDK is adequate for compilation only, not for the gain lab.

If separately authorized after a real mandatory original failure, retain its
result and use a **new** private diagnostic room in the existing isolated lab
with a separately built desktop containing the above feature. As with the
existing lab, input is invented A/B tones and one separate C synthetic fixture;
no physical microphone, user account, private media or external SFU. Build and
artifact JSON must unambiguously identify the diagnostic binary. Use the separate
`relayhush-sender-diagnostic-{desktop,control,source}-build.jsonl` files in
the disposable runner directory; the ordinary build receipts are not overwritten. Its
`--self-check` marker is required for the diagnostic workload and forbidden
for all ordinary workloads. The wrapper accepts only an explicit original
failure and a disposable runner directory; it creates a once-only marker
before executing the distinct test workload. For example, after the caller
has retained its original failing outcome and arranged the existing pinned
isolated runner variables:

```sh
RELAYHUSH_ORIGINAL_NUMERIC_OUTCOME=failure \
  bash scripts/run_isolated_gpui_sender_diagnostic.sh
```

The wrapper does not schedule, publish, clear or modify the original job
result. Do not remove its once-only marker to rerun. The diagnostic may fail
or remain Unknown. The measure brackets are asynchronous, bounded and never
make the primary recorder wait for a diagnostic receipt. Reports are read
only after the primary interval has finished. The original PASS/FAIL and
its thresholds remain unchanged regardless of the diagnostic result.

Local diagnostic-branch verification: the pure reducer tests, pinned SDK typed
adapter tests and strict native desktop/media Clippy passed against the actual
verified Linux WebRTC archive. The native diagnostic desktop self-check
reported its feature marker and no devices accessed; the stock SDK reported
subscriber-local gain/headset bridge unavailable as expected. The Python
typed parser and once-wrapper refusal tests, existing bracket, numeric and
ready-capture tests passed. No three-client diagnostic room was started and no
actual sender linked-stat receipt has yet been obtained; availability and
semantics of that receipt on the staged gain bridge remain unverified.
