# Isolated two-process production adapter lab

This lab exercises the actual `relayhush-media::VoiceSession` (not a second reimplementation of the media adapter) using two distinct Rust test processes. It reuses the already-proven private TEST-NET dummy network and pinned SFU/SDK archive setup. It requires a disposable standard GitHub-hosted Ubuntu runner and does not use a public SFU, LAN, account, microphone, speaker, GPU, desktop capture permission or real user content. The only allowed network adapters are an isolated loopback and no-peer RFC 5737 dummy; no routes to the host or Internet exist during execution.

## Evidence requirements

- Two independent processes each connect with a separate scoped, expiring participant JWT; the existing negative-control invalid signature is rejected. Only A is granted screen publishing. Peer identity assertions must match the one expected participant in each process.
- Private PulseAudio instances load only no-hardware null sinks, remapped virtual mic sources and a filesystem UNIX control socket inside a 0700 directory. Generated 400 Hz/700 Hz modulated PCM reaches the separate, explicitly selected mic endpoint in each process. The real VoiceSession platform capture/playout path must make the opposite participant's tone detectable at each virtual output. Silence at initial connection, A's mute (including stale permit rejection), B's continued voice to A while A muted, device selection with no implicit activation and explicit reactivation are checked.
- A publishes a changing synthetic 320x240 BGRA frame through production `start_screen_share` and `push_screen_bgra`. B must discover the exact remote screen publication, reject an invalid selector, explicitly select the real track, and receive both independently distinguishable blue/red decoded frames. Positive encoded dimensions and packet and byte counters from production `media_health` must corroborate video transport. B cancels viewing and rejects frames from the revoked receiver. A stops sharing and rejects old-permit frames; B observes the remote publication disappear.
- Both processes disconnect, rejoin and require receive-only state, reject the old microphone permit, and see no stale screen publication. Exit status and complete cleanup are required before the final pass marker.

No tokens, raw SDK errors, captured PCM, pixels, binaries or artifacts are uploaded. Only fixed stage markers are allowed in hosted logs. Any missing marker, peer process failure or timeout fails closed. The separate processes are on the same host and isolated virtual network; this is not a two-computer/WAN/NAT/TURN/P2P test. The screen input is synthetic BGRA, not Windows Graphics Capture, an X11 picker, or a physical screen. The native desktop GUI, authenticated application signaling/who-is-allowed-to-join checks, physical Windows devices, app process audio, anti-cheat compatibility, hardware codecs, E2EE and performance remain separate gates. The test deliberately does not relax the native binary redistribution block.

## Reproduction

Run `.github/workflows/two-peer-media-lab.yml` through a relevant same-repository ordinary pull request, its designated historical `media-network-evidence-20261228` branch, or the unchanged main-push CI caller. It fetches and SHA-256-checks exactly the same pinned Linux WebRTC, Chromium Clang and LiveKit 1.14.1 archives as the existing SFU lab before isolation. In the isolated namespace it runs `scripts/run_two_peer_media_lab.py` using an exact Cargo compiler-artifact from:

```sh
python3 -m unittest discover -s scripts -p 'test_run_two_peer_media_lab.py'
cargo test -p relayhush-media --features sfu --locked --test two_peer_media --no-run --message-format=json
```

The Python unit tests intentionally verify that local-only/wrong tones, silence in lieu of active remote PCM, audible peer during mute and truncated capture cannot be accepted. The real hosted runtime proof requires all fixed markers, including `TWO_PEER_MEDIA_PASS`. Offline passing alone does not count.

