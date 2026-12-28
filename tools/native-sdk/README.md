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
