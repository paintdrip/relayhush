# Relayhush

Link-only r2 failed at INSPECT_DESKTOP_CRT. The separate v0.2.1 r3 diagnostic verifies four signed Windows system components, both desktop reports and the unchanged server checks. No execution or distribution.

Link-only r1 ended at INSPECT after custom desktop/server links; keep the run immutable. The r2 diagnostic uses distinct server CRT evidence and bounded inspection substage/type reporting, not relaxed gates. See [the updated link-only evidence and limits](docs/V021-PRIVATE-LINK-ONLY.md).

Separate conditional [v0.2.1 custom link-only harness](docs/V021-PRIVATE-LINK-ONLY.md): local source preparation only, no run, executable export, runtime or distribution clearance. Historical release gates remain unchanged.

## 2027-01 native UX: where to resume
For changes to production media, voice UI, authorization or the relevant fixture code, wait for the real same-repository [two-peer and control-authorized PR labs](docs/TWO-PEER-MEDIA-LAB.md#premerge-coverage-2027-01-02) before merging. The path-trigger contract test is not runtime evidence; keep the existing main-push checks and distribution gates unchanged.

Chrono 0.4.46 is optional and selected directly only by `gpui-shell`; native
GPUI and stable-client still show local message dates. Do not select it in
the historical no-default-features text-only/portable-provenance graph: its
old user-visible format explicitly labels HH:mm UTC. Test both feature scopes
with `cargo test --locked -p relayhush-desktop --bin relayhush-desktop chat_time`
and the same command with `--no-default-features`. Verify exact full
normal/build graphs and unchanged Cargo.lock against the unchanged text
notice gate; see [ordinary source review](docs/2027-01-02-ordinary-direct-edge-review.md#feature-scope-narrowing).
This is not a prepared/stable package approval.

For a native UI panic on call join, do not bypass GPUI debug assertions. Build both call/control buttons and ordinary surfaces through `style_action_surface`, register hover/active once, and run `cargo test --locked -p relayhush-desktop --bin relayhush-desktop actual_gpui_call_buttons_register_pointer_styles_only_once`. The two-real-client hosted voice lab is a separate acceptance check.
For the compact pinned-message bar, preserve the current room/account scope and stable message IDs. The GPUI timeline gets lightweight pin summaries on its existing history poll; old pinned contexts are authorized foreground-only, and release evidence must check direct scroll, older context, return, owner unpin and membership denial. See [chat metadata](docs/CHAT-METADATA.md), [design](DESIGN.md) and [GPUI ScrollHandle](https://docs.rs/gpui/0.3.0/gpui/struct.ScrollHandle.html).
Read [the implementation/verification map](docs/2027-01-02-UX-ACCEPTANCE-RU.md) before changing any of the new controls. Verify the cross-platform GPUI binary and control server together. The old public build 2 and its local testing notes are not evidence that a later executable has passed the independent Windows distribution gate. Do not upload a stock-linked personal build or skip exact source, notice, Windows package, or private WAN acceptance requirements.
Voice notes and transcription (item 13) are deliberately deferred on the
load condition. PNG-only attachments are already supported; do not describe
them as nonexistent or reuse that image route as an audio upload. See
[voice-note feasibility](docs/VOICE-NOTES-FEASIBILITY-RU.md) for the actual
offline Opus probe and missing audio-record/player/ASR/load evidence.

For observed historical results rather than planned acceptance, see [the integration evidence and limits](docs/2027-01-02-UX-ACCEPTANCE-RU.md#фактические-проверки-и-границы-доказательств) and the [same-runner text-only ABBA](docs/benchmarks/UX-2027-01-02-TEXT-PAIR-RU.md). The independently built old/new loopback control servers preserve existing synthetic records through upgrade and backup restore; rollback from a pre-upgrade backup does not restore later writes. The linked b3f731 Linux native GUI PNG/copy/cancel/send run passed, but the contemporaneous Windows run did not produce the native bitmap preview: keep the actual Windows DIB/clipboard gate separate. The e5bf731 and b3f731 two-client native voice/relay-only TURN runs passed; the earlier numeric mix run remained red despite ordinary three-client speech and 50 calibration transfers passing. These outcomes belong to those snapshots, not the current/future final source or binary; repeat the required cases after changes and preserve earlier red evidence. Old prepared Windows 2022/2025 source locks require independent re-audit; do not treat ordinary source checks or inert MSI/shader structure as native installer or release evidence.



For local Windows voice recovery, read [build 2](docs/WINDOWS-VOICE-BUILD-2-RU.md).
Run the selected GPUI voice client with the actual feature graph. Exercise the
two-provider rustls regression, joining, a second join, stale callbacks, and
connection failures. Log typed outcomes only. Do not start the WASAPI meter
during enumeration, navigation, sign-in or call setup. The only capture action
for this meter is its explicit button. The separately generated local setup
checks the prior EXE and marker, preserves profile bytes, and saves a backup.
These local checks do not replace the independently reviewed release gates.
For the first manual transition from public v0.2.0.2 to a future eligible stable
MSI, use [the migration guide](docs/WINDOWS-FIRST-STABLE-MIGRATION-RU.md).
Do not overwrite old profiles, import server trust, read/export vault secrets,
or change channel markers. Synthetic schema checks do not certify Windows migration.

Personal Windows export (post-v0.2.0 main only) is a private copy of the
verified held assisted GPUI client. Never publish its ZIP, SDK or linked EXE.
Keep the five-entry allowlist, original notices, fresh output and readback
hashes. The portable marker selects adjacent preferences only in the personal
build. Credentials remain in the OS vault. Test through SETUP-VOICE-WINDOWS.cmd
and tools/voice-setup/test-voice-wizard.ps1 including the moved English profile.
This does not satisfy the separate native distribution or WAN acceptance gates.

SFU authorization (owner 2026-12-30 10:25 MSK): no room teardown for normal
participant leave. Use `crates/server/src/sfu_gateway.rs` with private loopback
LiveKit signaling and public Relayhush signaling gateway only. Every initial
and reconnect token must bind exact live membership, lease/session identity
and room; current original or refreshed token alone is insufficient. Persist
issued identities before granting and pending revocation across restart;
only exact confirmed RoomService participant removal clears it. Locally
stored voice/stream levels remain account-scoped despite changing session
suffixes. [Official LiveKit self-hosted grants](https://docs.livekit.io/frontends/reference/tokens-grants/),
[design and checks](docs/superpowers/plans/2026-12-30-sfu-revocation-gateway.md),
[operator topology](deploy/README.md). Real isolated three-peer proof and
independent privacy review remain prerequisites; never publish the failed old
frozen candidate. Exact 3ff514 isolated [privacy proof](https://github.com/paintdrip/relayhush/actions/runs/52706715448/job/163118801501).
Explicit rejoin must drain the bounded set of healthy pending identities, never
clear a failed readback or a different room. Preserve the historical text
provenance graph: native server default uses `sfu-gateway`; explicit native
`--no-default-features` adds `--features sfu-gateway`. The no-feature server
has no RTC proxy and cannot construct a LiveKit configuration. [Design and
new graph scope](docs/superpowers/plans/2026-12-30-sfu-revocation-gateway.md).
The exact final compiler is Windows Server2022/VS17; Server2025 may not have its default VCToolsVersion file. The ordinary Server2025 actual GPUI build remains enabled. The final link-report check accepts known MSVC help exit 1100 only for
`link /?`; verify actual two-object COFF report and x64 PE before SDK work.
[Official LINKREPROFULLPATHRSP](https://learn.microsoft.com/en-us/cpp/build/reference/link-repro-full-path-rsp?view=msvc-170).
The old frozen run 52702081165 failed before SDK build and must not be rerun.
The authorized first rights run [52787601432](https://github.com/paintdrip/relayhush/actions/runs/52787601432/job/163392221509)
likewise remains immutable and failed after the custom SDK/archive and desktop
link, before complete rights/runtime evidence. Cargo 1.101.0 uses
[the Cargo 1.100 build-dir v2 layout](https://blog.rust-lang.org/2026/03/13/call-for-testing-build-dir-layout-v2/):
keep exact `compiler-artifact` identity and the canonical fresh `x86_64-pc-windows-msvc/release/build/webrtc-sys/<unit-hash>/out` path, never guess a filename or accept another profile/package. Pin both target and intermediate build directory. The pinned uploader rejects `workspace/../` patterns; [ordinary real Windows reproduction](https://github.com/paintdrip/relayhush/actions/runs/52797160167/job/163425128867)
proved both failures and all three equivalent absolute path shapes with only inert text.
`scripts/final_artifact_root.py` is shared by the final builder, review and upload preflight; preserve exact filenames and one-day retention. [Recovery plan](docs/superpowers/plans/2026-12-30-final-path-recovery.md).
The [new rights evidence design](docs/superpowers/specs/2026-12-30-native-rights-review-design.md)
requires full normalized map/RSP facts and exact public original notices via
`scripts/rights_review_material.py`, followed by an independently attested real
toolchain rights record. It is not an export or approval endpoint. No new
reserved ref, binary/draft delivery or package release before explicit scope approval.
The [ordinary PR 11 rehearsal](https://github.com/paintdrip/relayhush/actions/runs/52939758845/job/163904403260)
passed stock Windows duplex Opus, changing decoded VP8, revocation, actual
link evidence and the full source/fixture manifest. For the next custom build
only the matching final, reference and review names with suffix `20261231-r4`
are accepted. First creation by the owner and attempt 1 only. Preparing this
source does not create any protected ref or certify transfer or release.
The failed media-native-rights-final-20261230-r3 contract is consumed. Its
independent media-native-rights-reference-20261230-r3 and media-native-rights-review-20261230-r3
record refs must never be auto-created by the builder. The previous `media-native-rights-final-20261230-r2` and its review lane names
remain consumed/reserved; never create/rerun them on the new source. The approved r2 run
[52809401417](https://github.com/paintdrip/relayhush/actions/runs/52809401417/job/163466958891)
is immutable and failed after the exact Cargo-path fix: the archive list uses
GN-qualified names, while the old bundle proof incorrectly searched basenames.
Actual factual JSON was successfully uploaded (no complete text/rights/installer).
Strictly bind exact GN object output and original+bundled COFF names/ordinals and
byte hashes using LLVM `pP`; no generic basename exception. All 2,966 archive rows
were previously redacted; the full independent projection must prove ordered
qualified COFF members against exact GN output bytes and explicit source/generated
inputs, with zero unresolved rows before review. Protect exact repeated GN and
native notice/source closure; [archive recovery plan](docs/superpowers/plans/2026-12-30-native-archive-object-recovery.md).
Its ordinary PR-only actual custom SDK diagnostic must never build a member package,
produce native artifacts, create review/frozen refs or assert approval. Its success also requires exactly the
four independently diagnosed historical G.722 reference deltas, exact r2
observed graph/license hashes and no unknown source/notice/closure blocker;
never clear those old-reference blockers in the final inventory. [Actual archive diagnostic](https://github.com/paintdrip/relayhush/actions/runs/52823988029/job/163516585196) proved all 2,966 qualified entries and
all four exact SDK/GN/Rust objects; independent GN reached 6,349 indexed sources.
The remaining red notice parser had historically hidden `libc++` (`+`), not a new
dependency. The exact old/current native notice reconstruction now proves both
known raw Windows hashes and only G.722 removal from official pinned sources.
Retain complete libc++ LICENSE.TXT, CREDITS.TXT and wrapper README.chromium,
classify actual use by GN/objects/MAP only. `python -B tools/native-notices/reproduce_native_notice_baseline.py --fetch-pinned-originals`
is a bounded source-only check, never candidate approval. The [immutable r3 run](https://github.com/paintdrip/relayhush/actions/runs/52843031726/job/163581231925)
proved actual full custom desktop/server PE and codec/linked-input screens but
failed contained Windows media pre-invocation (`Get-FileHash` cross-edition
PSModulePath) and oversized verified GN input before public projection. Keep
public JSON cap 16MiB; only independently sealed GN input max64MiB. Early
Windows PowerShell child restricted to its canonical system-only module path and exact system manifests
(after reset-only actual ordinary failure). Check effective command resolution
before hashing. Only Get-FileHash may resolve as the exact system Utility.psm1
function. The two compiler originals in `share/doc/rust` are part of rustc
itself. Preserve [both pinned sizes and hashes](scripts/rust_notices.py)
before SDK work and throughout collection and review. Reject partial or
duplicate compiler notice sets before copying any review text. Check the
third record, `rustc-version.txt`, against the raw `rustc_version.stdout`.
The [ordinary Windows run](https://github.com/paintdrip/relayhush/actions/runs/52934556521/job/163885358726)
confirmed both originals in the minimal toolchain. Check them again when
reopening the manifest. New native release-profile server and desktop builds
use `-C target-feature=+crt-static` with independent MAP and runtime member
evidence for both. Preserve the separate server build and PE import checks.
Do not install VC DLLs in the isolated lab. Preflight,
ordinary actual same held stock containment and full text projection are source
verification, never final media or rights approval. Preserve all exact r3 logs,
no rerun. [Recovery evidence and official references](docs/superpowers/plans/2026-12-30-native-archive-object-recovery.md). Actual ordinary projection
and independent shader reproduction precede a new exact authorization. The
ordinary minimal actual Rust/VS17 link must fully parse, classify and hash
all retained input rows in a separate inexpensive job before the stock SDK
matrix starts. It exposes only fixed official linker option names and safe
structure, not argument values or paths.
Retain the actual final Rust link's temporary files using
[`-C save-temps=yes`](https://doc.rust-lang.org/rustc/codegen-options/index.html#save-temps);
all ordered LINKREPROFULLPATHRSP inputs including generated COFFs must have
retained original byte hashes. Only a single quoted/bare canonical local drive
path (including exact extended-local-drive spelling), or the two actual
Rust/MSVC full-path-report forms `/NATVIS:<local .natvis file>` and
`/DEFAULTLIB:<local .lib>`, is permitted. Every row is separately typed,
kept in order and hashed. NatVis is PDB debugger metadata
([MSVC official option](https://learn.microsoft.com/en-us/cpp/build/reference/natvis-add-natvis-to-pdb?view=msvc-170));
DEFAULTLIB is a searched library and enters the same exact installed-library
and runtime-map attribution as ordinary library input
([MSVC official option](https://learn.microsoft.com/en-us/cpp/build/reference/defaultlib-specify-default-library?view=msvc-170)).
All other switches, relative names, UNC, device namespaces, unknown or
ambiguous roots and missing inputs are refused. The exact actual compiler
also emits [MSVC `/VERBOSE:LIB`](https://learn.microsoft.com/en-us/cpp/build/reference/verbose-print-progress-messages?view=msvc-170)
via the pinned Rust linker diagnostic lints in the final-bin Cargo JSON;
it is an additional complete searched-library observation, not an assertion
that all searches linked code. Preserve its exact original pin and every
ordered, retained and hashed search path separately from RSP. Every actual
runtime MAP member must bind a unique exact observed searched library
without conflicting RSP path and appear in the actual original archive's
[pinned llvm-ar member index](https://llvm.org/docs/CommandGuide/llvm-ar.html).
For duplicate member basenames within that same uniquely bound original
archive, preserve every exact candidate object SHA/size/ordinal; use the
[official COFF second linker member symbol directory](https://learn.microsoft.com/en-us/windows/win32/debug/pe-format#second-linker-member)
and actual MAP symbols to identify archive member offsets where possible,
distinguish byte-identical candidates, and explicitly retain any unresolved
distinct same-archive candidates. The independent rights reviewer must
cover all those actual candidate objects under applicable terms, not assume
their rights or claim unique linked identity. The complete ordered index
identity hashes, candidate bytes and symbol directory facts are rechecked
with the same original library hash for independent review. The
[actual tiny proof](https://github.com/paintdrip/relayhush/actions/runs/52739972740/job/163230447618)
and [complete actual ordinary Windows 2022 release-profile proof](https://github.com/paintdrip/relayhush/actions/runs/52751346118/job/163269399259)
establish the factual linkage relationship for the actual stock diagnostic
desktop/server: 3,913 and 1,348 ordered retained observations, zero missing
and exact original archive candidate identities. The latter is not the final
custom SDK or an independent rights approval. A private Xvfb workbench keeps
its actual X server alive across ordinary close/relaunch and waits for
xclip's actual content transfer before the fresh copy-back sentinel;
the [Linux fixture lifecycle](docs/GPUI-VERIFICATION.md#isolated-linux-desktop-fixture-lifecycle)
preserves every existing user-path assertion. No raw path or error body is exported.
The release GUI subsystem's no-device self-check uses an exact owned child
with both standard streams drained before checking its actual zero exit;
PowerShell pipeline completion does not prove a GUI process has exited.
The same held EXE hashes and independent FXC reproduction remain mandatory.


Windows member packaging must contain exact tracked
[Windows native setup and binary terms](docs/WINDOWS-NATIVE-PREVIEW.md).
The unchanged first-party MIT license and separate OSS terms are not replaced.
The single terms text in `crates/desktop/src/windows_binary_terms.txt`
travels with the exact crates-only source stage; guide and installer compare
the same text. Only a marked Windows stable portable binary prompts before
ordinary GPUI startup (Win32
[MessageBoxW](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-messageboxw),
No is the default); local exact text receipt persists only upon affirmative
agreement. Markerless developer builds and the MSI family already accepting
during setup do not prompt. Native MSI uses a first-party visible Agree &
Install choice and standard built-in
[LaunchConditions](https://learn.microsoft.com/en-us/windows/win32/msi/launchconditions-action)
in execute only, with a default-off secure public assent property. Silent
installation without explicit agreement fails; uninstall remains possible.
The ordinary hosted diagnostic compiles a separately identified inert MSI to
verify actual table/choice and refusal/accept/removal; no binary exported.
The real hosted GPUI test requires decline without a receipt, affirmative
ordinary startup and persisted next startup. The initial 3772f Windows 2025
receipt test found the owned classic dialog but UIA Text lacked its wording;
verify the full actual owned visible HWND text via documented
[WM_GETTEXT](https://learn.microsoft.com/en-us/windows/win32/winmsg/wm-gettext),
then use the exact visible native Yes/No HWND and caption with
[BM_CLICK](https://learn.microsoft.com/en-us/windows/win32/controls/bm-click)
(normal button event) after verifying foreground and owner PID. A cheap own native
MessageBoxW fixture proves this independently before each full build. Final same-byte package smoke
uses the actual `%APPDATA%/Relayhush/gpui-preferences-v1.json`, not legacy
egui app.ron. The dedicated portable user's APPDATA/LOCALAPPDATA must bind
the verified actual profile.
The installer terms source is part of independent exact review, not a
license guarantee. Installed VS edition/default compiler version and exact
local REDIST/OTHER-DIST list identity are collected with
[vswhere](https://github.com/microsoft/vswhere/wiki) and no private absolute
paths, product keys or raw proprietary agreement contents. The same-host
source/text projection reobserves that identity; the independent reviewer
applies official edition-specific terms to the actual exact SDK/MSVC sources
and every possible mapped archive object.

The owner expressly authorized **preparing** a restricted encrypted transfer
on 2026-12-30 12:17 MSK, conditional on clearance. The authorized
cloud-only dedicated recipient preparation and inert round-trip are complete;
only its public fingerprint is pinned in the source. This does not authorize
creating the new final ref, encrypting unreviewed packages or public release.
The [restricted age PQ contract](docs/superpowers/specs/2026-12-30-restricted-member-transfer.md)
uses the exact owner-authorized single recipient SHA pre-bound in the immutable source, current source/run, verified
runtime/rights/stage, real local MSI/portable smoke and exact original/encoded
hashes. The only post-approval artifact is two specific age v1.4.0 ciphertexts
and hash/size manifest, one-day retention. Private identity remains only on
the authorized Dot cloud. Actual independent physical acceptance still
precedes any public release.




Fresh Windows-contained transport requires the original push/attempt=1 scope. A missing Docker named pipe may start only the existing local hosted Windows `docker` service, with a bounded wait and exact default local context; do not install a daemon, restart a wrong engine, change a runner guard, or bypass containment. [Observed infrastructure failure and procedure](docs/WINDOWS-CONTAINED-TRANSPORT.md#fresh-hosted-windows-service-availability).

Speech fixture Listen edges: the six owned virtual readers must be ready while the member is still deaf, before the actual Listen click. Never wait after Listen, drop a failed phrase, or replace it with a later room. Preserve the original speech/source/silence/gain gates and every-third evidence; require the independent same-window observation in the covered room. [Evidence explaining the cold reader defect](docs/GPUI-GROUP-VOICE-DIAGNOSIS.md#exact-e6f7bd9-headset-media-and-real-measurement-timing).

Owner decision 2026-12-30: headset-first v0.2.0, no echo cancellation or automatic gain (explicit follow-up 09:46 MSK), fixed system mic level and NS on. No automatic capture, no AEC/AGC toggle, no external upstream issue. Both real ADM paths apply only echo_canceller.enabled=false and both gain controllers disabled on the actual stock APM worker and verify the live pinned factory state before recording, before enabling the mic and after activation; do not mistake the hardware preference API for a software APM toggle. Stock unstaged SDK remains developer-only and must not claim the headset profile. [Implementation and gate plan](docs/superpowers/plans/2026-12-30-headset-voice.md). Keep the original three-party/speech/level/isolation criteria and previous failures, rebuild the independent source projection and retain all upstream notices.

Keep Windows private transport proof portable across both PowerShell JSON readers: a valid fraction may be a CLR Decimal or Double, never a numeric string. [Reproduction and unchanged strict bounds](docs/WINDOWS-CONTAINED-TRANSPORT.md#host-json-reader-a-measured-fraction-is-still-a-number). The [ff77923 member check](docs/GPUI-GROUP-VOICE-DIAGNOSIS.md#exact-member-ff77923) still fails the original group thresholds.

For externally supplied PCM use `crates/media/src/fixed_pcm.rs` only: 48 kHz/10 ms, one or two channels, no SDK queue. The desktop moves `next_with_deadline()`’s existing allocation, absolute 100 ms enqueue limit and exact source status into the native call. Never restart the frame-age budget at dequeue. The selected-process publisher must bound its one native submission without blocking the call controls and retire only the matching consent generation; user-initiated Stop/Deafen are not narrowed. [Native contract, official SDK sources and test commands](crates/media/README.md#process-scoped-application-audio-transport). Keep the [paired Windows and Linux resource receipts](docs/benchmarks/GPUI-NATIVE-WAKE-RU.md) distinct from physical tests or installer size.

Normal GPUI worker completions use the capacity-one `service_ui::ServiceUi::Native` notification and are consumed by the window's existing actor. Never allocate or run an invisible egui frame to rearm them. Store exactly one renderer image per authorized avatar; the historical fallback keeps its own texture. [Implementation, local commands and scope](docs/GPUI-WORKBENCH.md#service-wakes-and-private-images). Python checks must explicitly decode repository source as UTF-8, including on Windows hosts whose active code page cannot represent the Russian labels.

For the ordinary two-member SFU gate keep exactly the original two-second samples, consent expectations and A/B checking order. Report fixed-band aggregates only on failure, never a new capture or substituted verdict. [Procedure and evidence](docs/GPUI-GROUP-VOICE-DIAGNOSIS.md#the-original-two-member-sfu-window-and-three-independent-group-rooms).

For the latest [ordinary group and direct call evidence](docs/GPUI-GROUP-VOICE-DIAGNOSIS.md#exact-ordinary-call-failure-and-native-device-evidence), preserve both original receive/audio and consent gates. A sender’s OS spectral band is not the native echo reference. Use the SHA-pinned auxiliary synthetic-only diagnostic for comparisons, never link its observers in a member package. The [Russian member report](docs/V020-USER-REPORT-RU.md) leads with what can actually be downloaded and compares memory only under the stated method.

The GPUI signed-out allowlist is in `gpui_shell/pane.rs`: expose Settings, Updates and static Voice and audio preferences, never member rosters, device enumeration or capture. Audio Back/Esc returns to Settings. Both call protocols derive the opt-in game HUD from the same **confirmed** mute/deafen receipt and keep both sharing states behind hide-while-sharing. [Controls, native check and limits](docs/GLOBAL-HOTKEYS.md#game-hud-and-local-preferences).

Group invitations are validated by the authenticated worker and held only in memory for their exact owner group and server. In GPUI, Copy writes one explicit string. Windows uses a foreground-owner Unicode write receipt: only after Windows accepts the allocation does Invite replace Copy. A clipboard held by another process must keep that same in-memory invite and announce an accessible retry, without reading the clipboard or issuing a replacement. On unit-return clipboard backends never turn a dispatch into confirmed success. Retain the same group-scoped invite, leave the header open for the next explicit issuance and offer the separate accessible Copy again action without reading the selection. The no-call audio guidance and member feedback have an explicit, stable AccessKit name. Keep the two-friend cases in `scripts/smoke_gpui_window.py` and the PID-verified `scripts/smoke_gpui_windows.ps1`: two private clipboard receipts, two distinct group joins and two rejected replays without changing conversations. [Member flow and reproduction](docs/INVITATIONS.md).

Main CI member call, member appearance and avatar UI requirements are the
actual GPUI entry, not the explicitly historical no-default egui fixture.
Keep independent Windows/server avatar API and notice checks. The old
native/avatar OCR and text appearance workflows remain on their historical
explicit workflows; log their failures honestly. Main push uploads no
new binary or GPUI raster.
[Avatar behavior and correction](docs/PRIVATE-AVATARS.md).

The selected GPUI voice channel has its own state (text-only, available,
other active call, connecting, exact connected room), not the text chat
empty-state. The live roster uses current received participant identities;
mixer controls stay on their existing separately authorized pane. The ordinary
two-member fixture checks both actual connected-room headings after known
duplex and captures only the owned participant pane with the synthetic remote
account. A contradictory old raster must not be used in README.
[Real screenshot provenance](docs/gpui-screens/README.md).

v0.2.0 is a **source-only** GitHub release. The asset `relayhush-0.2.0-source.zip` uses `git archive` with prefix `relayhush-0.2.0/` and must pass `scripts/release_archive_guard.py source`. Keep the stock SDK, build outputs, credentials and review material out. The published tag cannot authorize MSI, portable or EXE delivery. Preserve the separate native rights, installer and physical checks.

The Windows wizard builds `gpui-shell,voice-vp8-only` by default. Keep the checked files held through launch. Test first launch and the explicit VerifyExisting action with download consent off. Both must open the real invitation fields and exit zero after a native close. `-WindowsNativeRenderer` remains a separate legacy target. [Source helper contract and tests](tools/voice-setup/README.md).

For real UI coverage, `scripts/run_isolated_native_gui_voice.sh` selects fixed SFU, DM relay or friend-avatar scenarios in newly isolated namespaces. The latter uses exact member-window ownership and synthetic image colors, not uploaded personal photos or screenshot artifacts. Never weaken a socket/OS/consent gate to make a fixture green. [Native acceptance evidence](docs/GPUI-VERIFICATION.md).

`relayhush-desktop` defaults to GPUI even with no feature flags, and `--features voice` adds the existing native media workers. Legacy shell/screenshots and the historical text distribution must opt out with `--no-default-features`; do not change their reviewed dependency scopes. [Cargo feature defaults](https://doc.rust-lang.org/cargo/reference/features.html#the-default-feature).

Native Rust desktop communications for private gaming groups. Windows 11 x64 is the target; Linux is experimental. Do not equate compilation or simulation with physical media verification.

Selected-window capture must refuse if Windows cannot exclude secondary windows; never silently fall back to a monitor. CI separates the pre-26100 refusal from the 26100+ real-preview-and-source-close test. See the [OS capability and device verification notes](docs/GPUI-WORKBENCH.md).

Ordinary Windows CI rehearses only the 13-minute, clean source-input child used by the gated final candidate; never create the protected ref or run its SDK/PE builder as a substitute. Its original and prepared observation must be the same ones consumed by the ordinary compiler comparison. [Source versus binary evidence](docs/GPUI-WINDOWS-SOURCE-AUDIT.md#actual-windows-compiler-material-and-the-bounded-source-entry).

Final preflight must resolve the G.722 patch and D3D11 shader checker from the exact frozen Git checkout, never the deliberately tool-free staged Cargo tree. Re-read all 16 named generated shader objects against the original held PE after UI testing; keep debug uniqueness and require independently reconstructed exact release hashes and same-stage equivalence groups. The final compiled desktop must strictly require GPUI + all media safety features, and the normal UI must deliver the Unicode clipboard string to the server. [Boundaries and routes](docs/GPUI-WINDOWS-SOURCE-AUDIT.md).

For the native desktop acceptance, require the ordinary, signed-in, digest-matched GPUI's two actual shortcut edits and persistence plus both honest marker-based update families and the unmarked RU/EN no-helper state. Do not fetch an update or call this in-game support. Ordinary adjacent debug files and the protected desktop/server's exact separate release Cargo directories are both checked; never an arbitrary third directory. [Windows acceptance limits](docs/GPUI-VERIFICATION.md#same-byte-member-controls).

The private final candidate uses `scripts/final_gpui_contract.py` and the normal Windows GPUI UI on the exact held desktop/server digests. The legacy egui/DX12 witness is historical only. An older Windows refusal cannot stand for positive same-byte 24H2/headset/WAN release acceptance.

The signed-in avatar strip and the compact Settings fallback both open `gpui_shell/surface/profile.rs`; uploads still use the existing avatar service. For native social controls, address the account-specific accessible action in the contacts list, not a bare display name that can also exist in the channel navigation. Keep [the native voice/mix verification log](docs/GPUI-VERIFICATION.md) honest about both simultaneous receiver failures and positive role-crossover runs. The private speech-shaped witness uses two offline invented phrases only after both normal clients explicitly opened their owned test inputs; never substitute it for the original failed interval or a physical user check.

For comparable Windows application footprint use the [paired, aggregate-only protocol](docs/benchmarks/WINDOWS-PAIRED-MEMBER-RU.md). A signed-in hosted sample validates the sampler, not physical gameplay or a Discord comparison.

For the private supplemental speech observer retain 12 seconds, not 15, with the original 30,000-fragment and 4–8-second acquisition limits. Never merge timestamps, stretch/crop a sentence, or turn a missing exact window into silence. [Controlled results](docs/GPUI-GROUP-VOICE-DIAGNOSIS.md#two-source-policies-and-a-smaller-lossless-observer).

Run all three group-speech entry modes against an already-owned private endpoint directory before launching hosted clients. Every mode must refuse that directory before spawning a process. A failure before the third endpoint starts is not evidence about audio.

For simultaneous 19-turn speech verification, run `scripts/run_isolated_gpui_mix.sh speech-covered` in the same documented, no-uplink fixture as `speech`. The supplemental room runs six strictly owned passive monitors and the unchanged original cold acquisition, scores both, and checks silence from the first observed sample. Never crop all endpoints to a late, muted reader or treat an unobserved interval as silence. [Coverage, actual results and DSP boundaries](docs/GPUI-GROUP-VOICE-DIAGNOSIS.md#same-call-microphone-processing-and-whole-speech-windows).

The calibrated `speech-continuous` room supplements, never replaces, the original `tones` and cold `speech` rooms. Six owned synthetic pipes must be delivering before Listen; never add a post-click wait, auto-open a mic, retry a failed turn, or export PCM. [Protocol and calibration](docs/GPUI-GROUP-VOICE-DIAGNOSIS.md#independent-calibrated-first-utterance-acquisition-on-the-ordinary-branch).

A numeric success followed by teardown failure is not a successful run. Only ignore `EPIPE` flushing the stdin of a deliberately reaped private fixture player after its writer finished; keep all original failures and every other OS error. The Windows pipe control can give EINVAL instead of EPIPE: assert its propagation, never broaden the Linux exemption. [Source vs receiver evidence](docs/GPUI-GROUP-VOICE-DIAGNOSIS.md#first-overlapping-receiver-result-the-separate-carrier-and-speech-outcomes-still-disagree).

The separate three-member speech-only scenario starts fresh, without continuous tones. Each actual client has an independently owned X display, Pulse instance and normal app entry. It checks all listeners and fails on a loud wrong utterance, unchanged local gain, any quiet-path violation or missing explicit mic reactivation. Neither synthetic scenario replaces the other.

Shortcut recording owns a distinct native key context and persistent per-row focus: Esc cancels the recording, and a recordable Ctrl+W must not close the app. The ordinary Windows GPUI smoke checks shortcut rebinding and restart via app-owned controls, separately from [out-of-focus native polling](docs/GLOBAL-HOTKEYS.md). Never synthesize keys without verifying the actual foreground HWND/PID.

A local mixer edit may change only the relevant audio lane; do not renew an already wanted, attached SFU subscription, and never touch video through a volume adjustment. Keep native retry on a failed application and the unconditional fail-closed paths for mute, deafen, stop and revocation. [Controlled results and exact same-recording diagnostics](docs/GPUI-GROUP-VOICE-DIAGNOSIS.md).

Use the single-flight `VoiceSession::poll_media_health()` path in a media control/frame loop. Raw RTC reports never cross its result queue; compare exact source epochs, two-second age and counter-history revision, and abort outstanding work at disconnect. Never reintroduce a wait for telemetry ahead of microphone or screen commands.

Keep local faders mounted on pending receipts, with epoch-/member-/lane-specific IDs. Check the real native range action and retained slider focus just as strictly as the received gain; [member workbench](docs/GPUI-WORKBENCH.md). Never address a participant by a bare display name in a native control test.

Private audio files from distinct virtual sinks have independent start times. Retain the original sample, record monotonic delivery landmarks when diagnosing it, and never infer physical latency. For normalized Windows CPU count logical processors on the host/VM, not the PowerShell process allowance.

The native update corner uses `UpdateUi::corner_label`; `member_update_view.rs` builds the read-only, localized panel model. Use typed `DownloadChoice::Integrity` for the ordinary package button. Only a separate, disclosed click may request the pinned temporary publisher helper. Markerless builds have no update controls. Test both true installed family markers and the unsupported build without triggering a check in [the ordinary Windows smoke](scripts/smoke_gpui_windows.ps1). [Update UI](docs/UPDATER-UI.md).

On an explicit SFU hearing resume, only a not-yet-attached, already-allowed unmuted microphone at full local gain may re-arm forwarding early. Keep attenuated/stream lanes behind their original gain/consent checks; a new stop revokes the exact resume epoch. The dock's localized pending attachment state is read-only, scoped to this resume and cleared on native events or local mute. [Exact SDK semantics and verification](docs/GPUI-GROUP-VOICE-DIAGNOSIS.md).

Keep the independent prepared GPUI source model separate from native observations: the Linux query-only adapter can never compile. Require the genuine Windows source inventory to match the *entire* feature/notice/source graph, not its package count. The modeling file remains explicitly ineligible for final release review. [Model and actual-gate reproduction](docs/GPUI-WINDOWS-SOURCE-AUDIT.md#full-three-root-source-notice-comparison-on-the-prepared-renderer).

For the prepared renderer run `tools/native-notices/gpui_prepared_inventory.py` *before building* on a clean checked-out source and fresh external stage. It runs both full native Cargo source inventories, keeps renderer originals and modified provenance, and compares all other package rows exactly. The regular reserved release consumer cannot accept that diagnostic or its old two-crate baseline as expanded final proof. [Complete scopes and host results](docs/GPUI-WINDOWS-SOURCE-AUDIT.md#full-three-root-source-notice-comparison-on-the-prepared-renderer).

The native notice collector must re-read every actual registry archive before retaining renderer author texts. `gpui_upstream_material.py` matches eight exact immutable upstream sources (13 package-specific entries); stock `seahash` remains an explicit missing original, never a locally invented license. The separate renderer stage omits it; its source proof is not final PE clearance. Use explicit UTF-8 for multilingual source and smoke test inputs on Windows. [Source provenance and reproduction](docs/GPUI-WINDOWS-SOURCE-AUDIT.md).

## Layout
- `crates/core`: UI-independent room, call, privacy and quality state.
- `crates/server`: authoritative authenticated signaling, invite-only spaces and persisted chat.
- `crates/desktop`: shared authenticated member session and native desktop; `src/gpui_shell` is the developing GPUI workbench; the previously released GUI is egui. [GPUI entry points, test commands, audit boundaries](docs/GPUI-WORKBENCH.md).
- `crates/media`: WebRTC integration and platform capture/audio.
- `crates/updater`: official GitHub channel selection and explicit verified staging for matching Windows x64 MSI/portable clients and historical text ZIPs; no automatic installation or launch of the downloaded app.
- `deploy`: self-host instructions, local and production constraints.
- `docs`: design decisions, acceptance matrix, limits, measurements.

- `scripts/prepare_gpui_member_sources.py` prepares an **ephemeral Windows renderer diagnostic only**. Keep the two original gain archives and source pins. Before compiling, independently check both the preserved two-crate baseline and all renderer/source bytes with `tools/native-notices/gpui_member_stage_review.py`. Never pass its superseded intermediate schema-1 stage proof to the release audit. Test by real Unicode clipboard roundtrip in the owned member editor plus an independent exact server receipt; [source delta, compatibility boundary and outstanding byte audit](docs/GPUI-WINDOWS-SOURCE-AUDIT.md).
- For GPUI changes, check [Windows source audit and exact reproduction](docs/GPUI-WINDOWS-SOURCE-AUDIT.md), `scripts/test_gpui_source_notices.py` and both the ordinary Windows/X11 GUI fixture and the isolated two-client audio fixture. Source evidence, virtual media and physical acceptance are distinct.

- Carry forward the [GPUI evidence ledger](docs/GPUI-VERIFICATION.md). Real HWND/open/close, painted pixels, authenticated chat, received PCM/video, approved executable licensing, and independent physical review are separate requirements. Match the Windows desktop CRT to the upstream native SDK; never suppress MSVC RuntimeLibrary mismatches. The synthetic video check samples only two 7×7 marker regions inside each private receiver frame. A Windows member PE also must contain the same 16 complete D3D11 renderer objects in readonly mapped data: use `scripts/gpui_embedded_shaders.py`, retaining only hashes, never distributing the objects. Compare physical DPI through X11 at 100/125/150%, not an image resize; keep normal preferences scrollable with complete accessible names.

## Continuing the 2026-12 native media work

- One-link member onboarding: `crates/desktop/src/invite_link.rs` (origin-bound, fragment only) and `crates/server/src/invite.html` (no scripts/assets); [flow and tests](docs/INVITATIONS.md). Never forward a recovery bearer to an invite-provided host or start mic/screen on joining.

- Windows source ZIP: root `SETUP-VOICE-WINDOWS.cmd` compiles the small first-party [Windows Forms](https://learn.microsoft.com/dotnet/desktop/winforms/overview/) wizard locally. Only the exact launcher and `tools/voice-setup/Wizard.cs` are exception-listed as human-readable source. The UI wraps Check/explicit Build/Verify, never auto-installs, elevates, changes policy or opens devices. The hosted `media-assisted-build` job drives the real UIAutomation buttons from the unpacked ZIP and independently re-verifies the EXE.
- Windows first-call entry point, prerequisites, source-only build, private signaling and operating limits: [`tools/voice-setup`](tools/voice-setup/README.md) and [Russian first-call guide](tools/voice-setup/FIRST-CALL.md). Keep exact Rust/tool, SDK and license pins; build opt-in; do not attach the linked stock SDK or binaries to releases. [Upstream Rust SDK](https://github.com/livekit/rust-sdks), [LiveKit self-hosting](https://docs.livekit.io/transport/self-hosting/).
- Native workshop alignment: `DESIGN.md`, `layout.rs`, `icons.rs`, a fixed 44-point top bar, 34-point navigation rows and an anchored split settings view. Use its bounded top-down content UI: egui ScrollArea inherits its parent layout. [Source, real native screenshot sizes and inspection](docs/screenshots/GRUVBOX-POLISH-V2.md). Control tests must use an owned window, exact visible fields and ordered Account / Voice / Screen rail, never a mouse fallback into another pane.
- Original small outline icons and pending-only animations: `crates/desktop/src/icons.rs`, `motion.rs`, preserved keyboard labels/tooltips, 120ms transitions, reduced-motion stored in UI preferences. [Source/design and acceptance](docs/OUTLINE-UI.md).
- Private profile avatars: `crates/server/src/avatar.rs` (ACL, bounded PNG normalization and SQLite BLOB), `crates/desktop/src/avatar_ui.rs` (session-scoped workers and in-memory TTL cache). [API, limits and checks](docs/PRIVATE-AVATARS.md); use pinned PNG-only decoder, no public image URLs or raw paths.
- `crates/desktop/src/layout.rs` owns logical-point navigation breakpoints; `main.rs` and `theme.rs` own native panels, accessible names and styling. [UI design and checks](docs/desktop-ux-design.md), [eframe/egui docs](https://docs.rs/eframe/0.31.1/eframe/).
- Media evidence is per path: [two distinct SFU client processes](docs/TWO-PEER-MEDIA-LAB.md), [actual control-issued grants consumed end-to-end](docs/AUTHORIZED-TWO-PEER-MEDIA-LAB.md), [three distinctly networked group members](docs/THREE-PEER-MEDIA-LAB.md), [actual Windows capture](tools/windows-capture-lab/README.md), and separately the [fixed Windows build-tool probe](https://github.com/paintdrip/relayhush/actions/runs/52242456462). Never present virtual devices, generated screen content, physical device, real network path or source license audit as interchangeable. `voice-vp8-only` configures software VP8; it is **not** by itself evidence that a linked native SDK excludes FFmpeg.

- Personal-call senders use one negotiated mid=0 SendRecv transceiver. Only the offerer pre-creates it; the answering side attaches a disabled device-backed track to the offered transceiver with ADM recording still disabled, then explicitly reuses it on authorized unmute. The offered transceiver retains one stable sender. Track set_enabled returns whether state changed, so verify enabled() as the actual postcondition. Never call `set_track(None)` on this pinned binding. Unmute still requires an authorized epoch, and changing the output cannot open the mic. See [W3C addTrack](https://www.w3.org/TR/webrtc/#dom-rtcpeerconnection-addtrack), [pinned SDK Rust sender](https://github.com/livekit/rust-sdks/blob/ae1248c55a7c42d5f0abc403f87a3b35e1ef3bb6/libwebrtc/src/native/rtp_sender.rs) and [C++ sender](https://github.com/livekit/rust-sdks/blob/ae1248c55a7c42d5f0abc403f87a3b35e1ef3bb6/webrtc-sys/src/rtp_sender.cpp). The release gate exercises production personal calls through private coturn; hearing the offerer only is a failure, even if both show Connected.

- Personal-call deafen must revoke native capture **and** incoming playback independently of the serialized signaling worker. Scope the ADM/peer lock to the current session serial and consent epoch; releasing the latch must never re-enable a microphone. [Live delayed-response evidence and SDK sources](docs/DM-PRIORITY-DEAFEN.md).
- Native release SDK inspection requires independent full GN wildcard enumeration rooted at //:default checked against the exact text target set. Two exact G.722 RTP static metadata strings are not a codec implementation: require source pins, named objects and read-only data, byte-for-byte linkage and actual negotiation rejection. [Procedure and limits](tools/native-sdk/README.md).
- Managed DM relay: `crates/server/src/relay.rs`, `RELAYHUSH_TURN_URL` + server-only secret, `crates/media/src/direct_worker.rs` lease-bound grant. [Operator setup](deploy/README.md#managed-personal-call-relay-administrator-only). The normal-client DM lab must run without member TURN settings or shared secret in peer environments.

- Optional remembered Windows sign-in: `crates/platform/src/credentials.rs` and `crates/desktop/src/session_store.rs`; only the last consented canonical origin goes to eframe preferences. Never auto-send on paste/startup, and never send a recovery token to a link-supplied new origin. [Behavior and evidence](docs/REMEMBERED-CREDENTIAL.md).

- Exact Windows consumer transport: [no-uplink procedure and approved full-image fingerprint](docs/WINDOWS-CONTAINED-TRANSPORT.md), [pinned LiveKit upstream](https://github.com/livekit/livekit/releases/tag/v1.14.1), [Microsoft container images](https://learn.microsoft.com/virtualization/windowscontainers/manage-containers/container-base-images). Only the explicit isolated mode uses device-free fixtures; the ordinary GUI always constructs platform audio. The private final runtime gate verifies the very same held desktop/server PE hashes, explicit native codec packet/decoded output/revocation evidence, independent GUI and auth checks. A historical green run cannot substitute for final bytes.

## Commands
`cargo fmt --all -- --check`; `cargo test --workspace --locked`; `cargo clippy --workspace --all-targets --locked -- -D warnings`; `cargo build --workspace --release --locked` (as crates become members). See README for the actual implemented commands and feature flags. Commit lockfile; no hardcoded production secrets.

## Required process
Read this file and docs before changes. Work test-first; reproduce failures, verify full suite; update this file, README and acceptance matrix with evidence. No game injection, hooks, game memory access, automatic capture widening, silent downgrade, or unverified E2EE claims. No separate paid services or publishing without authorization. Native device tests are explicit gates.

## Primary technical sources
- https://docs.rs/eframe/0.31.1/eframe/
- https://docs.rs/axum/latest/axum/
- https://github.com/livekit/rust-sdks
- https://github.com/livekit/rust-sdks/blob/3e9c6ef/libwebrtc/src/peer_connection_factory.rs
- https://docs.livekit.io/transport/media/pre-encoded/
- https://docs.livekit.io/transport/encryption/
- https://learn.microsoft.com/en-us/windows/apps/develop/media-authoring-processing/screen-capture
- https://learn.microsoft.com/en-us/samples/microsoft/windows-classic-samples/applicationloopbackaudio-sample/
- https://datatracker.ietf.org/doc/html/rfc8445
- https://datatracker.ietf.org/doc/html/rfc8656
- https://datatracker.ietf.org/doc/html/rfc8828

## Implemented alpha build commands
- Local text: `cargo run -p relayhush-server --locked`, `cargo run -p relayhush-desktop --locked`.
- Native media: `cargo test --workspace --all-features --locked`, `cargo clippy --workspace --all-targets --all-features --locked -- -D warnings`; `cargo build -p relayhush-desktop --features voice --release --locked`. See `crates/media/README.md` for exact Linux Clang/GLib requirements and SFU lab. Windows MSVC uses upstream static CRT build flag.
- Windows platform module: `crates/platform`; local no-network smoke `cargo run -p relayhush-platform --example local_capture_smoke --locked`. No actual device tests claimed.
- `deploy/README.md`: isolated deployment; no public service readiness. `docs/ACCEPTANCE.md` lists remaining gates. CI diagnostic preview only (no stable or signed release).
- Media workers hold gates independent of render thread; /call/heartbeat, /leave, /signal are lease-bound, direct consent is route-epoch scoped. Do not regress stale peer/lease or render stale frames on stop.

## Expanded alpha stage
- `crates/appaudio`: explicit Windows WASAPI process-tree loopback, bounded fresh 48k stereo PCM. Process choice never inferred from window or fallback. Revoke source and app-audio permit before stop; no protected/full-desktop capture.
- `crates/platform/src/encoder_probe.rs`: hardware-only MF capability/type negotiation, not encoded frame producer. No hardware success claims. `examples/hardware_probe.rs`, `crates/appaudio/examples/local_audio_smoke.rs` are device lab commands, not physical proofs.
- `crates/media/src/quality.rs` / `health.rs`: optional real SDK RTC stats and profile recommendations. Only republish same active user-authorized feed; revoke feed independent of command queue on stop, no auto widen. Account/channel/friend relation ACL in server. DMs peer-only until SFU eviction.
- `crates/desktop`: non-secret persisted preferences via eframe; independent hotkey polling only configured keys. Any PTT mode toggle forces mute. Never persist bearer/TURN credentials or raw media in preferences/files. A Windows user may explicitly opt into user-scoped OS Credential Manager for the login bearer only. Hidden preview continues only while explicit remote feed valid. Active voice-room/destination label independent of current chat channel.
- Official platform process audio: https://learn.microsoft.com/en-us/samples/microsoft/windows-classic-samples/applicationloopbackaudio-sample/ ; MFT: https://learn.microsoft.com/en-us/windows/win32/api/mfapi/nf-mfapi-mftenumex ; https://learn.microsoft.com/en-us/windows/win32/medfound/asynchronous-mfts ; SDK backend preference: https://docs.rs/libwebrtc/0.5.2/libwebrtc/rtp_sender/enum.VideoEncoderBackend.html .

## GitHub and binary distribution

The private candidate's normal entry is `scripts/final_native_candidate.py` → `prepare_gpui_candidate_sources.py prepare-and-check-native`; it repeatedly verifies schema 2 with both original intermediate records and the full Windows graph. The separate ordinary Windows job checks the real compiler identities and every retained Cargo notice, and leaves all binaries on the ephemeral runner. Never replace the reserved exact-SHA approval, independent rights/privacy obligations, or physical acceptance with this source check. [Current route, evidence and reproduction](docs/GPUI-WINDOWS-SOURCE-AUDIT.md#current-source-entry-point). Keep ordinary compiler targets outside the sealed sources; no intermediate or source-only proof authorizes a binary.

- `crates/relayhush-enum-compat` is the documented first-party MIT procedural macro used by the pinned LiveKit data packages. Verify `[patch.crates-io]`, no registry `from_variants{,_impl}` in actual resolved native target, and upstream-required conversions. [Rationale/verification](crates/relayhush-enum-compat/README.md).

- Future standalone installer/input is fail-closed in `tools/native-notices/`: derive exact target inventory and independently compare actual candidate archive/map/PE/imports/raw upstream legal files; do not approve your own binary by writing a lock. [Native candidate gate and blocked scope](docs/NATIVE-PRIVATE-CANDIDATE-GATE.md). No stock or candidate SDK binaries are embedded here.
- Public native voice SDK binaries are blocked pending pinned WebRTC/FFmpeg LGPL redistribution compliance and complete notices. CI may compile/test native media on hosted Windows/Linux but must not publish linked SDK artifacts. See `docs/THIRD_PARTY.md`. A narrow separately audited text-only alpha may be distributable; never imply it supports voice. Source prerelease is not stable.
- README screenshots in `docs/screenshots/` are actual Linux desktop captures; keep their provenance and checksums current if the UI changes. No credentials or real-user data in demos. Original project mark: `docs/assets/relayhush-mark.svg`.
- CI syntax and release references: https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax ; https://cli.github.com/manual/gh_release_create .

- Text-only distribution scripts: `scripts/build_and_verify_text_pe.ps1`, `scripts/smoke_text_package.py`, `scripts/verify_pe_imports.py`, `scripts/collect_notices.py`, unit tests `python -m unittest discover -s scripts -p "test_*.py"`. Exact Windows review graph and upstream notice hashes are pinned; fail closed on mismatches. Official text package enables only `relayhush-desktop/portable-provenance` and uses `scripts/collect_portable_provenance_notices.py` (unchanged pinned base plus snap 1.1.1). Shared `scripts/verify_final_text_release.sh` independently derives that scope on Linux, not from the Windows artifact output. See [exact optional scope and runtime verifier](docs/PORTABLE-PUBLISHER-VERIFIER.md). Only text preview and source ZIP may be published after all CI checks. The release job creates a prerelease and re-downloads SHA256 assets; it never replaces an existing version.

- Independent actual compressed media lab: `docs/SFU-LOOPBACK-LAB.md` and `SFU compressed loopback lab` workflow on `rtc-network-lab`; actual isolated same-host synthetic media and codec stats only if job succeeds. No native binary uploads, no credentials or private device activity, no WAN or physical proof.

- Actual same-host synthetic SFU Opus transport passed 2026-12-25 on [hosted isolated TEST-NET run 51823143265](https://github.com/paintdrip/relayhush/actions/runs/51823143265), distinct JWT auth + wrong signature rejected, two decoded spectra and correlated RTP stats, no raw logs. Preserve this distinction from all outstanding physical and WAN gates.

- Published alpha tag/assets are immutable by workflow policy; release verification recorded in `docs/RELEASE-RECORD.md`. Do not replace v0.1.0-alpha.1 or republish the same tag. New release requires an explicit new version, criteria and authorization.

Keep staged file/handle ownership unique and off the updater result queue’s inline storage; canceled/stale results still clean up only their own files. A staged checksum is not publisher verification. The ordinary GPUI can offer a separately disclosed check of that *same* owned file (no second package download), using the single core flavor predicate also used by the Windows verifier. Never instruct a member to run an integrity-only MSI; the approved helper still has to verify both subjects and the exact trusted build identity. [Stable update path and fixture limits](docs/UPDATER-UI.md#checking-an-already-downloaded-member-file).

## Alpha.2 usability/update boundaries
- Native `crates/desktop/src/theme.rs`, `i18n.rs`, `update_ui.rs`: readable native workspace, persisted RU/EN and startup-update choice, localized platform HUD. Keep active RTC destination and stop/mute controls visible independently of chat selection. Do not lose captured-source consent or stale-event guards in styling work. Dynamic server messages and identifiers are not translated by pretending they are UI labels.
- Updater only contacts official `paintdrip/relayhush` GitHub API/release CDN over HTTPS; semver prerelease, correct x64 build flavor, bounded metadata and ZIP with asset-digest + manifest + actual SHA-256. Only download on explicit user action; no automatic installation. The official text-preview packaging path compiles the separate `portable-provenance` feature; only the separate disclosed button may fetch and run the pinned temporary official GitHub helper, never startup or ordinary download. No helper distribution, app launch, apply or rollback. Never treat SHA as publisher authentication. No credentials in preferences or update logs.
- Run updater deterministic fixtures (`cargo test -p relayhush-updater --locked`) and workspace default/native checks; Windows package gate must verify newly pinned exact graph and notices. [Updater core](crates/updater/README.md), [UI](docs/UPDATER-UI.md), [GitHub releases API](https://docs.github.com/en/rest/releases/releases), [asset digest](https://docs.github.com/en/rest/releases/assets), [Windows safe filenames](https://learn.microsoft.com/en-us/windows/win32/fileio/naming-a-file), [SemVer](https://semver.org/), [egui 0.31.1](https://docs.rs/egui/0.31.1/egui/), [Serde defaults](https://serde.rs/attr-default.html).
- Historical alpha.3 targeted source-built native media plus a distinct text-only archive and was never published. The current numbered v0.2.0 target requires an installable native member client without toolchains. See the [Russian status/entry report](docs/V020-USER-REPORT-RU.md), [physical acceptance procedure](docs/WINDOWS-WAN-ACCEPTANCE-RU.md) and [release plan](docs/superpowers/plans/2026-12-28-v020-release.md). Older tags/assets stay immutable. Never redistribute stock-linked native binaries or substitute a fixture for the actual reviewed and tested package.

- Release provenance: the pinned official GitHub `actions/attest` keyless action signs the exact versioned source and text-only archives and checksum list only in the main publish job. `scripts/verify_release_provenance.sh` enforces official cryptographic verification, exact workflow/ref/source and signer commit, issuer, immutable repository/owner IDs, trigger and verified transparency timestamp. Do not equate this hosted check with a client-side verification result. The separate optional runtime verifier has its own reusable historical public fixture and exact independent derived notice audit; one-click safe installation remains explicitly gated. See [provenance](docs/UPDATE-PROVENANCE.md) and [official GitHub verifier](https://cli.github.com/manual/gh_attestation_verify).

- Isolated alpha.2 updater live lab branch: `alpha2-updater-live-lab` only, Windows standard runner, read-only public release data, no artifacts/publish or downloaded EXE execution. See `docs/UPDATER-LIVE-LAB.md`. Do not push/start it until the expected public alpha.2 release is visible and the maintainer explicitly authorizes the run. Main/PR/release behavior stays unchanged.

- One-click apply is deliberately unfinished: [report and exact future gates](docs/ONE-CLICK-APPLY-REPORT.md). Do not invoke downloaded binaries or apply a merely integrity-verified ZIP. Managed install and rollback are separate milestones after an audited runtime provenance verifier.

- Exact alpha.2 hosted updater runtime lab passed on run 51834952536. Preserve workflow/reproduction in the repository, but its exact trigger branch is isolated and must not be re-pushed/re-run absent new authorization; evidence PR must use a different branch. Do not republish v0.1.0-alpha.2.

- Update header: the existing single UpdateUi owns both signed-out and signed-in upper-right indicators. Render only an actually discovered compatible flavor or an owned staged ZIP (see corner_state tests); never install, swap or launch a downloaded executable from this affordance. [UX/limits](docs/UPDATER-UI.md); [official egui button](https://docs.rs/egui/0.31.1/egui/struct.Button.html).

- Reproduce a clipped call-sound preference using its native UI Automation Invoke, not a coordinate or a preference file. GPUI 0.3’s default accessible Click synthesizes a pointer; keep the explicit non-recording action and stale-label/pane guard (see the [official GPUI accessibility guide](https://gpui.rs/docs/app/accessibility/)).
- Both renderers must use `key_settings::set_feedback` for the live native dispatcher and saved setting together. Verify Off → restart → On on the held GPUI client; do not infer audibility from the displayed label.

- [Global call hotkeys](docs/GLOBAL-HOTKEYS.md) and [original local control cues](docs/LOCAL-CALL-CUES.md): both native routes share the same explicit-toggle reducer; only confirmed current-session user actions can enqueue a sound, never PTT, auto mute or teardown. The central voice-room CTA and bottom dock share one authenticated join implementation. Preserve independently verified Windows hotkey and device-safety gates.

- Personal TURN acceptance proof: [production server + two production Worker processes, explicit device-open, measured real remote mute/deafen/revoke](https://github.com/paintdrip/relayhush/actions/runs/52254257399). Pin these conditions when updating SDK or authorization.

- Release-gate local control feedback through the dedicated isolated Linux Pulse sink; require four distinct reference matches and silence when disabled. This is separate from network voice and the still-unverified physical Windows output. [Evidence, backend invariants and test commands](docs/LOCAL-CALL-CUES.md).

- A settings dismissal uses the normal capture-cleanup flow. Esc must not steal a keyboard rebinding cancel. The [native-GUI call lab](docs/NATIVE-GUI-CENTRAL-CALL-LAB.md) drives two actual windows, checks server leases and measures private endpoints separately. Do not equate clicking Join or a muted label with duplex sound.

Keep the [text relay/CredMan notice audit](docs/WINDOWS-TEXT-TURN-NOTICE-REVIEW.md) exact: pin all eight nested ring/getrandom license snapshots, do not infer native renderer/SDK eligibility from the text closure. The independent final archive guard binds each original source notice.

Native desktop uses the [Gruvbox design system](DESIGN.md), including Impeccable and UI/UX Pro Max findings. Preserve the member invitation/token, media consent and independent user controls while editing layouts. Use actual running app captures for visual acceptance.

Keep the [stable update scope](docs/superpowers/plans/2026-12-28-stable-updates.md) separate from historical text preview: canonical release/commit, correct MSI vs portable marker, expected read-only installer identities, no automatic launch. Re-run the native Windows inert-database preflight and final packaged tests.

The [experimental clean native SDK](tools/native-sdk/README.md) removes bundled G.722 and FFmpeg; preserve exact pinned source patch SHA, link map attribution, explicit actual native Opus and final independent legal/package gates. A private candidate build is never permission to publish its output.

Current workspace member version 0.2.0 is a **candidate version**, not itself proof of a release. Tag only after the [acceptance checklist](docs/superpowers/plans/2026-12-28-v020-release.md); the alpha publisher is intentionally disabled.

Windows client deliverables are derived only from an independently approved complete stage. The MSI and portable package have distinct member update markers and contain no control server. Never use fixture success to certify the real native program. See [installer gate](docs/WINDOWS-USER-INSTALLER.md).

- Stable member target `relayhush-desktop/stable-client` opts into Windows
  DX12/FXC via `windows-native-renderer`, while the historical text preview
  remains unchanged. Recheck installed/direct permissions and package hashes
  against the final renderer, not a prior stock SDK fixture. See the [native
  renderer original source-notice audit](docs/NATIVE-RENDERER-DEPENDENCY-REVIEW.md),
  [renderer policy](docs/WINDOWS-DX12-RENDERER.md), and [actual hosted
  Windows resource methodology](docs/benchmarks/WINDOWS-NATIVE-IDLE-2026-12-28.md).
  The privately derived notice stage does not transfer rights to different
  candidate outputs, sources or compiler flags.

Receiver-local participant controls must target only the chosen remote track (voice vs separately consented screen audio), never the system/room gain. [Backend verification](docs/PARTICIPANT-MIX.md), [native controls](docs/PARTICIPANT-MIX-UI.md), [reviewed source substitutions and inherited notices](docs/NATIVE-STAGED-BRIDGE-REVIEW.md). The normal desktop `--self-check` reports the gain bridge and Windows renderer separately; an affirmative marker is a compiled capability, not a passing transport or package test. Preserve the [single factual metadata / independent review flow](tools/native-sdk/README.md); never upload raw native binaries to public CI artifacts.

For a window share, keep the exact originally bound WinRT object. Only after explicit user approval additionally hold an original process SYNCHRONIZE-only handle and validate the captured HWND/owner thread+PID; an identity mismatch, closed owner, or wait failure permanently closes the slot. Never reacquire a source by numeric handle or title. [Bound WinRT Closed](https://learn.microsoft.com/en-us/uwp/api/windows.graphics.capture.graphicscaptureitem.closed), [window's creator](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-getwindowthreadprocessid), [process rights](https://learn.microsoft.com/en-us/windows/win32/procthread/process-security-and-access-rights), [nonblocking handle wait](https://learn.microsoft.com/en-us/windows/win32/api/synchapi/nf-synchapi-waitforsingleobject). Repeat the real cross-process window-only and process-exit regressions.

## Exact-origin Windows capture and audio controls
[Native WGC → raw sink tests](tools/windows-capture-lab/native-sink/README.md) cover owner exit and original-window-only close; never rebind to another HWND, monitor, or same-title window. [Participant mix controls](docs/PARTICIPANT-MIX-UI.md) are local to the authenticated listener with distinct mic and screen-audio lanes; [source-staged licensing](docs/NATIVE-STAGED-BRIDGE-REVIEW.md) is not native redistribution clearance. The Windows no-uplink experiment checks an immutable local-only [runner image](https://github.com/actions/runner-images/blob/main/images/windows/Windows2022-Readme.md), [Docker none](https://docs.docker.com/engine/network/drivers/none/) and [Microsoft Windows container isolation](https://learn.microsoft.com/en-us/virtualization/windowscontainers/manage-containers/hyperv-container). It performs no media I/O and cannot establish Windows voice by itself.

Member assembly uses only [the exact authorized source, Windows MSI database and held payload](docs/WINDOWS-USER-INSTALLER.md); its source fixture builds an inert sample, never distributes a candidate or substitutes for a real member installation.

Definite control-origin HTTP 401 is a typed session event, including current-generation avatar requests. Revoke local SFU/DM/capture, cached account data and only an exactly matching previously saved Windows credential. A 403/404 for an unrelated room cannot sign out a valid account; denied active-room membership stops only that call. See [HTTP status semantics](https://www.rfc-editor.org/rfc/rfc9110.html#name-401-unauthorized).

In the normal Linux GUI lab, identify both ordered, co-located input/output section labels or the explicit Voice & devices heading before choosing actual named non-default devices. Keep an unbroken loss-window and measured reciprocal tones, not merely checked boxes. See [GUI lab](docs/NATIVE-GUI-CENTRAL-CALL-LAB.md) and [actual Linux CPU/RAM](docs/benchmarks/LINUX-NATIVE-DUPLEX-2026-12-28.md).

To cancel incoming application sound, revoke the receiver-only epoch synchronously and check the independent selected-track cleanup receipt (native track disabled/undesired, not a server ACK). Never stop a different sender, microphone, newly authorized track, or global output to fake this action. [Design and negative controls](docs/RECEIVER-STREAM-STOP.md).

Installer: the first-party Windows Installer text dialogs use only the OS controls; no WixUIExtension resources or bundled CA DLL. Require zero MSI Binary streams and the one explicitly checkbox-gated LaunchClient action only; see [member installer documentation](docs/WINDOWS-USER-INSTALLER.md). Keep independent actual GUI system-default and explicitly selected device scenarios required.

Participant volume: retain the visible keyboard-editable bounded numeric field alongside the slider, with distinct voice and stream labels; do not confuse input editing with a native mixer acknowledgement. See [runtime verification](docs/RECEIVER-STREAM-STOP.md).

Treat global SFU deafen separately from selected-track cancellation: suppress all of this session’s audio (and only its microphone) from a priority lane before network acknowledgements. A stale queued resume must not clear a newer stop or reopen the microphone. Reference [receiver control invariants](docs/RECEIVER-STREAM-STOP.md).

- Device selection in a voice room: per-call UI acknowledgement lives in `crates/desktop/src/device_choice.rs`. Stale commands cannot change a different session. No device ID is transmitted, saved to the server or used to reopen a microphone. See [pinned LiveKit platform audio](https://docs.rs/livekit/0.15.0/livekit/platform_audio/struct.PlatformAudio.html).

GPUI media: `gpui_shell/media_view.rs` holds only the current permitted frame; `surface.rs` draws scoped local participant mixers and opt-in tracks. Never test a share by opening a real microphone/process without current explicit input. CI UI smoke may handle only separately created fixture windows and accounts; no native binary uploads.

Stable packaging deliberately selects the GPUI renderer and rejects the legacy DX12 frontend. Existing audio/codec, exact application dependency trace, binary, notice and physical/privacy gates are mandatory. The isolated GPUI media workflow uses two fresh app processes, authenticated service leases and private synthetic PulseAudio devices; never substitute workstation audio or call it real-hardware acceptance. The ordinary GPUI Windows entry got a separate process-owned HWND/UIA/WM_CLOSE check.

The Windows GPUI icon is compiled by the dependency-free first-party desktop build script into ordinal group 1 (the member window class requested by the pinned GPUI Windows platform). Keep the original SVG and its 15-size ICO in `crates/desktop/assets`; `scripts/build_brand_icon.py` is design-time only. When the original artwork changes, regenerate and inspect every size before updating the single exact asset hash in the source guard. `python scripts/verify_desktop_icon.py <member-exe>` reads every raster from the actual PE; it is not installer or distribution clearance. See [runtime/resource checks](docs/WINDOWS-BRAND.md).

Use the [actual Windows/Linux 9596b50 acceptance record](docs/2027-01-02-UX-ACCEPTANCE-RU.md#последний-проверенный-интерфейс-9596b50-2-января) when handing off: clipboard preview, selecting a file, virtual call, physical headset and distributable verification are separate scopes.

Current chat UX: legacy reaction records and endpoints remain compatible but are not rendered or actionable in GPUI. Keep one scoped, keyboard-accessible message disclosure for text copy/owner pin and a paperclip beside the composer. Ctrl+V reads the clipboard only on explicit focused input action: text once in any field, PNG/native Windows bitmap only as a local draft in active chat. [Chat metadata and ordinary native fixture](docs/CHAT-METADATA.md).

Gate chat input and message actions on the same viewport-resolved layout as the normal entry; `NavigationOnly` must revoke pending unconfirmed image/scope even when the room ID stays unchanged. Native Windows clipboard fallback captures a nonzero sequence on the explicit paste and rechecks before/within the arboard clipboard lock and after read. Never read a different known sequence or persist it. [Microsoft sequence semantics](https://learn.microsoft.com/windows/win32/api/winuser/nf-winuser-getclipboardsequencenumber).
