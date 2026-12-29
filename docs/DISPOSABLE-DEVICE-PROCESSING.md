# Disposable: B’s automatic gain and the timing of two private virtual endpoints

**Not the product, and never an input for packaging.** Base: [ordinary GPUI source 27dfa44](https://github.com/paintdrip/relayhush/commit/27dfa44339a02a1b4e7a4692f4fa21b8ce63c284). This branch changes only the disposable source staging, the private Linux fixture and this branch’s own read-only testing workflow. No audio processing environment flag is added to the application or published SDK.

The [five previous B-only arms](https://github.com/paintdrip/relayhush/actions/runs/52437170080/job/162211018267) did not justify disabling echo cancellation or noise suppression. The [ordinary delivery clocks](https://github.com/paintdrip/relayhush/actions/runs/52438612865/job/162215780366) distinguished two observations: B’s generated input remained present but a carrier fell at two receivers; in a fresh speech-only room a listener’s first virtual sink bytes arrived late and its first third of a phrase did not match. These may have different causes. Neither is evidence about a physical laptop.

## Before running: four fixed arms, no retry to obtain a pass

| Fresh private room | A and C | Normal B device source |
|---|---|---|
| Original carrier/stream test | Stock | Stock |
| Original carrier/stream test | Stock | Only automatic gain disabled |
| Three actual GPUI clients, speech only | Stock | Stock |
| Three actual GPUI clients, speech only | Stock | Only automatic gain disabled |

One executable and one ordered matrix on a free standard Linux runner. The [locked upstream C++ function](https://github.com/livekit/rust-sdks/blob/3e9c6ef26537d11623a56729ffb56f42cccfe2a0/webrtc-sys/src/peer_connection_factory.cpp) is changed only in a freshly staged temporary copy after validating the exact original registry archive, reviewed bridge, normal entry and provenance. All modes preserve echo cancellation and noise suppression. A source change, unmarked binary, inherited override, non-owned actor or unapproved mode refuses the differential. Each arm gets its own fresh TEST-NET-only network namespace, no uplink, private audio servers and generated fixtures. Original limits, silence, consent clicks, unequal-resource failure, typed gates and controls remain intact. Failure in an earlier arm is retained; later rooms are independently reported.

## What the optional observation can and cannot tell us

During original acquisitions a background reader uses only [PulseAudio’s documented CLI](https://wiki.freedesktop.org/Software/PulseAudio/Documentation/User/CLI/) to **list** four categories on A and B’s independently created null-device servers. It never uses the host socket, chooses a new input, records another stream, changes volume, opens a mic, adds a sleep in front of the stimulus or retries a failed interval. An explicit no-autospawn configuration, owner-private directory, exact socket identity and already-running normal app PID/executable are required.

For each A/B app, output contains only nominal role, actual elapsed begin/end, counts and numeric source/stream configuration. `*_pa` is the configured equal-channel Pulse value (65536 means unity), **not received signal level**. Counts match only an exact app PID reporting a stream on the exact named endpoint; zero is not proof of silence. `out_state`: 0 idle, 1 running, 2 suspended. Unknown, missing or ambiguous values remain -1/UNKNOWN; an independently unavailable probe cannot make a failed acoustic gate pass. No PID, socket, source name, session identity, address, waveform, unfiltered dump or binary is exported. Aggregate readers can overlap in time but do not claim a sample-accurate common clock.

Carrier snapshots: 0.10/1.10/1.75/2.50 seconds from that acquisition; any point beyond its actual end is absent. Speech: 0/0.35/0.80/1.30/1.90/2.60/3.80/5.00 seconds from just before the actual Listen click, without waiting to start the original utterance. Repeated read-only calls may themselves slightly change OS scheduling; compare the independent [ordinary, unmodified scenario](https://github.com/paintdrip/relayhush/actions/runs/52441199184). Never substitute this branch for that acceptance, actual hardware, independent review or distribution permission.
