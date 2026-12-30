# Three production media peers on distinct private Linux network namespaces

The branch-only workflow `.github/workflows/three-peer-media-lab.yml` extends the proven same-host two-process test. It starts a fresh root network and mount namespace on the disposable standard Ubuntu GitHub-hosted runner, makes mount propagation private, mounts a fresh `/run` tmpfs, and creates three more distinct namespaces. A bridge `rhbr0` connects one independently addressed `veth` per client; the bridge uses only a documentation-only RFC 5737 /29, with no external/uplink member, default gateways, NAT or IP forwarding. The root coordinator verifies namespace inodes, exact interface sets/types and reciprocal peer indexes, bridge membership, addresses and all routing tables before starting services. The coordinator is privileged only to supervise these disposable namespaces. The SFU, audio servers, media test executables and TCP signaling proxies all explicitly drop privileges to the ordinary runner UID/GID with no-new-privs and scrubbed environment. No private credentials or raw audio/video/SDK outputs, native binaries or artifacts are uploaded.

## Why a loopback signaling proxy exists

Relayhush's production adapter deliberately rejects unencrypted `ws://` connections except loopback. Each isolated peer therefore receives a dedicated TCP signaling proxy listening only on its namespace's `127.0.0.1`. The proxy forwards the local signaling stream to the root namespace SFU's bridge address. Actual RTC media negotiates and travels directly between the SFU and independent peer veth interfaces; the TCP proxy is not the media path. The SFU is configured to advertise only the bridge address, with TURN and external IP discovery disabled. There is no host network fallback.

## Assertions

- Three distinct expiring JWTs validate; an invalid signature fails. Each real `VoiceSession` must see exactly its two expected remote peers. The sender A has screen publication permission; B and C do not.
- The independent processes use private virtual PulseAudio instances and explicit mic/playout selectors. A sends generated 400Hz PCM; B sends generated 700Hz PCM; C remains muted. The virtual A and B playouts must independently demonstrate the opposite participant's tone, not local bleed. C's playout must contain both independent spectra in every measured cell. The offline negative controls reject silence or either one-speaker-only capture.
- A shares a changing synthetic green/red 320x240 BGRA frame using the real production adapter. C selects the advertised screen publication and receives both decoded colors. Actual sender encoded dimensions and positive RTP packet/byte counters corroborate transport. A stops sharing and all three cleanly disconnect; no failed test process or missing stage marker can yield final success.

## Limits

This topology provides genuine independent Linux network interfaces and route stacks with a private simulated LAN on one isolated host. It is not three physical computers, the Internet, packet impairment, NAT or TURN, P2P, desktop GUI or application-server call authorization, physical Windows microphone/speaker or GPU, actual OS/window capture, app-process audio, anti-cheat compatibility, E2EE, or performance evidence. The SDK binary redistribution block remains unchanged. The earlier success in [TWO-PEER-MEDIA-LAB.md](TWO-PEER-MEDIA-LAB.md) covers mute/select/reactivate and rejoin separately. The group run is independent and requires fresh successful hosted evidence before claiming it passed.

Official references: [Linux ip-link veth and bridge](https://man7.org/linux/man-pages/man8/ip-link.8.html), [Linux network namespaces](https://man7.org/linux/man-pages/man7/network_namespaces.7.html), [ip-netns](https://man7.org/linux/man-pages/man8/ip-netns.8.html), [private topology RFC 5737](https://datatracker.ietf.org/doc/html/rfc5737), [LiveKit SFU ports](https://docs.livekit.io/transport/self-hosting/ports-firewall/), [LiveKit JWT grants](https://docs.livekit.io/frontends/reference/tokens-grants/), [pinned LiveKit Rust SDK](https://docs.rs/livekit/0.15.0/livekit/).

## Actual hosted result — 2026-12-28

**PASS.** [GitHub Actions run 52244036960](https://github.com/paintdrip/relayhush/actions/runs/52244036960), job `161559871359`, exact commit `7ce11e51b04d94788ffc02b3a9e4fa0d48aa3d4c`, completed at 07:02:18 UTC. The pinned real native executable compiled, workspace formatting and strict Clippy for the group integration test passed, offline preparation tests passed, and independently fetched job logs prove:

```text
GROUP_TOPOLOGY_VERIFIED (SFU and three independent private client network namespaces, isolated non-uplink veth bridge)
GROUP_PRIVATE_SFU_READY
GROUP_DUPLEX_AND_TWO_SPEAKER_MIX_VERIFIED
GROUP_CHANGING_ENCODED_SCREEN_AND_STOP_VERIFIED
GROUP_MEDIA_PASS (three separate private network namespaces; synthetic PulseAudio and screen; cleanup completed)
```

This confirms the application media adapter can transport and play mixed group voice and decode a changing screen between **independently network-namespaced** clients through the local pinned SFU. The current lab remains same-host and virtual, not a physical or WAN test, and it does not change the separate remaining release/capture/authorization/privacy gates listed above. The evidence-only documentation commit after this exact run does not change the tested source files.
