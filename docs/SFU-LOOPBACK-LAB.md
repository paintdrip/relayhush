# Isolated compressed SFU loopback lab

This standalone workflow triggers only on pushes to `rtc-network-lab` (or manual dispatch if available). It is not a PR/release dependency and cannot publish artifacts. The installed native SDK and server are used solely on the temporary Linux runner; no native binary ZIP or log artifact is uploaded.

## What the test proves if successful

Two actual native LiveKit Rust clients (different short-lived participant identities in a single randomized room) connect to one local LiveKit server, publish generated 400Hz / 700Hz PCM, receive the other client's decoded samples, and require spectral discrimination. Ordinary Opus is requested (RED disabled only in this diagnostic); after transmission the test requires correlated `audio/opus` codec entries and positive outbound/inbound RTP packet and byte counters for both clients. A passing run demonstrates actual encoded RTP forwarding and decoded PCM over an isolated SFU; not merely SDK local source/sink flow. This is a same-host synthetic media experiment, **not** physical mic/speaker, screen sharing, cross-network/TURN, direct peer, latency, throughput, hardware, E2EE or production readiness proof.

The `actual_duplex_pcm_over_sfu` Rust test is still ignored in normal suites. The patch strengthens only this explicit lab with peer identity, bounded stats/close and Opus report assertions. If SDK report lacks codec/counter correlation, the test must fail rather than claim compressed proof. The Python harness requires a fixed non-secret proof marker emitted only after all four correlated assertions, plus a successful named test result; an older spectral-only binary cannot falsely report compressed proof.

## Isolation and secret handling

Pinned artifacts (verified via SHA-256 before use):

- LiveKit server 1.14.1 Linux amd64 https://github.com/livekit/livekit/releases/download/v1.14.1/livekit_1.14.1_linux_amd64.tar.gz — `29343c0fec9fd0ef87e68fd339eb7aae4b8c9c22217db7b5695bb0290f91eb54`.
- Pinned SDK https://github.com/livekit/rust-sdks/releases/download/webrtc-a6e4448/webrtc-linux-x64-release.zip — `f132b5744dc5b3d0a4a5cf5e06b8331a0a71fc955e73901cacb9f0ca027031fa`.
- Exact matching Chromium Clang https://commondatastorage.googleapis.com/chromium-browser-clang/Linux_x64/clang-llvmorg-23-init-10931-g20b6ec66-11.tar.xz — `de584381536aa5ba2403033c4f8b70f3c39c2e5d7fa87c953b7fd8bfbba0ee2a`.

Download and compile before isolation; select the **exact** `sfu_lab` libtest executable using Cargo's compiler-artifact JSON (no stale or globbed binary). Run both server and test as a non-root runner user inside a newly created network namespace with only `lo` up. Runner must support root namespace setup; `sudo` is only used for private namespace creation, not for executing the server/client. The runner script compares network-namespace inode with the original host and refuses any other network interface, root execution, or unchanged namespace. This means even unexpected external DNS/ICE attempts cannot reach external interfaces. Explicit server settings further restrict bind, node IP, interface/IP filters and loopback candidate; no TURN, no cloud, no external IP discovery, and no default dev/public credentials. Ephemeral signal/RTC TCP/UDP ports selected inside that namespace, before startup.

The runner creates a private temporary directory and file mode 0600 for config and randomized 256+bit test secret. Key lives in `--key-file` path, never command line or workflow environment. Two HMAC-SHA256 JWTs are minted only after ready, expire after 180 seconds, and grant only join to the randomized room, microphone publish and subscribe; no admin or data publish privileges. Child processes receive an allowlisted environment with no inherited proxy, GitHub token, cloud keys or arbitrary library injection. Test credentials exist only in the client child environment (not `$GITHUB_ENV` or output). Server prints nothing; test output remains in a private temporary file, parsed for exact named test PASS or fixed phase failure labels. No raw error, SDP, token, or logs uploaded. The server must answer HTTP 200 on loopback `/` within 25 seconds; the test has a 90-second deadline, strict SIGTERM/SIGKILL process-group cleanup, outer namespace deadline 150 seconds; all config/test-output/extracted executable files are removed by temporary-directory teardown. The archive in runner temp is not uploaded and is removed with the runner.

