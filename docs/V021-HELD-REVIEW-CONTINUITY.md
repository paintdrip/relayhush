# Held Windows .1 build / review continuity checklist (source-only)

This is a checklist for review of a future separately approved harness, not
an approved harness, rights determination, native test result or release.
The product `fcde0dd876de8e903a91bff33a4ef3dd608128fb` (tree
`846c0bb5846abd16cb7798d005db50f0ba755a09`) remains unmodified. Link-only
observation cannot transfer its stopped hosted worker, SDK, runtime or PE
into another job. A later protected exact scope must perform its own single
actual held build and retain the same runner until that run's review and
local package gates have completed. Do not copy observed historical hashes
into a new independent expectation or reconstruct a held record from logs.

## Existing historical contracts to preserve

1. `check_v021_source_candidate.py` freezes the version-only P and enumerates
   six outstanding release blockers. `prepare_gpui_candidate_sources.py`,
   `tools/native-notices/gpui_candidate_sources.py`, `gpui_member_stage_review.py`
   and the stage records bind original and selected patched sources, complete
   independent Windows graph, compiler inputs and original legal text. The
   existing `.0` source scope does not approve `.1`.
2. `scripts/final_native_candidate.py` requires exact owner first-run push,
   exact source/feature/compiler-artifact identity, fixed root and deadline,
   fresh PE pair. Its five runtime checks are private server auth/text,
   actual Opus duplex, actual VP8 screen, privacy revocation and normal Windows
   GUI. `build_noffmpeg_windows.py`, `final_windows_media_evidence.py` and
   `final_gpui_contract.py` supply original runtime facts; no physical claim.
3. `tools/native-notices/native_package_evidence.py` collects actual compiled
   feature/registry/workspace identities, full GN query/index, archive source
   members and notice files, installed toolchain and exact PE imports/link
   properties. `rights_review_material.prepare_held_text_bundle` binds the
   exact initial inventory location and raw SHA, P/tree/run/attempt, PE pair,
   SDK archive, roots and actual installed toolchain/notice source bytes.
   `verify_bundle` returns an exact manifest size/SHA after byte, path, set,
   count and size validation. Keep this initial externally pinned digest;
   a self-consistent re-created bundle must not replace it. Revalidate the
   entire original material and held SDK/PE/no-secret scope before and after
   each wait and before collection/staging/package; use the original deadline.
4. Independent factual reference/toolchain reviewer: `native-media-reference-review.yml`,
   `check_native_review_record.py`, `final_native_review_rendezvous.wait_for_reference_review`,
   `rights_review_material.install_authenticated_toolchain_review` authenticate
   immutable distinct record, signer, P/H/run, initial material/inventory,
   PE pair and SDK, exact native-source/graph/notice observations and factual
   reference delta. A factual replacement is not license or release approval.
   Recollect only on the same held bytes; reject unrelated blockers.
5. Independent final native rights/graph and component disposition reviewer:
   `native-media-review.yml`, `final_native_review_rendezvous.wait_for_review`,
   `native_package_evidence.verify_review`, `verify_stage_binding`, `verify_pack`.
   Require the same P/H/run and unchanged candidate/executables, initial
   material pin and actual updated inventory, closed candidate stage manifest,
   independently derived full expected source graph and all legal/patent/
   runtime decisions backed by exact evidence files. Reverify authenticated
   record bytes and proof hashes against the original externally received
   pins (not an internally regenerated JSON record). Complete original legal
   texts, exact `BUILD-INFO.json`, `native-components.json`, separate desktop
   and server CycloneDX SBOM and `PACKAGE-MANIFEST.json`; no extra files.
6. Independent installer/toolchain scope: historical `build_verified_member_packages.py`
   binds review/graph/WiX/approved installer lock and original same-run PE
   pair. `tools/windows-installer/package.py` derives exact client-only
   payloads from closed complete reviewed stage (server excluded), separate
   versioned MSI/portable markers, complete original notices. `build-msi.ps1`
   uses pinned WiX without external tool download. `inspect_member_msi.py`
   verifies actual x64 MSI tables/embedded streams, no foreign binary streams,
   only first-party optional LaunchClient, exact consent gate. `smoke_verified_member_packages.ps1`
   tests actual same-byte install, terms refusal/assent, launch, restart,
   uninstall, portable entry and preferences. Reread both final assets and
   held PE pair and emit a local receipt bound to exact source, reviewed
   inventory/record, smoke and inspection hashes. Historic `.0` asset names,
   installer IDs, signer branches and approval schemas must never silently
   become `.1` approvals. New reviewed H-specific parameters are required.
7. Genuine physical WAN/headset/screen/game-load acceptance remains distinct
   (`docs/WINDOWS-WAN-ACCEPTANCE-RU.md`). Independent provenance of final
   assets/signature and owner-authorized exact destination are separate from
   local package success. `restricted_member_transfer.py` authorizes only the
   historical explicit recipient/age ciphertext+manifest lane, not public
   `.1` assets. Do not create a release or publish until all independent
   product, rights, installer, physical, publication requirements pass.

Historical GH keyless provenance authenticates a source record, not a legal
finding: verify exact certificate repo/workflow/ref/source+signer digest,
transparency timestamp, hosted first attempt and record subject SHA; check
actual successful owner run, stable ref, closed text-only files and source
validator bytes. No raw executables, SDK, raw maps, private logs, credentials,
user audio or mixed artifacts need be uploaded by a holding job. Any public
factual source projection must be separately authorized and closed.

The historical workflow's 180-minute job includes 169-minute private deadline
and decreasing reserves of 70/50/30/26/22 minutes. Measure separately for the
new held runner; do not extend/restart elapsed leases to meet review windows.

## Synthetic continuity regression

`python -B -m unittest discover -s scripts -p 'test_held_records_continuity.py'`
uses the actual historical `read_actual_candidate`, `require_same_bytes` and
`verify_bundle` implementations with inert text sentinels. It demonstrates
that same-length substitutions to either PE or to SDK fail full re-read (a
PE-only re-read is intentionally insufficient for SDK), a mutated original
notice fails its retained manifest, and even a valid, internally re-sealed
same-size replacement yields a different external manifest pin. A changed
run identity also fails. Neither the fixture nor this document supplies any
valid candidate, review/approval record, native runtime success or executable.
