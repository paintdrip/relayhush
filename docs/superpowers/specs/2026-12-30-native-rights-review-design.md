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


The independent reviewer requires even transient compiler-created link inputs
to be tied to the actual held build. The pinned Rust compiler supports
[`-C save-temps=yes`](https://doc.rust-lang.org/rustc/codegen-options/index.html#save-temps)
and its [exact link implementation](https://github.com/rust-lang/rust/blob/4fe83d837d4fb63f0c49e9bf5c74ea07cb8ced25/compiler/rustc_codegen_ssa/src/back/link.rs)
retains its link temporary directory when that option is enabled. Both ordinary
and protected final-bin links request it explicitly. Every complete ordered
RSP row must now be retained and hashed. Missing temporary objects, ambiguous
or unknown paths and failed actual metadata are blockers, never waived.


On 8c01444 [run 52721132570 / job 163166929340](https://github.com/paintdrip/relayhush/actions/runs/52721132570/job/163166929340)
the official age preflight, actual held Windows member UI and 16 original PE
shader bytes passed. The full desktop map fit the new 256 MiB dedicated cap and
normalized; the exact RSP (111,014 bytes) failed syntax validation. The parser
now reports only allowlisted structural counts and accepts a single canonical
local drive path per line, with or without the report's quotes and exact
extended local-drive spelling; if an input is ambiguous, unsupported,
unknown-root or missing, review still fails. Shader reproduction reached the
pinned archives, exact HLSL/build source and actual discovery rlib, then failed
on a sanitized Windows environment key (plain dict keys uppercase, unlike
`os.environ`). Case-insensitive exact single-key lookup and the same Cargo
package-root shader compiler working directory address the demonstrated
stage; [Cargo build scripts documentation](https://doc.rust-lang.org/cargo/reference/build-scripts.html)
defines that working directory. Reverification on an actual hosted Windows
compiler remains mandatory, with no shader-byte comparison relaxed.


On [be817149 / job 163177620889](https://github.com/paintdrip/relayhush/actions/runs/52724311333/job/163177620889),
the actual held 2022 desktop map normalized; complete ordered RSP had 421
rows, 413 quoted local drive absolute and eight rejected not-local-absolute.
No invalid quote, blank, ambiguous component or extended-local-drive was
observed. Keep those unknown input identities blocked; the next ordinary
probe exposes only fixed syntax categories and SHA-256 of any syntactically
valid bare filename, never a raw unclassified path or an inferred origin.

The corrected discovery reached the actual pinned Windows SDK and compiled
all 16 original debug-profile HLSL shader forms, but exact bytes differed.
Do not claim debug reproducibility or weaken the exact-byte criterion.
The actual final profile is release /O3, so the exact VS2022 ordinary
prepared member proof now also compiles actual release-profile desktop/server
and runs the same native user entry; the 2025 test remains debug. Only
independent reproduction of all 16 exact release objects in the same held PE
can pass that preflight. This remains an internal stock SDK diagnostic;
no source or binary release clearance.


On [8a0b13e / job 163186134648](https://github.com/paintdrip/relayhush/actions/runs/52726833849/job/163186134648)
the actual VS2022 release-profile source/feature compiler scope passed; every
one of the 16 named valid DXBC outputs reached the full mapped-readonly PE
lookup, but the prior **16 distinct content hashes** assertion failed.
Optimized same-stage named entry points can produce the same exact byte
stream; the identities are 16 distinct source entry names, not an assumption
about optimizer deduplication. Debug still strictly requires 16 distinct
content hashes. Release requires all 16 exact named objects, validated DXBC
and exact mapped bytes, only same-stage equivalence groups, and the separately
reconstructed pinned FXC /O3 output must agree in all 16 names/sizes/SHA and
the entire equivalence partition. Any missing object, cross-stage duplication,
nonidentical reconstructed bytes or changed group remains a blocker.
The actual optimized relationships still require a fresh exact hosted proof;
the original red result is not erased. The independent RSP probe runs from
compiler-scope success even if an unrelated shader/UI diagnostic fails.


A tiny actual pinned Rust final-bin/CRT link is also rehearsed before the
ordinary expensive stock SDK build. It uses the same VS2022 linker, saved
temporary objects and raw full-path RSP; only the structural census is logged.
If an input is still unclassified, the probe reports it blocked and does not
turn that observation into rights clearance. The complete held desktop/server
RSP gates remain mandatory.

On [414f057 / job 163196489184](https://github.com/paintdrip/relayhush/actions/runs/52729899685/job/163196489184),
the release held PE matched all 16 named valid generated shaders and 15
unique byte streams; the only equivalent group was
`monochrome_sprite_vs.cso` / `subpixel_sprite_vs.cso`. This was not yet
independent FXC reproduction. The release self-check failed with Windows
pipe-closed error 232 while the GUI-subsystem process was printing; its
normal user path was not reached. The harness must own the child, drain
both redirected streams, require bounded completion and actual zero exit,
before the same UI markers, graphical tests and held-file checks. See
[official ProcessStartInfo redirection](https://learn.microsoft.com/en-us/dotnet/api/system.diagnostics.processstartinfo.redirectstandardoutput).
Independent FXC reproduction now depends on the separately observed held
PE shader receipt rather than successful GUI interaction; neither gate
waives the other.

The minimal actual Rust RSP had 28 rows, 23 quoted local file paths and
five structurally classified quoted linker options. The full actual desktop
RSP had 421 rows, 413 paths and eight such options: five matching the
minimal fixture's lengths and three additional. This is consistent with the
pinned [rustc MSVC linker](https://github.com/rust-lang/rust/blob/4fe83d837d4fb63f0c49e9bf5c74ea07cb8ced25/compiler/rustc_codegen_ssa/src/back/linker.rs#L1033-L1054)
and [crate debugger visualizer construction](https://github.com/rust-lang/rust/blob/4fe83d837d4fb63f0c49e9bf5c74ea07cb8ced25/compiler/rustc_codegen_ssa/src/back/link.rs#L3139-L3185).
The new parser recognizes only an exact single `/NATVIS:<absolute local
.natvis file>` argument, with or without one complete quote wrapper, and
records the type `natvis-debugger-visualizer` alongside all ordered file
inputs. [MSVC's actual option](https://learn.microsoft.com/en-us/cpp/build/reference/natvis-add-natvis-to-pdb?view=msvc-170)
embeds debugger visualizations in the PDB and is ignored without a PDB.
Every accepted file, including every NatVis record, must still be retained,
identified under a known precise root and hashed. Missing, redirected,
unknown/ambiguous inputs and every other linker switch stay blocked.
Actual exact option classification and retained original hashes must be
confirmed by a fresh hosted preflight; the prior failures are not erased.

On [d0c7e60 / job 163207374808](https://github.com/paintdrip/relayhush/actions/runs/52733114290/job/163207374808),
the actual release-profile desktop/server compiler scopes and held native
GUI entry, authenticated server chat receipt, settings, restart and normal
close passed. Exact independent pinned Windows SDK FXC /O3 reconstruction
also passed **all 16 named objects, 15 unique byte streams**. The ordinary
stock diagnostic PE was 52,118,528 bytes; signed-in settings idle p95
working set 52,428,800 and private committed 37,064,704 bytes in the
eight-measurement 4.02s observation; private committed is not resident RAM.
The exact desktop map normalized; 421 ordered RSP rows comprised 413
ordinary file paths, seven recognized NatVis arguments and one still rejected
quoted linker option at the first row. The same first 113-character option
was present in the tiny Rust RSP of 28 rows, of which 23 were ordinary file
paths and four were NatVis. The former assumption of five system NatVis
records was not confirmed; the actual one remaining option is unresolved and
not waived. The separate small Windows2022 prerequisite now exits red on
unknown syntax or missing retained input before the expensive stock SDK
matrix can start. It uses only an allowlist from the
[MSVC official options](https://learn.microsoft.com/en-us/cpp/build/reference/linker-options?view=msvc-170)
for diagnostic name and structural argument classification, without printing
any argument value or arbitrary option name. It also must project all
original tiny binary link input hashes and typed runtime members. Complete
desktop/server projection remains mandatory; the exact candidate is not yet
cleared.

The new separate tiny [7d2455b / job 163219134330](https://github.com/paintdrip/relayhush/actions/runs/52736587697/job/163219134330)
identified row 1 in the actual 28-row Rust linker report as the official
`DEFAULTLIB` option, with a canonical local absolute `.lib` argument
(length 113); it did not prematurely run the large stock SDK diagnostic.
The actual MSVC
[`/DEFAULTLIB`](https://learn.microsoft.com/en-us/cpp/build/reference/defaultlib-specify-default-library?view=msvc-170)
argument is a searched library, not PDB metadata. Recognize only that exact
one absolute local .lib spelling, typed `default-library`, retained and
hashed in its original row, participating in the full selected-library /
runtime-map-member binding. Do not resolve guesses or relative library
names, ignore absent files, permit `/WHOLEARCHIVE` or any other switch.
A fresh actual tiny and complete desktop/server proof must now demonstrate
the retained file bytes and exact attribution, not merely grammar.

On [4b96e92 / job 163221490691](https://github.com/paintdrip/relayhush/actions/runs/52737297847/job/163221490691),
the tiny actual Rust report parsed every one of 28 ordered rows: 23 file
paths, four NatVis and one DEFAULTLIB; original inputs were read/hashed and
the map normalized before the next linkage step refused a runtime map alias
with no unique selected installed input. The original alias criterion is not
changed: before the next bounded tiny link, emit only a known standard
runtime alias name (otherwise SHA-256), exact candidate and member counts,
and selected standard runtime alias names/known toolchain roles, never
a raw map row, path, arbitrary suffix or binary. A genuine missing or
ambiguous linked runtime origin remains blocked.

On [158b5fb / job 163223547975](https://github.com/paintdrip/relayhush/actions/runs/52737910737/job/163223547975)
the actual tiny Rust link confirmed all 28 retained original input hashes
and 3,197 normalized map lines. The map identified 110 `libucrt` members
but no selected full-path RSP library of that name; the only selected
standard runtime alias was `libcmt`. The transitive/default CRT input is
not visible in the original RSP and must not be assigned by guessed path.
The official [MSVC `/VERBOSE:LIB`](https://learn.microsoft.com/en-us/cpp/build/reference/verbose-print-progress-messages?view=msvc-170)
reports searched library/object names with paths and the symbols resolved
from libraries. The pinned [rustc successful linker diagnostic](https://github.com/rust-lang/rust/blob/4fe83d837d4fb63f0c49e9bf5c74ea07cb8ced25/compiler/rustc_codegen_ssa/src/back/link.rs#L982-L1138)
and [documented linker-info/message lints](https://doc.rust-lang.org/rustc/lints/listing/allowed-by-default.html#linker_info)
allow the same-link stdout to be retained privately as compiler JSON,
without modifying inputs or relinking the held executable. The tiny
experiment requests this progress output and emits fixed counts only;
unobserved, ambiguous or incomplete search/library/member identities remain
a blocker. No actual source/text package rights result yet.

On [19a4577 / job 163227011316](https://github.com/paintdrip/relayhush/actions/runs/52738946110/job/163227011316),
the exact successful Rust JSON capture contained 165 complete text lines,
149 canonical actual library search events and no unparsed search. This
observed MSVC release did not print Loaded-member events, so the project
does not invent them. The program must correlate the actual full MAP linked
runtime member names to a unique canonical library path among actual
searches (no conflicting RSP path of the same basename), retain and hash
the original library, and demonstrate every actual map member uniquely
exists in its real archive listing from the pinned [llvm-ar](https://llvm.org/docs/CommandGuide/llvm-ar.html)
inspector. Preserve the normalized complete verbose report, original raw
pin, all observed ordered searched paths and original file records as a
distinct observation from the original RSP. Ambiguous archive members,
multiple search paths, missing input files or inconsistent map remain
blocked. This diagnostic is not yet a replacement for the independent
complete desktop/server evidence gate.

On [07f18c8 / job 163230447618](https://github.com/paintdrip/relayhush/actions/runs/52739972740/job/163230447618),
the actual tiny Rust/MSVC same-link proof retained and hashed all 28
original RSP rows, all 149 complete ordered actual search rows (23 unique
paths) and the normalized 3,197-line map. Every actual mapped standard
runtime member was uniquely present in the exact original observed archive:

| Archive | Exact map members | Actual index members | Original archive SHA-256 |
| --- | ---: | ---: | --- |
| MSVC libcmt.lib | 38 | 1,190 | `8fe40dd342b90b35d62b8f5d55b4e92df7785c122976618365cfe3b014cc857a` |
| Windows SDK libucrt.lib | 110 | 784 | `c3a20426b5142bfd0848468a3b95c47440759f0391ef2764e5020672811803cb` |
| MSVC libvcruntime.lib | 23 | 55 | `e4f8daf356d63592ff6d6f7ad90c8c9da4c1230273ad113a9a2b56afd6bfcb04` |

The former RSP-only diagnostic deliberately remained red in that rehearsal.
The proven exact common witness now joins RSP and separate search events,
requires all original byte hashes, unique searched MAP runtime-library
identity and exact member archive index for the tiny actual prerequisite,
ordinary desktop/server and protected real desktop/server. The latter two
request only final-bin link progress flags and retain original successful
Cargo compiler JSON, raw RSP, complete same-link stdout, each original
archive list and exact hashes in the private held evidence. Public factual
JSON binds counts and original pins, and the independent source-text
projection re-derives the exact search body from the held compiler trace
and rehashes all observed ordered file rows. It projects the full ordered
archive member name identity hashes plus actual mapped member names;
no runtime object, compiled library or raw unrelated vendor build path is
exported. Actual full desktop/server proof and independent rights decision
are still required. This is a transitive link-input attribution fix, not
an optimization or license waiver.

On [7218abd / job 163237163007](https://github.com/paintdrip/relayhush/actions/runs/52741968011/job/163237163007)
the combined tiny proof reached its final installed-library set binding,
then refused `RIGHTS_INSTALLED_RSP_SET_MISMATCH`. Original reported and
canonical resolved Windows paths can differ only in casing; this is not a
second physical library identity on normal Windows installed roots
([Win32 official naming conventions](https://learn.microsoft.com/en-us/windows/win32/fileio/naming-a-file)).
Match the known root and ASCII relative Windows spelling case-insensitively
but retain each original spelling in the ordered row. Every row must still
have the exact same original SHA-256 and size, canonical regular path and
expected count; duplicate installed identities even with differing case,
wrong roots and differing bytes remain refused. Log only aggregate count of
actual case-variant exact-byte matches, missing identities and expected rows.
The next actual link must verify whether the mismatch was casing; do not
erase the previous failure or infer a pass.

On [01719c0 / tiny job 163239782837](https://github.com/paintdrip/relayhush/actions/runs/52742740136/job/163239782837)
the strict actual common witness passed: all 177 original ordered
observations (28 RSP and 149 searches), 10 selected installed libraries,
zero missing, 34 case-variant rows proved identical original SHA/size.
All three exact original archive membership proofs again passed.
The [full release-profile job 163240265701](https://github.com/paintdrip/relayhush/actions/runs/52742740136/job/163240265701)
passed the actual held desktop/server GUI entry and independent FXC 16/15
reproduction again, but the ordinary link projection referred to
`desktop_artifacts.jsonl` rather than the actual ordinary workflow's
`desktop-artifacts.jsonl`. These are role-specific filename contracts;
the protected builder correctly uses underscore paths. Fix the exact
ordinary filename and run an additional actual dependency-free offline
tiny Cargo `compiler-message` JSON capture before the expensive build, so
both direct Rust and final Cargo stdout extraction are exercised. No new
physical, package, or full linkage pass is claimed from the earlier run.

On [69edd5a / job 163250919189](https://github.com/paintdrip/relayhush/actions/runs/52745890315/job/163250919189)
the genuinely held Windows release GUI and independent 16-name/15-stream
FXC reproduction passed again. The full actual desktop map normalized and
all 421 RSP rows parsed (413 ordinary, seven NatVis, one DEFAULTLIB).
Its actual successful Cargo JSON trace contained 3,517 verbose lines,
3,492 canonical search events / 390 unique paths with zero unparsed
searches. Standard runtime searches were unique for libcmt, libcpmt,
libucrt, libvcruntime and oldnames. The archive stage then refused a map
object basename present twice in one exact selected original library.
The observed hash of the MAP member name was
`e87f883aea2e0405b281f383f0152a53b622bfd112184257942656e4714c627b`.
Do not claim uniqueness or fail rights solely because one library contains
multiple same-named original objects.

Use the official [COFF archive format and second linker member](https://learn.microsoft.com/en-us/windows/win32/debug/pe-format#second-linker-member)
on the exact original retained archive SHA/size: verify the independent
ordered llvm-ar listing against the original member headers/long-name
table; every duplicate candidate retains actual archive ordinal/header
offset, object SHA/size and original member-name hashes. Match actual
MAP public symbol tokens against the original second-linker-member symbol
directory's exact object offsets, preserving symbol identity hashes and
candidate matches. Distinguish byte-equivalent candidates, established
MAP/directory membership for distinct bytes, or explicitly unresolved
distinct candidates in the same unique archive. No candidate is omitted.
Even where MAP symbol membership identifies a candidate, the independent
rights record must explicitly cover every actual duplicate candidate under
applicable same-archive terms. If those rights cannot be established, the
release remains blocked. Only factual counts and hashes are logged/eligible
for the complete normalized source-text proof; no object or archive bytes
leave the runner. The own COFF duplicate-index fixture also rechecks
actual pinned llvm-ar behavior before the complete hosted build.

On [2e09378 / job 163269399259](https://github.com/paintdrip/relayhush/actions/runs/52751346118/job/163269399259)
the complete actual ordinary release-profile Windows 2022 stock diagnostic
passed, with exact owned GPUI GUI and separately reproduced all 16 named
release shader objects (15 unique). The desktop map had 319,962 complete
normalized lines; 421 original RSP plus 3,492 actual search rows (390 unique
paths) yielded 3,913/3,913 retained original observations, 37 installed
libraries, no missing input. The separate server map had 56,306 lines;
168 RSP and 1,180 search rows (149 unique paths), 1,348/1,348 original
retained observations, 13 installed libraries and no missing input.
Actual runtime MAP members: desktop libcmt 50, libcpmt 26, libucrt 288,
libvcruntime 33; server msvcrt 37, vcruntime 1. Every exact original library
and actual mapped archive member is bound to the single observed library
origin. The 16 duplicate basename groups (35 distinct original object
candidates) all occur inside the exact observed Windows SDK libucrt
archive SHA-256 `c3a20426b5142bfd0848468a3b95c47440759f0391ef2764e5020672811803cb`
(43,370,172 bytes). 173 of 282 observed MAP symbols in those duplicate
groups remain unresolved between distinct same-archive candidates; no
unique object identity is fabricated. The separate rights reviewer must
cover all those actual candidate bytes within the applicable exact archive
rights, or refuse clearance. The desktop stock diagnostic EXE was 52,118,528
bytes and signed-in settings idle p95 working set 52,469,760 bytes, private
committed 36,728,832 bytes and CPU below resolution over 4.01s. This is
neither physical RAM/WAN proof nor native MSI distribution clearance.