If GitHub's hosted Linux runner does not allow network namespaces/netlink, or if native WebRTC cannot gather viable candidates on an exclusively loopback namespace, the lab fails closed (`FAIL_NETWORK_NAMESPACE_CAPABILITY`, `FAIL_SERVER_STARTUP`, `FAIL_SIGNAL_CONNECT`, or media-specific failure). Do not retry on the shared host network or disable isolation. GitHub-hosted Linux runners ordinarily provide passwordless sudo, but permissions and actual ICE behavior must be observed. The earlier restricted cloud environment returned `netlinkrib: operation not permitted` on SFU server startup; local preparation deliberately does not attempt another network service or bypass that restriction.

## Reproduction contracts

On a normal isolated Ubuntu host or the workflow, build using the exact SDK/Clang pins; `cargo test -p relayhush-media --features sfu --locked --test sfu_lab --no-run --message-format=json > cargo-build.jsonl` selects the test binary. Follow the workflow's private namespace command; the runner refuses direct host execution. A successful job logs `SFU_LAB_SERVER_READY (isolated loopback)` and `SFU_LAB_PASS: two remote decoded PCM spectra and correlated Opus RTP stats passed; teardown complete`. Any other outcome remains unverified.

Offline preparation and unit checks (no sockets/service/network, requires already downloaded official archive):

```sh
python3 -m unittest discover -s scripts -p 'test_run_sfu_loopback_lab.py'
python3 scripts/run_sfu_loopback_lab.py prepare --archive /path/to/verified/server.tar.gz --destination /private/new/livekit-server
/private/new/livekit-server --version
```

Expected preparation evidence: ten Python tests on scoped JWT signature/expiry, distinct identities, private files, isolated config/interface validation and actual host namespace refusal, sanitized result classification, exact Cargo artifact selection, verified archive extraction/rejection of symlinks and digest mismatch, actual teardown of a dummy non-network process group; archive digest verified and binary version `1.14.1`; official server `ports` subcommand accepted the randomized loopback config/key-file without starting a service (exit 0, output discarded); Rustfmt check on modified lab. These are preparation proofs, not evidence that the actual SFU media connection succeeded.

## Primary official references

- Local LiveKit server: https://docs.livekit.io/transport/self-hosting/local/
- SFU release: https://github.com/livekit/livekit/releases/tag/v1.14.1
- Configuration sample: https://github.com/livekit/livekit/blob/v1.14.1/config-sample.yaml
- Media ports: https://docs.livekit.io/transport/self-hosting/ports-firewall/
- Pinned Rust SDK: https://docs.rs/livekit/0.15.0/livekit/ and https://docs.rs/libwebrtc/0.5.2/libwebrtc/
- Hosted runner sudo: https://docs.github.com/en/actions/reference/runners/github-hosted-runners

Native SDK/codec binary redistribution remains blocked per `docs/THIRD_PARTY.md`; this lab does not alter that gate.

## Local verification performed

The exact modified `sfu_lab.rs` was copied under a verification-only test name to the already-existing isolated native SDK workspace (`livekit=0.15.0`, `libwebrtc=0.5.2`, `webrtc-sys=0.4.2` with the same registry checksums as the project) to reuse its pinned native archive and compiler cache. With the verified Chromium Clang, SDK-provided GLib headers and `CARGO_PROFILE_TEST_DEBUG=0`:

```sh
cargo test --offline --locked --features sfu --test sfu_loopback_verification --no-run
cargo clippy --offline --locked --features sfu --test sfu_loopback_verification -- -D warnings
```

Both passed: actual native test compile/link took 42.57 s (some dependencies re-fingerprinted; no full workspace rebuild); strict Clippy 1.16 s. This verifies the patched test API and link path against the pinned SDK, not a hosted CI run or actual SFU media.

Ten Python tests passed, including real non-network process group teardown and current-host namespace refusal. `prepare` verified the actual 1.14.1 server archive; the extracted binary reported version 1.14.1. Its non-listening `ports` subcommand parsed the exact randomized loopback config and key file successfully (exit 0; output discarded). The workflow YAML parsed and Rust formatting passed. No actual network lab was executed locally, and the cloud netlink policy was not modified or bypassed.

