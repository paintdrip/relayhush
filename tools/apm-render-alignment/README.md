# Does an earlier far-end reference survive a microphone stop?

Private, offline model for Relayhush group audio. **Not a member change.** No device, human audio, network, download, recording, CI artifact or binary distribution. The question is whether keeping the real render history while capture is off lets a causal canceller resume without losing near speech or returning the far talker’s sound.

## Reproduce

Use the [verified Linux SDK and compiler, generated phrases and original listener scoring](../apm-speech-transfer), and the [pinned unmodified Xiph SpeexDSP 1.2.1 release](../apm-speech-alternatives). The [Xiph manual](https://speex.org/docs/manual/speex-manual/node7.html#SECTION00740000000000000000) describes the synchronous acoustic echo canceller, playback/capture ordering and the need to keep references aligned. Do not copy fixture output into a member.

```sh
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python3 -B tools/apm-render-alignment/run.py SDK_DIR CLANG_DIR SDK_ZIP SPEEXDSP_SOURCE_TGZ FRESH_PRIVATE_DIR
```

The driver rebuilds the pinned Xiph sources and the held SDK consumer. A small independent impulse test first checks all 480 samples in selected delayed frames, including a 1.5 s capture stop inside a 253-frame render series; unknown history is zero-initialized, delays 180 ms and above are refused. Only the live far samples enter this bounded history. Never invent microphone callbacks during a real stop. The test stimuli are entirely generated, measured in process and not saved.

Policies compared: original native (0); synchronous Speex + residual suppression into native high NS/AGC, without prealignment (9); same with report minus 30 ms headroom (15) or its full delay (16); and the headroom variant feeding **intact** stock native AEC+high NS+AGC (17). Cases include stable and stopped capture, near-only, double-talk, nonlinear echo, four reflections, falsely low/high reported delay, and one real modeled delay changing 60→90 ms while capture resumes. All 30 pre-existing common policy/case results (0/9, earlier shapes 0–8) matched the prior comparison exactly. All five candidates saw the same 20 cases and the same pass/fail/unknown gates.

## What happened

| Generated case | Original native | Aligned, cascaded policy 17 |
|---|---:|---:|
| Unrelated near phrase, weak alternating carrier in far reference | score 0.049, no thirds | 0.822, all three |
| Stronger 1.2% carrier in the reference | 0.153, not retained | 0.748, **first third still missing** |
| True echo only, 60 ms route after 1.5 s mic stop | residual 0.56580 | 0.01679 |
| True four-reflection route after same stop | residual 0.57823 | 0.00077 |
| True nonlinear echo, steady route | residual 0.00163 | 0.03599, **outside guard** |
| False 100 ms delay report for a 60 ms route after stop | residual 0.56580 | 0.32686, **outside guard** |
| Route changes from 60 to 90 ms while stopped | residual 0.69690 | 0.77742, **outside guard** |

Residual is output/input RMS, not amplitude heard by a human; the independent first-250-ms guard is also retained. A score without all three thirds is not an utterance pass. The quiet near input in two pre-existing shapes still does not qualify as a clean source; it is unknown, not a pass. These 100 policy/case pairs demonstrate a material edge case even when both algorithms receive actual render samples and never receive fake mic audio. No policy qualifies even for a normal-device trial. Do not ship it, treat a clock correction as complete, or infer acoustic behavior from an isolated model.
