## Relayhush 0.1.0-alpha.2

Native Rust desktop and self-hosted server for private gaming groups. This is a **development prerelease**: not a finished Discord alternative or production service.

### What's new
- Redesigned native workspace: space rail, clear text/voice channel navigation, message avatars, readable composer, new sign-in fields and organized settings.
- English/Russian interface selection and persisted non-secret preference, including localized platform HUD. User/server-generated text remains as authored.
- Windows x64 update discovery from the official GitHub alpha channel, strict version and build flavor selection, explicit download, progress/cancel/error states, bounded SHA-256 and ZIP verification. **Unsigned packages are never installed or executed by the application**; the verified archive is available for manual installation and backup/rollback. Linux automatic update discovery is not supported. Alpha.1 must be manually upgraded once.

### Available downloads
- **Windows x64 text-only preview**: portable desktop + server; private spaces, invites, text channels, friends and DMs. Includes audited third-party notices and PE dependency inventory. No native voice, streaming, process audio or call overlay in this executable. Unsigned; physical clean Windows installation remains untested.
- **Complete source**: includes the separately compiled optional native WebRTC voice implementation, P2P consent/relay policy, SFU, Windows selected capture, quality adaptation, process audio, Media Foundation probe and non-injecting HUD. Source build instructions and limitations in README.
- **SHA256SUMS.txt**: checksums for both custom ZIP assets. GitHub also supplies its standard source snapshots.

### Validation scope
Publication additionally requires official GitHub keyless provenance verification of the exact source ZIP, Windows ZIP and checksum manifest, pinned to main, workflow and commit. This is separate from Windows Authenticode signing and the desktop does not yet verify or apply attestations itself. See docs/UPDATE-PROVENANCE.md.

Publication requires Linux and Windows default-feature tests, strict Clippy and full native voice-feature checks; deterministic updater fixtures exercise version/flavor selection, digest and archive rejection, cancellation/rollback of staging. The separately packaged Windows text executables must pass x64 PE/linkage checks, exact dependency notice collection and actual local executable HTTP smoke. Historical alpha.1 isolated hosted same-host two-client SFU Opus transport succeeded (run 51823143265); this is not a WAN or physical device test. Actual native GUI captures in source docs show the text interface using fictional local data.

Physical Windows audio/video and GPUs, NAT/TURN/SFU across separate networks, real game overlay and resource/latency goals remain unverified. Native media binary upload is blocked because the pinned SDK statically incorporates LGPL FFmpeg and distribution requires additional compliance work; see docs/THIRD_PARTY.md. Hardware-only encode is not yet enabled. Application data and text are server-readable, group E2EE is not implemented. Run only a controlled local development instance.