## Diagnostic iteration after hosted run 51821883415

The first hosted run built and started the isolated server successfully, then returned the previous coarse `FAIL_SIGNAL_CONNECT` label after about 30 s. That label was misleading: pinned `livekit 0.15.0` `Room::connect` calls `RtcSession::connect` (signaling) and **then** waits for peer connection establishment. `ICE_CONNECT_TIMEOUT` is 15 s, and `join_retries=1` means two attempts. Thus the duration strongly suggests peer-connection/ICE failure, but is not conclusive. The intermediate diagnostic design (not independently hosted-run) retained the isolated `lo`-only namespace and setting, makes just one SDK join attempt, and distinguishes typed `RoomError::Engine(EngineError::Signal(_))` from `EngineError::Connection` (the exact static `wait_pc_connection timed out` reason gets its own label), native RTC, and internal errors. It never prints Rust SDK error values. No additional public dependency or lockfile change is needed. A separate local authorization probe uses the official 1.14.1 `/rtc/validate` route (v0 legacy route, not v1 requiring a serialized join request): HTTP 200 must be returned for both generated tokens and HTTP 401/403 for a same-scope token signed with an independently randomized wrong secret. The response body is never read, displayed or saved. `SFU_LAB_AUTH_VALIDATED` proves only this v0 HTTP authorization, not a WebSocket upgrade or media. `FAIL_PEER_CONNECTION_TIMEOUT` alongside it proves the SDK completed signaling/session creation and failed waiting for the peer connection, narrowing suspicion to ICE/DTLS/transport (not yet a specific ICE candidate failure). `FAIL_SDK_SIGNAL` remains a broad signaling error; exact pinned SDK inner variants include Client/Server (authoritative validation status), Handshake (WebSocket HTTP status), Timeout, Connection, Closed, ProtoParse, TokenFormat, UrlParse, TransportNotConfigured, InvalidState, RegionError, LeaveRequest, SendError and Cancelled. The new lab does not claim their inner category without inspecting a typed error.

If the next run confirms peer-connection timeout, investigate isolated non-loopback candidates; do not broaden to the host network. A possible *subsequent* experiment is a single `dummy` device with a private test-only address inside the already-fresh namespace (no veth host peer, uplink, default route, NAT, bridge or forwarding). Validate device type, exact IP, interface set and route table before running non-root; reject unexpected interfaces/routes/namespace, keep signaling on loopback and constrain media to the dummy address. At that intermediate diagnostic stage this topology was not implemented; it is now implemented in the explicit following experiment, but not locally network-tested because the restricted cloud cannot create network namespaces or configure netlink. The server's `enable_loopback_candidate` option governs server gathering, not libwebrtc client's ability to use such candidates. Do not equate any eventual dummy-interface result with external networking readiness.

