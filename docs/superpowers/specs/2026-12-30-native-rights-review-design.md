# Native Windows rights evidence without distributing the candidate

The owner asked for an ordinary v0.2.0 installer, not an alpha label or a source build.
The one-shot 675b806 frozen run 52702081165 was separately approved for numeric/hash
evidence only and failed on the MSVC help exit before SDK build. That ref/job is
immutable; do not rerun or reuse it. The 3ff514 independent privacy review accepts
the observed isolated revocation only with the documented private-livekit topology.
Physical/WAN and distribution acceptance are independent.

## Approaches

A bounded JSON of identities and filtered symbols is insufficient: an independent
reviewer cannot inspect the complete actual map, original notices or applicable
static CRT terms. Uploading the candidate into a public Actions artifact or a draft
before rights clearance would distribute unreviewed code. A second paid private
repository, personal Windows PC access, or a guessed legal approval is not permitted.
Use a *new, separately authorized* source/metadata-only review lane, initially
with no binary transfer. The ordinary branch can prepare and test the pure text
projection; that does not activate a frozen run.

## Evidence contract

The actual runner must retain fresh exact SDK archive, PEs, generated DXBC objects,
native object graph and originals until the review completes. Bind source commit/tree,
run/first attempt, SDK/PE hashes, initial inventory SHA and raw file SHA and size.
No rebuild, fallback stock SDK, or substituted object. Preserve every line of both
actual MSVC linker maps and all RSP inputs (including non-runtime inputs); replace
only known fixed absolute root prefixes with named relative aliases. Refuse unknown
absolute paths/credentials rather than silently redact map rows; an absent ephemeral
input is explicitly marked, not invented. RSP input record joins the actual installed
library hash+size and relative identity to each map member. Include exact licensed
open-source materials already obtained from pinned public origins, not arbitrary
runner files or proprietary tool binaries. Include full source/target index,
GN/Ninja archive source mapping, exact shader-object receipt, original renderer
source/license identity and a fresh same-compiler 16-object reproducibility check.
Collect official public VS/SDK license terms and REDIST references separately;
do not repackage vendor installer/license files without identifying applicable rights.

Current `native_package_evidence.py` requires `evidence/native_toolchain_provenance.json`
but the builder produces only `native_toolchain_observed.json`. The current reference
rendezvous accepts only two files. Extend a **new independently attested** review lane
to carry actual reviewed toolchain provenance and required public notice text; bind
its manifest to the initial complete evidence and exact SDK/PE bytes. Validate that
every and only observed static runtime map/member is reconciled to its selected
installed library (relative path, hash, size) and reviewed applicable source/terms.
Copy only validated exact text into the same local build's collector. The missing
review remains a hard blocker until a real independent reviewer returns that
record; an automatically generated "approved" document is never a solution.

## Sources and human review

- [Official VS 2022 REDIST](https://learn.microsoft.com/en-us/visualstudio/releases/2022/redistribution)
  and [VC redistribution guidance](https://learn.microsoft.com/en-us/cpp/windows/redistributing-visual-cpp-files?view=msvc-170):
  review the specific observed CRT/SDK library object identities and the edition's
  actual license applicable to the hosted build, not a generic "Microsoft is OK".
  [Official licensing terms index](https://visualstudio.microsoft.com/license-terms/).
- [LLVM licensing policy and compiler exception](https://llvm.org/docs/DeveloperPolicy.html):
  inspect actual compiler-rt/runtime provenance and applicability; compiler output is
  not automatically all proprietary compiler code. Identify what is linked and which
  notice conditions remain. Include the exact public upstream license text if required.
- [Official WebRTC sources](https://github.com/webrtc-sdk/webrtc/blob/a6e44487fb2a1bf9d6e741fe25cb21d21d478215/LICENSE)
  and actual generated notices; [Opus license](https://opus-codec.org/license/),
  [WebM VP8 license](https://www.webmproject.org/license/software/) and
  [additional IP grant](https://www.webmproject.org/license/additional/): review exact
  production source/objects, licenses and intended redistribution separately from
  a generic claim that all media codecs are free.
- [MSVC full path link report](https://learn.microsoft.com/en-us/cpp/build/reference/link-repro-full-path-rsp?view=msvc-170)
  and pinned renderer build.rs/HLSL: establish all selected input identity and the
  actual embedded 16 shaders without distributing compiler/objects.
- [GitHub artifact download access](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/download-workflow-artifacts):
  public repo artifacts are accessible to readers; a future text-only evidence artifact
  itself needs the exact separately approved scope. No binary inside, no encoded
  binary, no screenshot, raw environment, PCM, or arbitrary log.
- [GitHub Releases REST API](https://docs.github.com/en/rest/releases/releases?apiVersion=2026-03-10):
  draft listing is limited to repository push access. A draft is still delivery,
  only after rights clearance and separately approved exact asset hashes/audience.
  Creating a release on a target that changes workflow files relative to the default
  branch requires workflow-write permission not available to GITHUB_TOKEN. The
  owner connector can create a separately authorized exact restricted draft, not
  a hidden automatic release. A same-runner upload to an existing reviewed draft
  would require a separately agreed repo-scoped expiring contents-write token exposed
  only to the transfer step, no credentials persisted or passed to compiler children.
  If that access cannot be supplied safely, do not horizontally move unreviewed bytes
  via a public Actions artifact. State the actual transfer blocker.

The independent reviewer can inspect original public texts and exact source evidence
without making an unsupported legal assurance. The same runner needs enough protected
time for review; do not ask for another one-shot ref until the complete export,
review intake, and scoped post-clearance transfer have been exercised/authorized.

[Exact independent-review procedure and record schema locations](../../NATIVE-RIGHTS-REVIEW-PROCEDURE.md).


The later owner-approved conditional [restricted member transfer design](2026-12-30-restricted-member-transfer.md)
is independent of the two pre-approval source/text artifacts. It does not
change any original native rights/runtime/installer or physical acceptance
gate. The actual ordinary Windows 2022 debug desktop map measured
146,353,693 bytes in 52718229828, above the old generic 128 MiB text cap.
Only the exact complete desktop/server map entries have a separate finite
256 MiB cap; every original line, spelling, source path classification, raw
pin, and 512 MiB total bundle bound remain checked; no filtered map substitutes
for it.
