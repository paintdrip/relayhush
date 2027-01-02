# Held `.1` installer preflight (not build admission)

Exact frozen product `fcde0dd876de8e903a91bff33a4ef3dd608128fb`, tree
`846c0bb5846abd16cb7798d005db50f0ba755a09`, lock
`382b321c8c2a58e34e2ad30ba921d98b918049b530563de88516c02e89d239f0`.
The product/source branches are not changed by this preparatory test. The
separate source-only preflight has no CLI, signer, new permission, build,
export or distribution path. `require_actual_installer_admission` **always
refuses**: an authentic .1 H/ref/run, independent reference + final-review
attestations and actual native package gate are not implemented/authorized by
this module. Synthetic structural success is deliberately not admission.

## Future same-host orchestrator inputs

`v021_installer_preflight.check_relationships` is an explicit structural
adapter to independently authenticated evidence, not a review signer. Its
expected external scope fields are P commit/tree/lock, distinct H commit/tree,
run/ref/attempt=1, and product version exactly `.1`. The expected held file
records (`sha256`, `size`) are initial inventory, initial material manifest,
reference record, final record, updated actual inventory, native review,
independent expected graph, installer toolchain review, installer approval,
SDK archive. They must come from the already authenticated independent
records and exact actual held evidence, never a self-computed approval. The
final review envelope binds the complete stage and both original PE pins; it
must not contain its own record digest. The installer approval envelope binds
those same actual facts, **not** its own bytes or the later final review
record: no self-reference/circular hash. The existing generic historical
`.0` approval kind is rejected. These are adapter-level relationship schemas,
not new approved GitHub signer/rights-record schemas; map from the future
independently reviewed protocol rather than invent or rename proof documents.

`check_held_bytes` re-reads each exact file and closed native stage through
existing `package.validate_payload`; checks actual WiX rights text from the
review-support root. Use after each review wait and before local assembly,
with the immutable independent pins. The separate complete `.1` native
package verifier must additionally check actual workspace/feature graph,
actual same-byte runtime, legal decisions, review identities, source and
notices. The preflight does not certify any of those from JSON. The old
`package._validate_locked_native_paths` invokes the old native verifier whose
historical source model cannot stand for `.1`; do not rekey or temporarily
write its approval lock. The reusable `derive_payload`, `render_wix`,
`write_portable`, `validate_payload`, `build-msi.ps1` and same-byte smoke are
candidate building blocks **only after** true `.1` external admission.
No executable was compiled or launched for the preflight.

Vendor WiX source lock SHA `00246ea920b62a23409d707c326f910d1bc81fa397973fa32380e4cc577fa684`
remains exactly WiX 3.14.1.8722. The actual hosted candle/light executable
version and SHA must still be checked by the existing build script; these
source-side values do not prove installed binaries or rights. No extension,
network tool acquisition, stock fallback or bypass. The independently
reviewed WiX right document must be preserved and rehashed.

## Real MSI inspection issue and narrow .1 adapter

The existing native WiX XML always authors one first-party `Icon` table row
(`Relayhush.ico`, `ARPPRODUCTICON`), yet the historic verifier refuses `Icon`.
The separate `.1` `inspect_member_msi.inspect(...,include_icon=True)` and
`verify_v021` read the real Icon table with the existing bounded Windows MSI
stream reader; only the one source-pinned icon stream is allowed, exactly
61105 bytes and SHA `476be866f97eda4578f5f3259f3e76eaa3e2f9c2bfdd4ffd01fded70fe6b837a`.
An absent, foreign, modified or extra icon stream fails. Zero `Binary`
streams, exact single interactive first-party launch, no scheduled action,
other banned tables, x64, LUA/per-user, LocalAppData install directory and
explicit secure binary terms remain required. `.0` API/CLI continues its
original identity and original Icon prohibition. The actual stream byte
identity must still be observed on Windows; synthetic tests only establish
shape and strict refusal. An independent inert fixture may use
`inspect_icon_only(path)` and `verify_v021_icon(data)` (not a product MSI
verification). The ProductCode for exact `.1` is UUIDv5 of the preserved
UpgradeCode `ac98289c-74c5-430d-9423-e55d033b0913` and version string:
`256223b8-5d6f-5f9b-b452-3e2584ae2765`.

## Installation and delivery are separate

`smoke_verified_member_packages.ps1` still explicitly admits only the old
historic hosted ref; an independent version/host/run admission protocol is
needed before use in `.1`. Its actual MSI lifecycle is tested on the
**existing disposable runner account**, not dedicated standard account.
Its portable flow uses an actual dedicated standard token and isolated
profile, explicit decline (no receipt/preference creation), acceptance and
persisted restart; does not prove standard-user MSI. The `.1` must separately
exercise the actual MSI with the real dedicated standard token and exact
payload, no administrator credential or policy change. If Windows Installer
returns 1625, report blocked-by-policy and do not bypass; hosted-runner-only
success remains a distinct non-equivalent result. `standard_msi_claim` is a
pure classification, not the actual test. Preserve actual migration/rollback,
profile data and separately required physical WAN/headset/window/game-load
acceptance. Portable markers and terms ASCII bytes are from the existing
`derive_payload` and desktop source; no extra marker/secret import.

Updater's three exact stable names are
`relayhush-0.2.1-windows-x64-client.msi`,
`relayhush-0.2.1-windows-x64-client.zip`, `SHA256SUMS.txt`.
`checksum_manifest` only formats exact two final asset SHA rows (ASCII LF),
matching `crates/updater/src/lib.rs`; it never publishes. After genuine
independent approval and final installed/package smoke, bind the exact two
assets and checksum digest to actual platform provenance, release tag,
publisher signature and re-download. Integrity hashes alone are not a
publisher identity; no automatic transfer or release permission.

Local checks: `python -B -m unittest discover -s scripts -p 'test_v021_installer_preflight.py'`,
`test_verified_member_packages.py` and `python -B -m unittest discover -s tools/windows-installer -p 'test_*.py'`.
See official [MSI Icon table](https://learn.microsoft.com/en-us/windows/win32/msi/icon-table),
[ARPPRODUCTICON](https://learn.microsoft.com/en-us/windows/win32/msi/arpproducticon),
[installation context](https://learn.microsoft.com/en-us/windows/win32/msi/installation-context),
and [Windows Installer error codes](https://learn.microsoft.com/en-us/windows/win32/msi/error-codes).
