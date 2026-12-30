# Native Windows rights review implementation plan

> **For agentic workers:** apply superpowers:executing-plans, systematic-debugging,
> test-driven-development and verification-before-completion.

**Goal:** Deliver inspectable source/text facts for an independent rights reviewer
without leaking native candidate bytes before clearance.

**Architecture:** Deterministic full map/RSP and exact open-notice projection
from the actual held artifacts; one independently attested source record;
same-host comparison and legal package verification. Keep numerical/hash-only
historical export and old frozen ref/job immutable, and do not activate any
new protected workflow until exact user authorization.

**Tech stack:** Python 3 stdlib, MSVC LINK, actual Windows x64, existing GitHub
OIDC review source record. No new dependencies/paid resources.

**Spec:** [design](../specs/2026-12-30-native-rights-review-design.md).

## Tasks

- [x] Add pure `rights_review_material.py` projection and negative tests:
  all actual map lines preserved; root normalization only; unknown/credential
  paths denied; full ordered RSP rows, exact selected library hash/size; absent
  temporary input explicit; notice body must be text with exact observed hash.
  Nine unit tests passed (including manifest mutation, alias and library substitution,
  binary/unknown path and token rejection). Actual VS2022 two-own-COFF map/RSP projection
  passed on [52711711352](https://github.com/paintdrip/relayhush/actions/runs/52711711352).
  No SDK or native executable export was performed.
- [x] Implement re-read of live SDK/map/PE/observed data and original legal material before
  preparing export; include complete GN/Ninja mappings and shader hash records.
  No generic directory upload. Reproduce pinned source shader compiler output
  from official Windows SDK and compare all 16 output hashes before review.
- [x] Implement a new reference lane (not the prior frozen one) to admit only bounded
  typed, attested `native_toolchain_provenance.json` and notice files whose digest
  and source identity bind the actual complete evidence. No unreviewed new
  objects; missing rights and failed technical checks remain hard blockers.
- [ ] Test malformed/wrong candidate, substituted library or missing/extra member,
  symlink, executable/archive disguised as text, unclassified path, changed raw
  source, unknown shader and wrong reviewer record; actual ordinary Windows
  fixture before asking for the next exact frozen SHA/scope.
- [ ] Obtain specific user authorization for new immutable one-shot ref and source-
  only evidence export. On real run, independent reviewer examines exact complete
  evidence and applicable public official source terms. If insufficient, stop
  without approval. Local MSI/ZIP only after verified independent rights + runtime.
- [ ] If exact held MSI/ZIP and installer smoke pass, separately agree transfer
  mechanism, release asset hashes, and audience; avoid write credentials in the
  build. Physical Windows-headset/WAN confirmation and independent privacy
  acceptance remain distinct before public stable release.

New prepared protected ref names (all uncreated and separately permission-gated):
- media-native-rights-final-20261230: exact first push, first attempt, Server2022,
  timeout 180 minutes; bounded factual JSON and complete source/text review-material
  only, one day retention. Job permission is contents:read; no binary upload.
- media-native-rights-reference-20261230: only independent owner-authenticated
  schema-2 source record, bound exact initial inventory/public facts/full material
  manifest, G722 factual delta, actual reviewed toolchain provenance and required
  notice texts; keyless attestation. Do not create on behalf of reviewer.
- media-native-rights-review-20261230: only independently attested final exact
  package manifest, reviewed notice/source/rights/installer records after same-host
  local stage. Do not create on behalf of reviewer.

Ordinary VS2022 builds now rehearse complete actual desktop/server map/RSP projection
and independently reproduce 16 held GPUI shaders from exact public source and
the real find-msvc-tools-selected compiler. The actual held output and Windows
source graph remain internal; no exported material. The new protected workflow
must not be triggered until the ordinary proof is observed and the exact SHA/scope
is specifically authorized. Source-only record and local package are not release.
