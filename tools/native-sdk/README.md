# Native SDK validation

## GN on the hosted Windows candidate runner

The previous [hosted build](https://github.com/paintdrip/relayhush/actions/runs/52243283755)
completed source pinning, dependency sync and all four SDK patches; it then
failed in the depot-tools batch bootstrap, not in the compiler. Run GN directly
from the [WebRTC DEPS-pinned package](https://github.com/webrtc-sdk/webrtc/blob/a6e44487fb2a1bf9d6e741fe25cb21d21d478215/DEPS).
Check its location, PE header, reported revision and SHA before generation.
The upstream [notice generator](https://github.com/webrtc-sdk/webrtc/blob/a6e44487fb2a1bf9d6e741fe25cb21d21d478215/tools_webrtc/libs/generate_licenses.py)
separately calls its pinned depot gn.py with the existing Python interpreter;
its target, graph and notice checks remain mandatory. No PATH GN, external
stock library, binary upload or distribution fallback.

 
## Archive inspectors are separate from the pinned compiler

[Hosted run 52245847287](https://github.com/paintdrip/relayhush/actions/runs/52245847287)
completed pinned source and dependency checks, four SDK patches, DEPS-pinned GN
generation and both production closures (1242/1243 targets, Opus/VP8 present;
no identified FFmpeg/OpenH264 targets). It stopped before compilation because
Chromium's minimal toolchain lacked `llvm-ar.exe`. No library, EXE, notices or
runtime success from that run.

The exact [Windows-2022 runner image manifest 20261213.394.1](https://github.com/actions/runner-images/blob/win22/20261213.394/images/windows/Windows2022-Readme.md)
lists LLVM 20.1.8. The image's [LLVM installation recipe](https://github.com/actions/runner-images/blob/win22/20261213.394/images/windows/scripts/build/Install-LLVM.ps1)
installs that version; the LLVM source documents [COFF archiving](https://github.com/llvm/llvm-project/blob/llvmorg-20.1.8/llvm/tools/llvm-ar/llvm-ar.cpp)
and [symbol listing](https://llvm.org/docs/CommandGuide/llvm-nm.html).
Use only that image-installed pair at canonical `Program Files/LLVM/bin`.
Require actual AMD64 PE headers, exact version output and record each SHA-256;
fail before remote checkout if either is absent, redirected, or wrong version.
No tool found through PATH, VS fallback, downloading arbitrary unpinned tools,
or substitution for DEPS-pinned Chromium compiler, linker, GN or ninja.

Before expensive source sync, the actual tools must build two **synthetic**
AMD64 COFF test archives and enumerate both members, show the expected defined
external symbols while excluding static/undefined symbols, and detect the
deliberately forbidden `av_malloc` symbol in the second archive. The synthetic
COFF fixture is not shipped or used for compilation. Any inspector diagnostic
output, even with zero exit code, rejects partial evidence. The two executable
hashes must remain unchanged before/after real archive/final PE screening.

Local independent tests passed 16/17 (one optional original-stock-artifact test
skipped), including actual diagnostic stderr refusal and COFF structure.
Available GNU `ar` and `nm` independently read the generated AMD64 COFF fixture
and its defined external symbols. Hosted LLVM fixture execution and the full
new build are still required; an older inspector failing to understand any
actual archive member is a hard failure, never an exception to screening.
No uploads, no general license or patent clearance, no physical-media claim.
