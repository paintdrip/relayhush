# Disposable: calibrate the private output observer independently of WebRTC

**Do not merge or publish this branch as an application.** Ordinary source basis: [c9a6404](https://github.com/paintdrip/relayhush/commit/c9a6404b0a2d4d764d9878c115c1854fcf45ab5d). This is a fixed control with **no app build**, no SFU, no network service, and no observation of a person or real device. It cannot grant an application pass, change a failed interval, clear a license or install anything for a member.

## Why this control

[Four previous predeclared B-only processing rooms](https://github.com/paintdrip/relayhush/actions/runs/52442443216/job/162228557125) all failed their original gates. Disabling only B automatic gain did not prevent the generated 700 Hz reference from dropping to 0.02× at both A and C while the virtual source stayed 1.00×. All observed Pulse source/stream gains remained unity. This is separate from the receiver-only missing onset.

After A resumed listening to B, in both speech rooms A’s own private output stream was running and uncorked by the +350 ms snapshot. The existing speech player started +660/+670 ms after the click; the first original A recorder bytes came 1361/1352 ms **after the player started** versus 13/11 ms on independent C. A’s mic stayed closed. A’s first third did not independently match, last two did. Neither a stream state nor a pipe clock tells when a physical user heard a word.

## Predetermined matrix, one free Linux job

Two fresh independent [PulseAudio null-device servers](https://www.freedesktop.org/wiki/Software/PulseAudio/Documentation/User/Modules/#module-null-sink) in a new loopback-only network namespace. An already-authored offline voice fixture is synthesized to memory using eSpeak NG stdout, never a microphone. Its *identical complete bytes* are written by independent output players to the two known private `out` sinks. The original acquisition tool is used unchanged to read only their monitors; no normalization, trimming, replay or post-failure retry. No SDK, codec, AGC/AEC/NS, group, permissions, GUI or server is in this path.

| Fresh run | Output A | Output B |
|---|---|---|
| BOTH_WARM | Continuously playing silence | Continuously playing silence |
| A_STOPPED | Stop for 6 s, resume silence before recording | Continuously playing silence |
| B_STOPPED | Continuously playing silence | Stop for 6 s, resume silence before recording |
| BOTH_STOPPED | Stop for 6 s, resume silence before recording | Same |

Both sinks must have their own process-matched, uncorked player and report RUNNING before the first recording is requested. For the restarted endpoint the creation time must be 300–650 ms before the recording (nominal 350 ms). At +1250 ms both write the same entire phrase; actual launch times are printed and bounded. Every captured 6 seconds must be present. The original whole-utterance checker and all three existing section scores are logged, alongside integer userspace delivery timestamps. A missing original whole match makes this control red after all four arms, not a product failure by itself.

An independent **file-only** alignment example reports how the unchanged matcher responds to known removed prefixes of 0–60 ms. In that example only, the input deliberately starts late. It makes no claim that any real recording lost exactly that much. No instrument fills in missing data on a product test. If the null-only case also loses evidence the observation path matters; if all pass, null sinks alone under these conditions have not explained the product failure. Neither possibility can replace the actual call.

No encoded or decoded sound, screen, URL, source name, PID or credentials are kept/exported. Only known roles, counts, scores and timings. No private releases, uploads or packaging workflow.

**Pre-registered acquisition comparison.** Retain all original four fresh null-output controls and numeric thresholds. On four further fresh pairs open one fixed, continuous recorder per role while still stopped, requiring 100 ms of original PCM from *each* before the predetermined restart. Do not shift the six-second restart or the 350 ms + 1.25 s phrase lead if readers are not ready. Compare the entire original ten-second output with the unchanged speech matcher and negative foil; each role additionally needs whole ≥0.90 and all three independent parts ≥0.85. No WebRTC, new renderer, mic, device, binary, upload or permission change. This tests the instrument, not product acceptance.

**Next comparison, ordinary shipping member source, not a release.** One host builds the ordinary gain-enabled GPUI client once; no Rust source switches, no processing changes. Two fresh, separately authorized private three-member rooms use the same local C 40% voice/35% stream settings. After positive participation, A and B have explicitly opened only their synthetic mics. At +2/+12/+22/+32 seconds the sham only reads the actual button label; the other room actually mutes/restores/mutes *only C’s stream at A* on the last three edges. Original two-second captures begin at +4/+14/+24/+34 (reject >320 ms timing error), retain all 10 required levels×4 checkpoints, original bounds and C receiver counters. Report B700 at A, C and B’s generator separately. No amount of sham success clears a failed real interval; no replays. Third fresh room retains 19 original speech turns but spans the A and B Listen edges with one already-reading set of six private pipes. Original player, 1.25s authored silence, relative gain, privacy/quiet gates and foil do not change; elapsed player time after the actual click is bounded and reported. The previous ordinary cold/acquisition product runs and independent known-file calibrations stay separate.

The [standalone known-file comparison](https://github.com/paintdrip/relayhush/actions/runs/52446145200/job/162240728900) has now actually passed: all eight prearmed captures matched whole 0.96–0.99 and all sections 0.96–1.00, including all previously stopped roles. These readers had 1,998 ms of confirmed observation *before* cold outputs resumed; the calendar from output resumption to the players stayed 1,612–1,613 ms. The product reference uses exactly ~2 s **while still deaf** before the real Listen action, not an added pause after it.
