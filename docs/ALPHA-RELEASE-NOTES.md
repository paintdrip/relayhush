## Relayhush 0.1.0-alpha.1

Native Rust desktop and self-hosted server for private gaming groups. This is a **development prerelease**, not a finished Discord alternative or production service.

### Available downloads
- **Windows x64 text-only preview**: portable desktop + server; private spaces, invites, text channels, friends and DMs. Includes reviewed third-party notices and PE dependency inventory. No native voice, streaming, process audio or call overlay in this executable. Unsigned; clean physical Windows installation remains untested.
- **Complete source**: includes the separately compiled optional native WebRTC voice implementation, P2P consent/relay policy, SFU, Windows selected capture, quality adaptation, process audio, Media Foundation probe and non-injecting HUD. Source build instructions and limitations in README.
- **SHA256SUMS.txt**: checksums for both custom ZIP assets. GitHub also supplies its standard source snapshots.

### Validation scope
CI requires Linux and Windows default-feature tests, strict Clippy and full native voice-feature checks; native non-network media tests cover synthetic source/sink behavior. The separately packaged Windows text executables also pass x64 PE/linkage checks, exact dependency notice collection and actual local executable HTTP smoke. Real SFU compressed network lab is intentionally ignored by default; the isolated environment's attempted local SFU startup failed due to a netlink policy. Physical Windows audio/video and GPUs, NAT/TURN/SFU across separate networks, real game overlay and resource/latency goals are not verified. No stable release or signed updater.

Native media binary upload is blocked because the pinned SDK statically incorporates LGPL FFmpeg and distribution requires additional compliance work; see `docs/THIRD_PARTY.md`. Hardware-only encode is not yet enabled. Application data and text are server-readable, group E2EE is not implemented. Run only a controlled local development instance.
