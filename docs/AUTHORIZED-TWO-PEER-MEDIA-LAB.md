# Relayhush control-authorized two-peer media acceptance

Isolated evidence branch `media-authorized-group-evidence-20261228`, based on
`1cdc08226620cbe78ea841e7cf0e08b1efd7c61c`, including the existing single-final
capture delivery regression. No production changes or release/artifact uploads.

The previous [two-peer lab](TWO-PEER-MEDIA-LAB.md) used locally minted Python JWTs.
This branch preserves the same compiled production `VoiceSession` test
(`production_session_peer` in `two_peer_media.rs`) and private virtual audio,
while adding the actual compiled Relayhush control server in **the same verified,
no-uplink Linux TEST-NET network namespace**. It uses exactly one fresh temporary
SQLite DB, loopback HTTP bind, secret-derived LiveKit config shared with the
checksum-verified 1.14.1 server. A successful result checks all of:

1. Three fictional users register via the real control server and bind their
   distinct IDs via real `/api/me`. A creates parent space; owner generates
   a one-use invite; B joins; an outsider cannot reuse the invitation.
2. Owner creates a named voice child channel. B inherits access. Both users join
   this actual voice channel and receive unique 90s leases. The nonmember
   cannot join or get SFU token even with a valid member's borrowed lease;
   member without active call, mismatched lease and missing login are rejected.
3. Explicit SFU mode is requested via the production token endpoint. The
   returned URL must equal the private SFU endpoint. Each JWT must have valid
   HMAC, exact user identity, real voice-channel room id, 120s expiry and exact
   allowed source grants, no admin/data/camera. The actual accepted tokens are
   never generated or modified by Python; one deliberately corrupted signature
   is sent solely to the SFU validation endpoint and must be rejected.
4. Production clients receive their exact returned URL/token and actual peer
   identity in allowlisted child environments. They connect as two distinct
   participant processes, with private PulseAudio virtual microphone/output.
   The previous production probe checks actual remote 400/700Hz spectra,
   negative mute control, selection/reactivation, changing decoded screen
   colors, exact geometry, single final green capture, no stale permit on stop,
   no visible publication after unpublish and clean rejoin. Control lease
   heartbeats verify both expected users and sticky SFU route during the test.
5. The native peers disconnect and the control leases are explicitly left.
   The production token endpoint rejects each stale lease. This proves denial
   of **new issuance**, not that previously minted JWTs or already connected
   participants are forcibly evicted.

Only fixed stage markers, not identities, raw keys, invites, leases, tokens,
PCM, pixels or logs, are emitted. Random service credentials only ever exist
in temporary process memory, private control-server env or SFU key file.
Both servers and clients are ordinary runner user processes. Existing
`require_isolation` rejects shared namespaces, unexpected interfaces/addresses
or routes. No host-network fallback, public service, personal input devices,
artifact publication or SDK distribution. The test reuses unchanged build pins
for SDK/Clang/SFU from the earlier isolated lab.

## Run

The workflow `.github/workflows/authorized-two-peer-media-lab.yml` (relevant same-repository ordinary pull requests, original designated branch and unchanged main-push CI caller)
builds the exact Cargo test and control server compiler-artifact paths, runs
existing and new pure verifier tests, and enters the explicit namespace
before invoking `scripts/run_authorized_two_peer_media_lab.py`. The latter
reuses the established helper functions from the two-peer lab; no code
substitution for the real server or peers. Running it outside the verified
namespace is refused.

Offline verifier tests:
```sh
python3 -m unittest discover -s scripts -p 'test_run_authorized_two_peer_media_lab.py'
```
Six pure tests validate exact issued-token checking, signature, URL, room,
identity, expiry, privilege and source denial, HTTP denial body and status,
and identity/lease shape. A temporary in-memory negative control bypassing
scope checks failed eight assertions; correct verifier passed 6/6 locally.
Unit-test JWT literals are test-only fixtures, not positive media credentials.