Official references: [LiveKit Rust SDK 0.15.0 PlatformAudio](https://docs.rs/livekit/0.15.0/livekit/struct.PlatformAudio.html), [LiveKit scoped grants](https://docs.livekit.io/frontends/reference/tokens-grants/), [LiveKit screen sharing](https://docs.livekit.io/transport/media/screenshare/), [PulseAudio module-null-sink, module-remap-source and private native protocol](https://wiki.freedesktop.org/Software/PulseAudio/Documentation/User/Modules/), [isolated prior SFU lab](SFU-LOOPBACK-LAB.md).

## First actual hosted result — 2026-12-28

[Hosted GitHub Actions run 52242757453](https://github.com/paintdrip/relayhush/actions/runs/52242757453), job `161555788981`, commit `729237897d402cefed0912bc5f54d5fd3c635c46`, passed the actual native build and isolated two-peer execution. Independently fetched job log shows:

```text
TWO_PEER_SFU_READY
TWO_PEER_PRIVATE_VIRTUAL_ENDPOINTS_READY
TWO_PEER_DUPLEX_VIRTUAL_VOICE_VERIFIED
TWO_PEER_MUTE_VERIFIED
TWO_PEER_SELECTOR_REACTIVATION_VERIFIED
TWO_PEER_CHANGING_ENCODED_SCREEN_AND_STOP_VERIFIED
TWO_PEER_CLEAN_REJOIN_VERIFIED
TWO_PEER_MEDIA_PASS (isolated same-host, two processes; virtual audio and synthetic screen; teardown complete)
```

The first successful attempt finished at 06:53:33 UTC. All claims remain limited to the virtual/synthetic production-adapter scope described above. The later private-DBus hardening keeps system/session DBus addresses explicitly directed at absent private socket paths; it requires a fresh run, not an assumption that the first run covers the later source revision. In the restricted Dot cloud shell a separate private PulseAudio readiness attempt could not open UNIX sockets (`Operation not permitted`), consistent with the earlier network lab restriction. Hosted runner results, not this blocked local attempt, establish the media proof.

The hardened exact commit `c66940f88d9c5897206523666a82e61441c6d691` independently passed again on [run 52243420884](https://github.com/paintdrip/relayhush/actions/runs/52243420884), job `161557914938`, on 2026-12-28 at 06:58:51 UTC. Native test compile, repository Rustfmt, strict Clippy for the new integration test, all preparation tests, and all eight final stage markers were fetched and checked. Both the original and the private-DBus-isolated rerun succeeded.

## Additional regression for a static shared window

Windows WGC and SFU transport are independently tested. Between them the desktop
keeps just the newest pending captured frame: hitting a frame-rate limit or a
negative SDK submission result must not consume the last repaint. An inactive,
stopped or replaced selection cannot submit its queued pixels. The two-peer
test additionally requires the receiver to decode a distinct final green frame
generated only once, immediately after a red baseline, with no later source
callbacks. The new fixed successful-run marker is
`TWO_PEER_FINAL_SINGLE_REPAINT_DECODED_NO_NEW_CAPTURE_CALLBACK`. Earlier runs
pre-date this assertion. The network input is still intentionally generated,
not a physical Windows monitor.

[Native video-source API at the pinned LiveKit SDK](https://github.com/livekit/rust-sdks/blob/ae1248c55a7c42d5f0abc403f87a3b35e1ef3bb6/libwebrtc/src/video_source.rs) returns a boolean per submitted frame; a refused final frame must not be discarded by the desktop sender.

[Verified actual two-process run 52247368060](https://github.com/paintdrip/relayhush/actions/runs/52247368060), source revision `1cdc08226620cbe78ea841e7cf0e08b1efd7c61c`: the receiver decoded that one final repaint at 07:27:05 UTC after the publisher stopped receiving capture callbacks. Both directions of voice, mute, device selection, stop and clean rejoin passed in the same run.

## Premerge coverage (2027-01-02)

The actual production runtime failed after merge on [8bae82b, two-peer job
164874593608](https://github.com/paintdrip/relayhush/actions/runs/53240557015/job/164874593608),
and its [control-authorized sibling job
164874593969](https://github.com/paintdrip/relayhush/actions/runs/53240557015/job/164874593969)
also failed the private runtime step. These results remain red. Relevant
media/desktop voice and fixture/own-workflow changes now trigger both existing
labs on ordinary `pull_request`, not `pull_request_target`. Both require
the actual PR head repository to be `paintdrip/relayhush`; a fork PR or
missing head repository skips these two heavy jobs even though its base is
Relayhush. The authorized
lab additionally watches server changes. The same pinned SDK, test executable,
no-uplink namespace, read-only permissions, no secrets and no artifact upload
remain. The original historical push and main-push reusable callers remain
unchanged. [GitHub event and path
filters](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax#onpushpull_requestpull_request_targetpathspaths-ignore).

The local regression `python3 -B -m unittest discover -s scripts -p
'test_media_pr_workflow_contract.py'` verifies the premerge trigger and
historical baseline bytes (after removing only the reviewed new PR clauses);
it does not verify video transport or replace the live jobs. In case of a
deliberate later lab change, independently review the production lab and
update that baseline explicitly. Require a real hosted result on the affected
PR before merge; no later source or license approval follows from this trigger
change.