Primary references: [server RTC route implementation 1.14.1](https://github.com/livekit/livekit/blob/v1.14.1/pkg/service/rtcservice.go), [pinned SDK Engine source](https://docs.rs/livekit/0.15.0/src/livekit/rtc_engine/mod.rs.html), [pinned SDK RTC session source](https://docs.rs/livekit/0.15.0/src/livekit/rtc_engine/rtc_session.rs.html), [pinned signaling crate error enum](https://docs.rs/livekit-signaling/0.4.3/livekit_signaling/enum.SignalError.html), [server config sample](https://github.com/livekit/livekit/blob/v1.14.1/config-sample.yaml).

Verification of this iteration: 13 Python tests passed (including mocked HTTP auth status, negative control, exact loopback header/path/no body read, typed fixed-label mapping); real pinned native SDK cache rebuilt/linked the exact changed test and executed only `connect_failure_is_sanitized_and_distinguishes_peer_connection_timeout` (1 passed, 5 filtered out, build 3.52 s); strict Clippy for that test passed (1.22 s). No local network operation, no hosted rerun, no main or release edit. Actual media is still unverified.

## Explicit TEST-NET topology experiment

This sibling iteration retains all typed/auth diagnostics above and explicitly selects `--topology testnet` in the branch-only CI workflow. Earlier loopback-only run 51821883415 failed, and the 30-second duration matches two SDK peer connection deadlines. Rather than silently retry on host network, create a **new disposable namespace** and check its inode before configuring a single Linux kernel `dummy` device `rh-lab0`, assigned RFC 5737 documentation address `192.0.2.1/32`. This device has no peer, bridge, host interface, NAT or uplink. IPv6 is disabled on this dummy inside the fresh namespace; loopback remains up. No default or connected external/subnet route is added. Signal HTTP/WS remains `127.0.0.1`, server RTC node IP is precisely `192.0.2.1`, RTC interface/IP filters select only the dummy `/32`, server external IP discovery and TURN remain disabled; no loopback candidate flag for this mode. This is a distinct, same-host private synthetic topology, not a physical LAN, cross-host or Internet result. No automatic fallback; `loopback` mode remains directly available for diagnostic comparisons.

The non-root runner checks its namespace inode, reads `ip -j -d link show`, `ip -j address show`, IPv4 and IPv6 routes across **all** tables, and fails unless only `lo` and an UP dummy without any master/peer/netns linkage exist, with exact `/32` and loopback addresses, and only expected kernel local/broadcast loopback/dummy routes, no gateway/default/main/other external route. It also requires the dummy local route. Any setup/inspection failure aborts before starting server/client. Server and both SDK clients run as ordinary runner user, env/credential redaction and strict teardown unchanged. The earlier cloud policy denies netlink queries (`Cannot open netlink socket: Operation not permitted`), so no local namespace manipulation or actual test-net service was attempted. Tests use synthetic kernel JSON fixtures for both valid topology and rejection of additional/wrong/bridged/cross-namespace interface, incorrect address, IPv6 dummy address, route/gateway/default and absence of required local route. Actual kernel topology and native ICE feasibility require hosted evidence; fail closed if runner uses a different route representation. Sources: [Linux ip-link dummy/netns](https://man7.org/linux/man-pages/man8/ip-link.8.html), [Linux ip-route tables](https://man7.org/linux/man-pages/man8/ip-route.8.html), [RFC 5737 TEST-NET-1](https://datatracker.ietf.org/doc/html/rfc5737), [LiveKit 1.14.1 server config](https://github.com/livekit/livekit/blob/v1.14.1/config-sample.yaml), [WebRTC network adapter enumeration](https://webrtc.googlesource.com/src/+/lkgr/rtc_base/network.cc). Fifteen Python tests passed (including the new topology fixtures); YAML parses. No workflow ran locally or remotely from this patch.

## Actual hosted result — 2026-12-25 UTC

**PASS: actual same-host encoded Opus over isolated SFU.** [Successful GitHub Actions run 51823143265](https://github.com/paintdrip/relayhush/actions/runs/51823143265) (job 160214527617, lab commit `3062be3c0428b5603790e2a70bc3c90689b5df07`). The runner used the explicit private namespace with only loopback and no-peer TEST-NET dummy `192.0.2.1/32`; all route/interface checks passed. Exact pinned LiveKit 1.14.1 server and SDK/Clang, 15 preparation tests, real native test compile, and non-root isolated execution. Independently fetched job log evidence at 17:40 UTC:

```text
SFU_LAB_SERVER_READY (isolated TEST-NET dummy)
SFU_LAB_AUTH_VALIDATED (two accepted, invalid signature rejected)
SFU_LAB_PASS: two remote decoded PCM spectra and correlated Opus RTP stats passed; teardown complete
```

The harness required the named real native test, successful result, and fixed non-secret proof marker emitted only after verifying both clients' distinct identities, decoded remote 400/700Hz spectra and correlated `audio/opus` inbound/outbound packet and byte counters. No raw session keys, SDP, IPC logs, device or actual personal media were published. The earlier [loopback-only run 51821883415](https://github.com/paintdrip/relayhush/actions/runs/51821883415) started the server but timed out during native join; the explicit isolated TEST-NET topology succeeds without adding external networking.

This closes only the **same-host synthetic compressed SFU** test gate, not separate networks/NAT/TURN/direct P2P, physical Windows/audio/graphics, hardware codec, app-audio, E2EE, real performance, or production-readiness gates. It does not change the native SDK redistribution block or retroactively modify a published alpha tag.
