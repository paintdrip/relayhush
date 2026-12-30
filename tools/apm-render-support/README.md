# A bounded far-spectrum test did not preserve the missing utterance

Source-only, local synthetic experiment. See the [predeclared hypotheses, limits and negative controls](PROTOCOL.md). It was motivated by the [single-stage late-reverb evidence](../apm-reverb-control), not by known acoustics of a real person. No changes were made to a member, microphone or network.

The same [pinned LiveKit/WebRTC residual estimator](https://github.com/livekit/libwebrtc/blob/a6e44487fb2a1bf9d6e741fe25cb21d21d478215/modules/audio_processing/aec3/residual_echo_estimator.cc) provides the early estimate and its own render power around the measured filter delay. Both alternatives keep stock for a broad, invalid, saturated or insufficiently supported observation. One omits only the measured late contribution outside the concentrated far bands; the other tests the entire late contribution under the same evidence requirement. The selector has no source, user or test-case labels.

```sh
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python3 -B tools/apm-render-support/run.py SDK_DIR CLANG_DIR SDK_ZIP EXACT_UPSTREAM_CC FRESH_PRIVATE_DIR
```

[Use the exact original compiler, SDK, upstream file and known utterances](../apm-reverb-control). The program refuses a changed input, rechecks unmodified native output and reports only aggregate synthetic measurements. The independent classification test verifies a deliberately eligible frequency pattern and rejects broadband/invalid/ambiguous inputs. Speech thirds and both echo ratios use the original independent matcher; no acceptance threshold was adjusted.

| Case | What was actually measured |
|---|---|
| All 21 media conditions | The rebuilt original and the archive matched **5,690,880/5,690,880 samples** and all stage metrics. Two alternatives × 21 conditions produced 42 rows. |
| Weak far carrier, qualified independent near speech | Neither switch activated in any of **735** linear blocks during the phrase. Output score was **0.049**, no thirds. |
| Stronger far carrier, qualified independent near speech | Neither activated in **685** linear blocks. Score **0.153**, no thirds. |
| True narrowband echo: linear / nonlinear | Alternative and stock whole/first-quarter residuals were **0.00071/0.00082** and **0.01963/0.01886**, respectively. |
| Real modeled narrowband route change across a capture stop | Both were **0.01892/0.01994**. |
| Broadband-to-narrow far source with real lingering reflections | Both were **0.00876/0.02372**. |
| Previously observed stopped broadband/multipath echo | Neither repaired it: whole residual stayed **0.56580 / 0.57823** in the two cases. |

One qualified double-talk model activated the selector in **1/685** observed linear blocks; the other eligible counts for the measured phrase intervals were zero. Identical reported whole/first-quarter metrics at five decimal places are not a claim that the two experimental streams always matched stock sample-for-sample. The exact sample-equality statement above applies only to the independently rebuilt original. The declared discriminator could not distinguish the two damaging modeled cases; retuning it on these cases would not be independent evidence. No trial or release is approved by this result.