## Scope of evidence

Green means actual production control authentication/authorization plus real
same-host private SFU encoded transport with **virtual audio and synthetic screen
source**, including the previous single-final-green delivery test, not actual
physical mic/speaker/window or Windows end-to-end video, WAN/TURN/P2P, remote
participant eviction, proof of security/delivery at every real-world latency,
or production service approval.

- [Server endpoint contract](../crates/server/README.md)
- [LiveKit JWT grants](https://docs.livekit.io/frontends/reference/tokens-grants/)
- [Pinned official SFU release](https://github.com/livekit/livekit/releases/tag/v1.14.1)
- [Network namespace constraints](SFU-LOOPBACK-LAB.md)

## Actual result — 2026-12-28 UTC

**PASS**: [hosted isolated run 52249462866](https://github.com/paintdrip/relayhush/actions/runs/52249462866), job 161577092698, tested commit `a493c453403002bf0b455ebf04eb3766a2563e8f`. All 10 setup/build/test steps succeeded; pinned SFU/SDK/Clang, 15+3+6 pure fixture tests, strict Clippy and formatting passed. The private network namespace ran the real control server and both production peer processes, with the following fixed safe log markers:

```text
AUTHORIZED_CONTROL_REGISTER_INVITE_VOICE_LEASE_AND_OUTSIDER_DENIAL_VERIFIED
AUTHORIZED_CONTROL_TOKEN_SCOPE_AND_LIVEKIT_SIGNATURE_VERIFIED
TWO_PEER_DUPLEX_VIRTUAL_VOICE_VERIFIED
TWO_PEER_MUTE_VERIFIED
TWO_PEER_SELECTOR_REACTIVATION_VERIFIED
TWO_PEER_FINAL_SINGLE_REPAINT_DECODED_NO_NEW_CAPTURE_CALLBACK
TWO_PEER_CHANGING_ENCODED_SCREEN_AND_STOP_VERIFIED
AUTHORIZED_CONTROL_LEAVE_AND_STALE_LEASE_DENIAL_VERIFIED
TWO_PEER_CLEAN_REJOIN_VERIFIED
AUTHORIZED_TWO_PEER_MEDIA_PASS (real control leases/tokens, isolated host, virtual audio/synthetic screen, teardown complete)
```

The media sequence completed in approximately 27.5 seconds after SFU readiness. This closes the missing same-host **real control-server-authenticated SFU token-to-media** evidence for two authorized participants. It does not expand proof to three control-authorized peers or to device/WAN verification. No forced eviction of active participants is asserted.

The [premerge trigger change and preserved postmerge failures](TWO-PEER-MEDIA-LAB.md#premerge-coverage-2027-01-02) apply equally here. The old runtime failures remain evidence, not a pass from the source-contract test.

## Screen reselection regression — 2027-01-02 UTC

Both the ordinary and authorized hosted two-peer labs on main
`8bae82bc79ce554d7222f5f1e0f613373ba2f5a3` passed duplex voice, mute and
selector reactivation but failed during screen replacement with
`FAIL_PEER_EXIT_SCREEN` (run 53240557015). The
[isolated diagnostic run 53241882801](https://github.com/paintdrip/relayhush/actions/runs/53241882801)
narrowed this to `FAIL_PEER_SCREEN_REPLACEMENT_SELECT`: publisher remained
running, old receiver was dropped, replacement attachment failed before
frame validation. SDK 0.15.0 asynchronously sends subscription intent; an
unsubscribe followed by immediate resubscribe can clear the local track
without guaranteeing a fresh track callback. Exact wire ordering was not
observed. The bounded, exact-source repair and deterministic cancellation
tests address this failure mode without changing the authentic lab's timing,
consent or frame assertions. Both real hosted labs must pass again before
claiming this regression fixed; local model and linked unit tests are not
a substitute for that evidence.
