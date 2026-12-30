# SFU session revocation without interrupting other members

> **For agentic workers:** Follow superpowers:executing-plans, systematic-debugging,
> test-driven-development and verification-before-completion.

**Goal:** A departed, expired, replaced or server-restarted SFU lease cannot
keep receiving or publishing media nor replay its old/refresh token; other
authorized members in the same room keep their voice. Group speech/mixer scope
and explicit mic/share consent do not change.

**Owner choice:** 2026-12-30 10:25 MSK: use a real session authorization gateway,
not room teardown that disconnects the other participants.

**Architecture:** The public signaling endpoint is Relayhush, not LiveKit.
Only the four pinned RTC endpoints are proxied; upstream LiveKit signaling
must bind loopback, not the public SFU host. Native WebRTC media traffic still
goes directly to the configured SFU UDP/TCP candidate ports. The signed
identity contains a stable user ID and a nonsecret opaque fingerprint of the
current unique call lease. Each issued identity is recorded durably before
returning a token. The gateway verifies the actual HMAC token, exact
identity/room, active expiry, account and group membership at every upgrade
and reconnect; a bounded live proxy checks revocation / closes. Revocation
invalidates SQL admission immediately and uses the private RoomService
RemoveParticipant for that exact identity only. Keep a durable retry record
until successful confirmed eviction; do not allow new token/lease refresh in
a room with unconfirmed removals. On startup, previously issued admissions
must be revoked before fresh ones can be used. Normal successful removal
does not disconnect the surviving participants. An SFU admin outage is a
fail-closed condition, no universal instantaneous media cutoff guarantee.

[Official token semantics](https://docs.livekit.io/frontends/reference/tokens-grants/):
self-hosted participant removal does not invalidate already issued tokens;
a connected participant also receives fresh tokens. A short original TTL is
not sufficient. [RoomService API](https://docs.livekit.io/reference/other/roomservice-api/),
[pinned room service](https://github.com/livekit/livekit/blob/v1.14.1/pkg/service/roomservice.go),
[pinned signaling routes](https://github.com/livekit/livekit/blob/v1.14.1/pkg/service/rtcservice.go).

- [ ] Write negative SQL/API/gateway tests; verify red before implementation.
- [ ] Implement shared canonical member identity, exact source signing, durable
  issued/revoke ledger and authenticated gateway, bounded forwarding and
  independent eviction/retry. Reject ambiguous credentials and unknown paths.
- [ ] Keep local subscriber voice/stream choices scoped to stable user ID
  across session suffix changes; reject ambiguous target, exact current
  LiveKit publication identity for control.
- [ ] Migrate isolated fixtures to actual gateway grants, no positive JWT
  invented by fixture. Add a real three-peer test: revoked peer remains
  adversarially active, replay/refreshed token denied, remaining peers still
  exchange actual media; also expiry and control restart. Negative direct
  upstream reachability from separate client network namespace.
- [ ] Retain the old exact frozen failed run, no protected ref mutation.
  Re-run ordinary real GPUI and Windows transport, strict source graph
  provenance/rights on the new exact head. Document topology, failure
  semantics, replay proof and physical/WAN limits before release.

## Independent dependency projection (source only)

A locked, offline query with the explicitly query-only Windows host wrapper
compared the exact previous independently reviewed graph to the new source.
The only new first-party package is `relayhush-core 0.2.0`; the only changed
registry feature row is `axum 0.8.9` adds `ws`. The unmodified source still
includes GPUI's known clipboard seahash row; the independently reviewed
three-source member preparation removes it exactly as before. No new
registry identity or original license/archive checksum was needed. All
historical 430 host identity rows matched after removing just the single
new core row (431 in the query-only projection). Reconstructed expanded
lock SHA-256 `5c2b46dc2f0eb0addf8cfb3e84c1d830db09baafc140c9b85f3b3140358b073a`;
full source model `c2d9fb934884a91550188ab95ef1a5c67882ab55ef7e5198f02c0fe0753cd2ab`.
433 registry, eight workspace, three path-patched upstream packages.
These are independent source expectations, **not** actual Windows compiler,
complete linked rights or redistribution approval.
