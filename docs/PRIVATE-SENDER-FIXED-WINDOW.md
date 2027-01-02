# Focused private sender comparison: fixed acquisition, peer deafen, own republish

This diagnostic-only sibling follows the independently observed [one-shot
sender diagnostic red](https://github.com/paintdrip/relayhush/actions/runs/53242044606/job/164879383924).
In that room A's source RMS increased 27316→38298 ppm (1.402×), C inbound A
27430→37997 ppm (1.385×) with no concealed/inserted/removed samples, independently
decoded C A carrier median 755→836; the final-second mixed C 400-Hz ratio
0.96/1.07/1.83 was a separate frequency metric. A's source interval had
2030/3410 ms durations, so it was not sample-aligned to the final one-second
frequency window. The ideal quantized generated 400-Hz amplitude-modulated
fixture varies by under 0.6% RMS between those interval lengths even at arbitrary
envelope phase, but the actual input monitor did not observe the selected
remap and no exact A publication relation was established across those two
windows. A's source statistic covaried with C; this does not prove a specific
DSP fault, APM boundary, NS causality or human-media impact.

The new single short room reuses that frozen diagnostic SDK/bridge and existing
private synthetic GUI, no production changes. It collects three *once-only*
two-second comparisons on the same invented fixture: before B deafen, after
B deafen while A remains active with the same publication, after explicit A
mute/unmute creating a new microphone publication while B remains deafened.
The only product actions are normal synthetic UI controls. No NS/AEC/AGC,
gain, signal, media-permit policy, original failure, threshold or network changes.

The existing A and C virtual readers, plus A's exact micfeed monitor/remapped
mic and own out monitor are measured concurrently; the B silent reader is
not started because it could artificially stretch the bracket. The remap is
verified to derive only from the private synthetic micfeed. Every reader must
deliver 96000 mono 48-kHz samples, with tight bounded delivery clocks; sender and receiver start/end acknowledgments and counter durations must both fit the same bounded
approximately two-second bracket. One local read-only SFU participant snapshot
before and after each window must establish exactly three active authenticated
synthetic participant lease identities, one current A microphone and stable
C microphone, correct B microphone withdrawal, A unchanged SID for deafen
and a distinct A SID after explicit republish with unchanged lease. Source
observer independently verifies its current exact linked microphone, consent
epoch and sender/source stats in each bracket; C observer verifies its own
selected A microphone and same received track per interval, plus independent
decoded 100-ms energy/carrier bins for its covered final second. These are
contemporaneous but not sample-synchronized observations. No ID, lease, token,
PCM, screenshot or arbitrary SDK output leaves the ephemeral fixture. All
scope/timing/receipt failures become Unknown or fail the separate diagnostic;
no repeats or substitute readings. A successful comparison means only that
three windows were measured, not that any original numeric test passed.

The new first-created own branch at attempt 1 authenticates the exact
completed prior run/job red step 16 with preceding steps successful and
unique current branch run via read-only Actions metadata. No dispatch,
rerun, branch recreation, artifact, remote mutation or user-device access.
The ordinary workflow and earlier diagnostic are unchanged. Expected runtime:
roughly 20–35 minutes including the same native build, short room, 42 minute
timeout. Local tests: `python3 -B -m unittest discover -s scripts -p
'test_gui_sender_focused.py'` and `test_hosted_sender_focused.py`. No hosted
measurement has been executed by this branch author.
