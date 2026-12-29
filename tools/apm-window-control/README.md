# Known references, no device: 100-ms sender APM control

Predeclared diagnostic, not a usability verdict or a DSP change. The real GUI device-edge experiment observed zero forward processing callbacks in nine confirmed stopped intervals (it did not establish the reverse-callback pattern). In a failing ordinary room each virtual microphone measured ~5,999 arbitrary tone units; the member's own frequency on its separate OS playout was around 0.03–1.20% of input. A spectral contribution is **not proof** of coherent self-echo. A clean publisher input is not a guarantee of stable gain after processing.

The earlier device-free calibration used 2-second early/late medians and a 400 Hz near source with a continuing third speaker. This one instead computes the unchanged quadrature magnitude in **each 100-ms slice** of the last second of a 2-second interval (all ten shown as min/median/max relative to the median reference). It keeps the exact 5 Hz amplitude modulation, tests both 400 and 700 Hz publishers and two vs three participants. Alternate a remote participant's voice off/on while our mic stays open, then actually pause near ProcessStream between own stop/reopen. It compares an independent render reference with the same reference plus a deliberately correlated 1.2% near component, not a claim that the real playout contains that component. A second private control period omits reverse callbacks only when no other voice or modeled component is present. Both checked high noise suppression and echo processing always remain enabled; compare the upstream desktop adaptive-analog option with fixed gain. Unlike a real hardware volume control, input samples remain identical at a stated fixed analog level. Opposite/positive samples test the meter. No mic, network, encoder, device, member binary, hardware, recording or shipped configuration. Output only bounded numeric summaries.

Follow-up declared after the first calibration: repeat the same model with **0.083%** coherent amplitude (5/5,999 observed on the failing party's own OS output in a different ordinary room). Compare the 1.2% coherent variant to an equal 1.2% reference whose sign changes each 100 ms. Its magnitude in each of the ten measured individual windows is exactly equal before integer mixing, yet the unweighted mean of the ten individually normalized correlations with the coherent signal is zero (a whole-second energy-weighted correlation need not be zero because the 5 Hz envelope gives alternating windows unequal energy); transitions can create sidebands. These are possible references, **not an identification of the real AEC reference or an acoustic leak**. Labels: 0=independent, 1=0.083% coherent, 2=1.2% coherent, 3=1.2% phase-alternating. The 0.65–1.45 range in this calibration is for comparison only, not the app verdict; actual per-phase minima, medians, privacy and numerical gates are unchanged.

## Reproduce

On isolated Linux x64 with the [exact LiveKit SDK](https://github.com/livekit/rust-sdks/releases/tag/webrtc-a6e4448) and the Chromium Clang version from the diagnostic workflow, run:

```sh
python3 -B tools/apm-window-control/run.py /path/linux-x64-release /path/clang /private/path/check /path/verified-sdk.zip
```

The check compares **every extracted SDK file** to the digest-pinned original archive, then builds and invokes the no-device control. Do not upload the temporary executable. [Desktop option mapping](https://github.com/livekit/libwebrtc/blob/a6e44487fb2a1bf9d6e741fe25cb21d21d478215/media/engine/audio_processing_controller.cc#L347-L375).

Recorded 252 rows (36 configurations × seven phases), ten 100-ms windows per row. Below, exclude each row's baseline phase; fractions count individual remaining windows outside the **diagnostic only** 0.65–1.45 range, followed by observed global extrema. Do not substitute these ranges for any real application or privacy gate.

| Known synthetic render component | AGC off | Desktop analog AGC on |
|---|---|---|
| Independent | 0/360, 0.722–1.191 | 0/360, 0.720–1.424 |
| 0.083% coherent | 0/240, 0.807–1.191 | 0/240, 0.805–1.424 |
| 1.2% coherent | 115/240, 0.001–4.035 | 115/240, 0.001–4.037 |
| 1.2% with alternating phase | 30/240, 0.084–1.200 | 30/240, 0.092–1.424 |

The 0.083% component approximated the **OS output band magnitude** of the failing A in a separate ordinary group call; here that magnitude alone did not reproduce the collapse. Neither a shared frequency nor this controlled change identifies the sender's actual reference path. These results do not justify disabling AGC, AEC or noise removal.
