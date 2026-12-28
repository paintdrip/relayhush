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

 
## Sealed inspector result and the negative linker timestamp

[Hosted run 52247863477](https://github.com/paintdrip/relayhush/actions/runs/52247863477)
actually verified both x64 image tools, LLVM 20.1.8, and positive/negative
COFF fixture. Recorded inspector SHA-256:
 
- llvm-ar: `ac241b193d1954102c9282caa1fb0f2faf0331c6b3d137bc704a04b0f8763e76`
- llvm-nm: `bda095ade0b513bdf1c60f2fba85036c98f0b72c025531061931864f4213ff7a`

The two pinned GN closures were identical to the previous run. Actual pinned
Chromium clang reported 23.0.0git (20b6ec66967ac2a8f932863c1abf251e5b17a843).
Ninja reached C++ compilation and failed on the host `protoc.exe` link:
`lld-link: error: invalid timestamp: -2142000. Expected 32-bit integer`.
No custom archive/desktop/license result from that run.

The exact [DEPS-pinned build repo](https://github.com/webrtc-sdk/build/tree/d2fe8a958bfecec159f7a478ba487e41dd635a13)
uses [lastchange.py](https://github.com/webrtc-sdk/build/blob/d2fe8a958bfecec159f7a478ba487e41dd635a13/util/lastchange.py)
(default filter `^Change-Id:`, fallback empty stamp), then
[compute_build_timestamp.py](https://github.com/webrtc-sdk/build/blob/d2fe8a958bfecec159f7a478ba487e41dd635a13/compute_build_timestamp.py)
reads generated `LASTCHANGE.committime`. The latter quantizes default builds
to the most recent monthly first Sunday at 05:00 UTC. From epoch zero this
produces **exactly -2142000**, independently reproduced locally. The checked
[WebRTC fork pin](https://github.com/livekit/libwebrtc/commit/a6e44487fb2a1bf9d6e741fe25cb21d21d478215)
is a fork GitHub commit without the default Chromium Change-Id footer.
An isolated synthetic Git test with no footer confirmed the default filter
returns no revision and explicit all-commit filter returns exact HEAD.

The correction executes the exact official pin's lastchange.py with its
documented `--source-dir`, `--filter=.*`, `--revision-id-only` and
`--output` parameters after independently verifying HEAD and committer epoch
from Git. The generated pair, explicitly untracked under the
[pinned ignore rules](https://github.com/webrtc-sdk/build/blob/d2fe8a958bfecec159f7a478ba487e41dd635a13/.gitignore),
is regenerated and validated for exact hash, year and epoch. The actual
upstream timestamp program must output the independently reproduced value, in
unsigned 32-bit range. No arbitrary wall clock, source edits, disabled
reproducibility or substituted toolchain. GN's actual
[linker configuration](https://github.com/webrtc-sdk/build/blob/d2fe8a958bfecec159f7a478ba487e41dd635a13/config/win/BUILD.gn)
uses this value in /TIMESTAMP; all generated manifest timestamp flags must
match, and generated revision bytes must remain unchanged.
The exact failed protoc.exe target is built first and its actual AMD64 PE
timestamp must match before the complete :default build continues.

Local isolated tests: 20 passed, 1 optional original-stock-artifact check
skipped. A synthetic real Git commit lacking the footer reproduced empty
default filter and exact HEAD recovery; independent date computation
reproduced the exact -2142000 error. The hosted corrected result is still
required. Native SDK/EXE redistribution remains blocked.

 
## Sealed timestamp/build result, symbol gate remains closed

[Hosted run 52250253650](https://github.com/paintdrip/relayhush/actions/runs/52250253650)
confirmed the exact diagnosis: previous generated committime was **0**,
verified Git committer epoch was **1796133633**, and official source-derived
build epoch was **1793509200**. All 56 generated linker flags matched.
Actual rebuilt `protoc.exe` PE timestamp matched that epoch (SHA-256
`30f3c84c1bf1ec03000f8b1197984a8d95c7831e963251b40c151d9382659a0c`).
Full C++ `:default` Ninja build passed in 1236 seconds, native notice
generation passed, SDK headers copied, real member and external symbol
inventory commands completed. The archive member-name guard passed;
the external symbol guard **rejected** the candidate. Original build logs
lack exact matching identifiers, so there is no evidence for a specific
false-positive or an exception. No desktop linked, no artifact uploaded.

The next isolated run adds bounded diagnostics **only**, without changing
the forbidden expression or `check_symbols` behavior. It records unscreened
archive and generated notice hashes and actual inventory line counts;
logs at most 24 matching lines with exact public mangled identifiers (if
safely shaped), their SHA-256, safe member basenames and possible in-tree
Ninja source origins (clearly ambiguous if multiple, never treated as proof).
Independent member and generated notice checks still run, and the original
forbidden-symbol guard still blocks the candidate before Rust linking.
No raw logs, source contents, arbitrary absolute paths, account secrets
or binaries are published. Local guard/diagnostic tests: 22 passed, 1
optional original-stock-artifact check skipped.

 
## Sealed archive review: six MSVC return-type names, not an AVCodec library

[Hosted run 52256404059](https://github.com/paintdrip/relayhush/actions/runs/52256404059)
again completed the full native build and actual source timestamp checks:
80,596,666 bytes, 2,973 COFF members, 151,433 defined external symbol lines,
archive SHA-256 `f7d6fbc5dfe30be50d43b467fe7a1d46278802b98b5c00e2b4dd9a405c1b3975`.
Generated LICENSE.md SHA-256
`b20f90fa07f82ffc6287fc1869bbe2d3e3c4ac4aa869465c7505de8e571e28d6`.
The original member-name and generated notice guards passed. Notice headings:
webrtc, abseil-cpp, boringssl, compiler-rt, dav1d, fft, fiat, g711, g722,
libaom, libjpeg_turbo, libsrtp, libvpx, libyuv, nasm, ooura, opus, perfetto,
pffft, protobuf, rnnoise, spl_sqrt_floor, zlib. The original symbol guard
rejected exactly six lines, all in `codec_vendor.obj`, with one actual
generated Ninja source origin: `pc/codec_vendor.cc`.

Official exact pinned [codec_vendor implementation](https://github.com/livekit/libwebrtc/blob/a6e44487fb2a1bf9d6e741fe25cb21d21d478215/pc/codec_vendor.cc#L1331-L1435)
and [header](https://github.com/livekit/libwebrtc/blob/a6e44487fb2a1bf9d6e741fe25cb21d21d478215/pc/codec_vendor.h#L98-L116)
define the six methods returning `webrtc::CodecList`; the
[actual class definition](https://github.com/livekit/libwebrtc/blob/a6e44487fb2a1bf9d6e741fe25cb21d21d478215/media/base/codec_list.h#L20-L90)
contains WebRTC's vector of Codec. Independently fetched exact source SHA-256:

- pc/codec_vendor.cc: `194626db1f51f1333276cb27140fd9a171dc97d18ff48e2b57ec1370c090d621`
- pc/codec_vendor.h: `b2ac8df98e9faecc18227d0ec7d20d69b28ca4896a9333d1276ef21d3b9c9dea`
- media/base/codec_list.h: `eee749c177715123c22d9198c21e325f3e1083f61b25a933e39349bfae415f7b`
- media/base/codec_list.cc: `a6ba9b18215288d049487bad5357fefcd82413126940ebe2ab1d094a6ab42262`

The installed independent LLVM 19 Microsoft demangler decoded each exact raw
identifier to `class webrtc::CodecList __cdecl webrtc::CodecVendor::...`:
GetAudioCodecsForAnswer, GetAudioCodecsForOffer, GetVideoCodecsForAnswer,
GetVideoCodecsForOffer, audio_sendrecv_codecs, video_sendrecv_codecs. This
matches the exact pinned implementation and [Microsoft's documented decorated
C++ names](https://learn.microsoft.com/en-us/cpp/build/reference/decorated-names)
including return types. LLVM 20.1.8
[`llvm-nm --demangle` uses its real Microsoft demangler](https://github.com/llvm/llvm-project/blob/llvmorg-20.1.8/llvm/lib/Demangle/Demangle.cpp);
the new hosted gate requires every actual raw and corresponding exact
demangled signature once in the known object, four exact independently pinned
source hashes (only checkout LF/CRLF normalization), and a unique generated
Ninja object/source origin. No wildcard AVCodec, FFmpeg or OpenH264 exemption.

Only the exact observed return-type encoding inside those six fully matched
symbols is classified as WebRTC's C++ class. An extra raw name, different
member, invalid demangle or source change still fails. Defined symbol and
new independent undefined-external scans remain mandatory; the exact known
undefined references can be classified only after their actual definitions
have passed review. The final PE map must match the exact same symbol token
and webrtc:codec_vendor.obj library/object identity. Original graph, manifest,
member, real forbidden symbol, PE import and generated notice expression remain
unchanged. The final verifier now requires actual `--source-root` and
`--gn-out` alongside archive/graph/map/import evidence so it redoes the
classification itself. Actual legal approval still separately requires
complete final dependency/SBOM/notices/patents/provenance and runtime review.
Local tests: 25 passed, one optional stock fixture skipped, plus actual LLVM
19 demangle of all six exact names. Hosted LLVM20, Rust link, final PE,
local native runtime tests and codec capability gate are not yet passed.


## Source-only no-G.722 candidate (additional strict legal gate)

The stock archive has FFmpeg and cannot be distributed. A separately built candidate can also include G.722, whose original CMU contribution notice needs independent clearance; the Underwood public-domain statement covers his own contributions, not automatically the CMU code. Relayhush's required voice codec is Opus, so remove G.722 from the **compiled native upstream factory registration** rather than just hiding it in the GUI. The isolated candidate applies `patches/no-g722-builtins.patch` (SHA-256 `9aeb0e35155819d8ef97712de5da261734f1538a3c9bd69e505c8bc189bb4e5e`) after the four original upstream patches and checks exact pinned source hashes before and after the patch. The three edited upstream files are libwebrtc's [factory GN](https://github.com/livekit/libwebrtc/blob/a6e44487fb2a1bf9d6e741fe25cb21d21d478215/api/audio_codecs/BUILD.gn), [encoder](https://github.com/livekit/libwebrtc/blob/a6e44487fb2a1bf9d6e741fe25cb21d21d478215/api/audio_codecs/builtin_audio_encoder_factory.cc) and [decoder](https://github.com/livekit/libwebrtc/blob/a6e44487fb2a1bf9d6e741fe25cb21d21d478215/api/audio_codecs/builtin_audio_decoder_factory.cc). Opus and other existing reviewed codecs remain registered. All old FFmpeg/H26x checks remain; the G.722 implementation must be absent in actual GN dependency closures, Ninja graphs, archive members, defined and undefined external symbols, final PE map/imports, generated license headings, and native sender **and** receiver codec capability lists.

The candidate also requires device-free real duplex compressed Opus RTP over two same-process fresh native PeerConnections: actual private same-host ICE candidates, two different synthetic PCM tones decoded by the opposite peers, audio/opus-correlated inbound/outbound stats, no STUN/TURN service or platform ADM. This does not establish app authorization, internet connectivity, real Windows microphones, screen-capture hardware, or distribution approval. The ignored test is solely for this exact hosted branch. See [pinned Rust SDK peer connection API](https://docs.rs/libwebrtc/0.5.2/libwebrtc/peer_connection/struct.PeerConnection.html). Python source/negative guard regressions passed locally (28 passed, one optional stock fixture skipped); Rust formatting/parse checked; the actual Windows build and RTP test are pending until the hosted run seals.

The fresh linked candidate retains full actual [GN JSON](https://gn.googlesource.com/gn/%2B/HEAD/docs/reference.md), Cargo compiler-artifact streams for independent desktop/server release links, server PE/map and all existing native evidence in private hosted scratch. It runs the exact independent source audit commit `3446e4fe0f0c2202c38475dd146b11f84e83769b`, emits bounded public upstream paths/revisions/hashes only, and reports diagnostic evidence blockers. This does not authorize distribution; the audit's earlier graph/notice hashes intentionally differ and require independent review. No native binary or archive is uploaded, no release occurs, and no existing stock-only distributor guard is relaxed.


### Sealed Windows link and exact Rust bundle follow-up

Hosted run [52263028578](https://github.com/paintdrip/relayhush/actions/runs/52263028578) (7d9d640d65d02ea5a44f738d8af9b71272f5965e, still including G.722) built the exact 80,596,666-byte C++ archive (SHA-256 f7d6fbc5dfe30be50d43b467fe7a1d46278802b98b5c00e2b4dd9a405c1b3975; 2,973 members; 151,433 defined and 52,331 undefined external lines). Both actual defined and undefined archive screens passed with the six exact MSVC class return symbols. The fresh actual Windows x64 release desktop also linked (37,014,528 bytes, SHA-256 d9de4693658107d62f484c4b7276e59d0b60499f02f608a5d8385075071ac7af), but map screening correctly rejected five hits. Four exact already-reviewed class signatures and one exact anonymous namespace MatchCodecPreference local return-type symbol were identified in the actual libwebrtc_sys-2322f81b7f1ebc34:codec_vendor.obj context, not the SDK archive's original file name. Pinned upstream [pc/codec_vendor.cc](https://github.com/livekit/libwebrtc/blob/a6e44487fb2a1bf9d6e741fe25cb21d21d478215/pc/codec_vendor.cc#L552-L555), SHA-256 194626db1f51f1333276cb27140fd9a171dc97d18ff48e2b57ec1370c090d621, defines the exact three-argument function returning webrtc::CodecList; independent LLVM 19 Microsoft demangler confirmed the full exact anonymous namespace signature (status 0).

Do not match arbitrary libwebrtc_sys map objects or arbitrary AVCodec names. The updated final screen requires actual fresh successful [Cargo compiler-artifact JSON](https://doc.rust-lang.org/cargo/reference/external-tools.html#artifact-messages), the exact locked webrtc-sys@0.4.2 release rlib, one unique codec_vendor.obj in each actual archive and byte-identical object content from llvm-ar p. [Rust static-library bundling](https://doc.rust-lang.org/rustc/command-line-arguments.html) explains why the map names the Rust archive. The additional exact map-only local symbol requires actual llvm-nm --defined-only raw+Microsoft-demangled symbol evidence in that precise source/member; no general local-symbol or AVCodec prefix exemption. The original defined/undefined external guards, map/import and G.722 guards remain active. Actual same-bundle Opus and VP8 object linkage is required. The exact final screen now also needs --cargo-artifacts <root>/evidence/desktop_artifacts.jsonl --cargo-target <root>/cargo-target.

No-G.722 hosted run [52268088413](https://github.com/paintdrip/relayhush/actions/runs/52268088413) sealed **before native compilation**: a Windows short/noncanonical temporary path in the negative patch test caused G722_PATCH_PATH_REFUSED instead of expected hash rejection. The fixture now resolves its temporary path before writing files (production path/hash checks unchanged). Actual no-G.722 native results remain unverified. Local regression suite after both fixes: 29 passed, 1 optional stock fixture skipped. This is a source-only correction with no workflow change and no additional hosted run. The next verification must rebuild the exact frozen final application revision and custom SDK together on the isolated hosted runner, with current independent notice/runtime review; the old PE and archive are not distributable.


## Exact frozen v0.2.0 candidate and independent review rendezvous (source-only contract)

Do not start this workflow until the maintainer explicitly authorizes creating the one new isolated ref at its exact frozen commit. The candidate workflow targets only refs/heads/media-native-final-20261228, a first non-forced push creating the ref (zero before SHA), attempt 1, GitHub-hosted Windows 2022 and the repository identity. The authenticated push event after SHA, GITHUB_SHA and actual clean Git HEAD must agree; the original checkout must be v0.2.0. No rerun or additional push triggers a native job. No main workflow change or release/tag operation occurs. Working paths remain private to one bounded ephemeral hosted runner.

- Checkout uses exact LF bytes. The participant-gain source helper stages two hash-pinned official crate source archives in a distinct private directory. The original clean source commit and original/staged Cargo manifests, lock, full source inventories, path-patched package archive and original legal material hashes are bound. The candidate compiles from the actual staged Cargo project with `stable-client,voice-vp8-only`, exact resolved five features (DX12/native renderer and portable provenance included), locked release desktop and separate default/dynamic CRT server. Actual Cargo metadata identifies the exact staged webrtc-sys 0.4.2 manifest/path package ID; compiler artifacts must match that exact identity before the unique bundle/object proof. An explicit actual MSVC default-toolset linker is used; selected tools and private map/import hashes are recorded as factual provenance, not runtime-redistribution clearance.
- The fresh DEPS-pinned no-FFmpeg/G.722 SDK is built once, actual archive and PE link map/import/capability screens remain fail closed, and the same hosted candidate requires real device-free native Opus RTP. The final desktop/server compiler-artifact JSON is kept privately. Same exact EXE hashes are checked around private actual server two-identity auth/text and normal owned Windows GUI/DX12 smoke if the integrated exact script supports explicit paths/hash/private capture directory. The low-level native RTP test is not a two-executable application media, physical mic, screen, WAN/TURN, or privacy-revocation test. Missing actual same-byte media/installer/runtime/physical proof remains blocked. Never represent a source test or synthetic fixture as that acceptance.
- Run the independent integrated source/notice collector on the actual staged project plus original canonical source checkout and source proof. A private package stage may be prepared only if actual full evidence has no hard blockers, exact same-EXE runtime acceptance exists, and the separately authored final component dispositions (not generated by this job) match the exact actual source/graph/notice component and source-adjacent set. A changed graph, incomplete CRT/SDK license material, absent actual media proof, absent pre-reviewed disposition map, or unsupported stage remains a blocker.
- The only pre-approval export is **one** independently validated canonical ASCII JSON file, max 16 MiB, immutable one-day retention, named native-final-review-evidence-json. Explicit typed rows contain actual package/features/compiler roles, canonical public upstream source/notice paths/revisions/hashes, GN graph labels/types/deps/source pins, native archive member basenames/origins, scoped symbol/map findings and raw file hashes (not raw logs/full symbol bodies), exact bundle/object proof, system DLL/CRT facts, source/tool/runtime SHA evidence and private package manifest path/size/SHA if prepared. Raw error bodies, absolute/private paths, credentials, files, PE/object/archive/SDK bytes, generated media/screenshots and arbitrary strings/attachments are never exported. [Artifact v4 immediate immutable availability](https://blog.github.com/changelog/2024-02-12-github-actions-artifacts-v4-is-now-generally-available/) lets the independent reviewer retrieve factual metadata while the same runner retains candidate bytes.
- If technical/runtime/stage prerequisites exist, a separate at-most-25-minute read-only review rendezvous polls only the designated owner repository's first immutable refs/heads/media-native-review-20261228. No checkout or execution of downloaded review code. The exact ref SHA is corroborated by GitHub REST and git ls-remote; record/proof Git blobs and SHA-256 are checked. Actual maintained connector Git commits have an unsigned verification status (8ae1df48…, 16519699…, 4d87d0b…); a nonexistent verified-commit badge is not the gate. The source-only independent record must be attested by the exact GitHub keyless review workflow, with immutable signer and source SHA/ref, actual first owner push workflow run/attempt, public repository/owner IDs, hosted-runner/push fields and transparency log, exact verified subject digest and invocation URI. Candidate compares the exact review workflow and isolated validator bytes to its own frozen sources. See [GitHub attestation verifier](https://cli.github.com/manual/gh_attestation_verify) and [Sigstore certificate fields](https://github.com/sigstore/sigstore-go/blob/main/docs/verification.md). The attestation authenticates the submitted facts; it does not determine legal rights.
- The review record in tools/native-notices/review-rendezvous/review-record.json binds exact candidate identity/ref/source SHA/tree/run/attempt/product/feature/lock hash, single public evidence and private raw inventory hashes, both exact EXE sizes/hashes and exact private package manifest. Its file records allow only review.json, expected-graph.json, component-dispositions.json and bounded UTF-8 JSON/TXT/MD proofs under proofs/. No executable, archive, secret or arbitrary path. The candidate fetches no code from the review ref for execution. The independent package verifier must validate all separately authored decision proofs and exact same private bytes; timeout, mutated ref, replay, signer mismatch, missing evidence or blocked package remains fail closed. No auto-approval boolean.
- A successful independent package verifier may make a **local** approved native ZIP and factual digest receipt (private_release_handoff.json). The receipt expressly does not assert installer/physical/transfer/publication readiness. The candidate job has only read permissions and does not upload, cache, create a draft, push a tag, or publish binary bytes. Exact runtime and installer/portable acceptance gaps remain blockers. If the owner later explicitly authorizes a restricted GitHub draft handoff (not a public Actions artifact), the separate authorized exact-byte operation must first verify complete installer/physical/rights evidence and that the approved draft is push-collaborator-only, targets the exact already-existing source commit, has no published tag, checks exact approved assets and hashes, and after creation GET confirms draft=true and unauthenticated asset access is denied. [GitHub REST releases and draft visibility](https://docs.github.com/en/rest/releases/releases) apply; never widen candidate token permissions or substitute a different commit to bypass workflow permissions. The production main workflow identity/provenance and explicit public release decision remain separate. If the restricted boundary or authorized credentials are unavailable, do not transfer the local ZIP; its bytes disappear on runner termination, and a later build needs new authorization.

The protocol is source-only and not yet a hosted acceptance result. Local native/source/metadata regressions: 38 passed, one optional stock fixture skipped. Current known actual G.722-excluded build has not yet been compiled after the prior fixture failure. The exact final DX12 UI interaction and full Windows same-executable media/revocation/installer/physical evidence are not inferred from prior runs.


### Two-phase factual native reference delta and final member package gate

The old independently reviewed native reference deliberately predates G.722 exclusion and must not be overwritten from Windows-produced output. The first factual JSON includes actual initial raw inventory SHA, old reference SHA, both PE and SDK size/SHA, raw GN closure counts/SHA, canonical native notice records digest, original source/patched path-package hashes, actual generated LICENSE headings/SHA and GN target/source-inventory SHA. Its full canonical typed data is independently reconstructed from private files immediately before the single-file export; no arbitrary metadata or editable local receipt can authorize a review.

A factual first review can be obtained even when Windows same-byte full product runtime remains partial. It requires actual both linked PE records and SDK/graph facts; a missing pair cannot start a reference review. Ref refs/heads/media-native-reference-review-20261228 and its own exact keyless workflow are a separate immutable owner-authorized source-only lane, with the same signer source pin, reviewer record/subject SHA, verified source/signer commit and hosted invocation/Tlog/repository/owner IDs. The source record under tools/native-notices/native-reference-rendezvous/reference-review-record.json binds exact initial candidate identity, public evidence hash, initial inventory hash, SDK and both PE hashes, and exactly two UTF-8 data-document records: native-reference-review.json and independently reviewed actual component-dispositions.json. The latter must match actual GN generated and source-adjacent legal component paths/hashes; a proposed pre-freeze component list is not final admission and cannot be auto-promoted.

The factual native-reference-review.json is checked against the exact initial inventory and actual new GN/raw LICENSE/source facts, exact pinned no-G.722 patch and only intended removed component g722; no runtime/license waiver or broad graph substitution. The independent collector re-runs on **same held PE and SDK bytes**, a fresh private output sibling and four explicit arguments: --native-reference-review, --native-reference-review-sha256, --native-reference-review-record-commit, --prior-inventory. Subsequent hard blockers remain blockers. Only the bounded derivative typed source/evidence digest and actual private stage manifest path/size/hash rows may be emitted in stdout; no second artifact is uploaded, no raw PE/MAP/SDK/private paths are emitted. The final package review remains a different immutable keyless lane tied to the original public evidence and exact new inventory/stage digests. Native reference review is factual only, not a package or legal decision; a rejected review, mutated ref, mismatch or timeout is not caught as success.

Final desktop self-check requires unique exact version/native voice/Windows/no devices, software VP8 <=720p30 policy, subscriber-local voice/stream gain compiled true, and Windows native DX12 renderer compiled true markers. These indicate compiled flavor only, not application media/physical acceptance. The final package review record additionally binds independently authored proofs/installer-toolchain-review.json and proofs/approved-native-installer.json as regular exact hashed JSON members, without enabling a local boolean or unchecked installer. Only after actual independent complete package verification and local ZIP/receipt, a final separate same-host workflow step calls the integrated scripts/build_verified_member_packages.py with exact expected commit and private build root; it must return MEMBER_WINDOWS_MSI_AND_PORTABLE_EXACT_LOCAL_PASS and produce evidence/member-release-receipt.json. It cannot be passed before that script is integrated and actual same-byte MSI/portable/launch/restart/hash evidence observed. No binary upload or draft/public release operation is part of the candidate workflow. The currently unavailable full exact Windows application media/revocation/physical evidence still blocks package admission.

Local source-only regression verification after these changes: 40 passed, one optional stock fixture skipped. Actual final candidate Windows build/reference review/installer remain pending until the maintainer's explicit frozen ref approval.


### Exact installed-library provenance and Windows transport isolation

The final MSVC toolchain must actually support the official [Visual Studio 2022 17.11+ /LINKREPROFULLPATHRSP option](https://learn.microsoft.com/en-us/cpp/build/reference/link-repro-full-path-rsp?view=msvc-170). The selected x64 link.exe help is checked **before** the native SDK compile. The actual final desktop and separate server links write private evidence/desktop_link_inputs.rsp and server_link_inputs.rsp. This option lists the full actual link input paths without copying the input libraries. Unsupported tool, missing report, unquoted/nonlocal/relative report row, an actual runtime-library path outside the verified installed MSVC/Windows SDK/Chromium Clang/Rust roots, missing/ambiguous mapped runtime alias, or missing desktop mapped static-runtime evidence fails closed. No guessed PATH/LIB selection, no permissive waiver. The private observed toolchain report binds each actual selected installed library by canonical toolchain-relative path, name, size and SHA and exact map alias/object-member rows; only these typed facts, counts and raw report SHA/size may be exported. No RSP body, absolute path, copy of MSVC/SDK/CRT library, object or other binary is uploaded. An independent native runtime/REDIST/legal review still must assess the actual selected libraries; observation is not permission.

**Windows RTC isolation correction:** the earlier raw same-host ICE helper filters gathered candidates but does not establish a kernel/network namespace boundary for the sockets themselves. It is not executed on the hosted Windows host, including the final branch. The candidate compiles all media tests, then runs the explicit local policy/quality tests and exact synthetic native source/track/capability tests only; the low-level RTC transport test remains ignored/unrun and records status blocked-unverified-windows-network-isolation in native_rtp_isolation.json. Do not mark the raw Opus transport, exact Windows desktop-binary media, physical endpoint, screen, VPN or revocation gate passed based on candidate-capability or source-level tests. A separately reviewed, verified isolated Windows runtime/container would be needed before starting the raw socket test; no host firewall changes or network fallback. The ordinary GUI DX12 test uses an explicit fresh private capture directory under RUNNER_TEMP, no image export. The final package review and member packaging cannot be admitted while required runtime evidence is missing.

Source-only verification after these changes: 43 passed, one optional stock fixture skipped. The /LINKREPROFULLPATHRSP actual Windows tool and report, the exact final Windows source/GUI/installer/runtime and legal decision still require the one authorized frozen build. No new hosted job, final/review ref, binary or artifact transfer has been started.


## Separate preliminary Windows SDK-only diagnostic

The maintainer may separately authorize one fresh creation of refs/heads/media-native-preliminary-20261228. It is an informational native C++ SDK source build, not the frozen final v0.2.0 candidate, and cannot satisfy same-byte app review. The one-shot hosted Windows workflow requires exact repository/owner first push/ref/commit and clean source, attempts=1, bounded timeout, no subsequent build on this branch. It applies the same exact no-G.722 factory patch and full FFmpeg/G722 graph/Ninja/archive member/defined-plus-undefined/demangled/native-notice/source checks, then stops before Rust setup, app link or RTC. A pinned independent source-only notice collector records actual GN/source-path/revision/notice facts and missing final app/runtime/legal proof as blockers. It never signs/approves the result. The sole optional pre-review export is a strict canonical reconstructed metadata JSON of actual SDK archive SHA/size, generated notice headings/raw SHA, raw graph/hash/counts, public source/legal path and revision/hash references, member basenames/origins, scoped symbol rows/raw evidence hashes and blocker categories/digests, one-day retention. No raw SDK/PE/CRT/archive bytes, logs, private paths, screenshots, audio or user data. Technical SDK success is not legal approval, native desktop success, final source freeze or app runtime acceptance. A final build still requires a separate exact source/SKD/PE/runtime and independent review. Local preliminary scope/metadata checks and existing native build fixtures: 24 passed. No final or review ref is created by this workflow.

The first dedicated preliminary run 52282814722 stopped before any native build on a Windows negative fixture: JSON-escaped backslashes made a text replacement fail to alter the test filename. The test now constructs actual modified Cargo JSON records and checks existing wrong target root and wrong alias paths; production screen unchanged. The one authorized repair run uses fresh media-native-preliminary-20261228-r2 and a separate cheap actual Windows source fixture job; the expensive SDK-only job requires its success. No repeat if actual SDK job is active, no final or review ref, no runtime, no binary transfer or legal approval.
