# Changelog

## Unreleased · member UX and private chat
- Native Windows icon, clearer sign-in, stable empty/loading states, readable buttons and settings, explicit editable hotkeys, softer local call feedback.
- PNG crop before upload, self-service display name, group-owned pins and exact text copying in compact message actions, paperclip/Ctrl+V screenshot attachments with explicit preview, and human-readable local time. Legacy reaction records and endpoint remain compatible but invisible in the current client.
- Explicit screen-source selection, focused stream viewer, and friends-only bounded presence. See [the verification map](docs/2027-01-02-UX-ACCEPTANCE-RU.md) for platform scope and remaining acceptance checks.
- Fixed a reproducible native GPUI call-dock panic: call controls registered two hover styles when joining a room or starting a direct call. Runtime WAN and end-user installer verification remain separate.
- Voice notes and speech-to-text are **not shipped**: no recording controls or ASR service were included without a demonstrated resource budget.

## 0.2.0.2 · maintainer Windows build
- [Published tag and release notes](https://github.com/paintdrip/relayhush/releases/tag/v0.2.0.2) separately provide an unsigned x64 installer and checksum. This release predates the new UX.

## 0.2.0 — 2026-12-31 · source release

- Extract the [source ZIP](https://github.com/paintdrip/relayhush/releases/download/v0.2.0/relayhush-0.2.0-source.zip) and open `SETUP-VOICE-WINDOWS.cmd` to build the GPUI client locally. The new **Проверить и открыть** action verifies and launches an existing build without downloading the SDK again.
- The source wizard uses the stock SDK without the custom per-track gain bridge. This release excludes native binaries and packaged updates.
- [Windows stock rehearsal](https://github.com/paintdrip/relayhush/actions/runs/52939758845/job/163904403260) passed duplex Opus, changing VP8 frames, revocation and review-material integrity. Physical headset acceptance remains open.

### GPUI and voice changes

- Corrected the connected voice-room state and added the real participant-view screenshot after verified default-device duplex. Updated the public product README and four actual GPUI showcase windows
  from [0c27637's verified private workbench](docs/gpui-screens/README.md);
  no generated/mock image, old egui presentation or fictitious download.
- [e0ffbfa real default/named GUI rejoin](https://github.com/paintdrip/relayhush/actions/runs/52709754071)
  and [the full unchanged numeric/speech/voice-stream matrix](https://github.com/paintdrip/relayhush/actions/runs/52709754177)
  passed. The bounded SFU drain completes multiple healthy old removals in a
  single explicit rejoin; failing/remnant obligations still deny admission.
  Older failed carriers remain recorded, and physical/WAN remains separate.
- Repeated [three-peer gateway replay/eviction](https://github.com/paintdrip/relayhush/actions/runs/52709747457),
  [actual contained Windows transport](https://github.com/paintdrip/relayhush/actions/runs/52709747440),
  [historical text notice scope](https://github.com/paintdrip/relayhush/actions/runs/52709754112)
  and [the source helper](https://github.com/paintdrip/relayhush/actions/runs/52711703155)
  passed. The explicit text-only build cannot initialize native SFU; the native
  server requires its normal gateway feature.
- Prepared an unactivated, separately permission-gated source/text rights review
  contract with complete map/RSP and original legal text material, independent
  shader/compiler reproduction and exact attested toolchain intake. Neither
  the new reserved refs nor native release assets exist. [Design](docs/superpowers/specs/2026-12-30-native-rights-review-design.md).

- Server-side SFU privacy remediation after independent audit: unique lease
  identity, explicit authorization at the public signaling gateway on
  connect/reconnect, durable transport revocation and exact participant-only
  removal/readback, automatic expiry/startup cleanup. No intentional room
  teardown for normal departure. Stable account-scoped local mix survives the
  fresh session identity. [Design and open actual tests](docs/superpowers/plans/2026-12-30-sfu-revocation-gateway.md).
- [Frozen 675b806 diagnostic](https://github.com/paintdrip/relayhush/actions/runs/52702081165/job/163103670258)
  stopped before SDK build at MSVC linker help exit 1100. No native file or
  rights approval exported; that ref is immutable and must not be rerun.

- The actual member headset build passed native default/named and relay-only DM calls, original group mix and screen checks, separate local stream/voice levels and three quiet quarter-level speech turns. One cold virtual monitor missed part of the first utterance; fix recorder readiness before the Listen click, retaining the original full match and requiring all thirds. [Exact run and remaining recheck](docs/GPUI-GROUP-VOICE-DIAGNOSIS.md#exact-e6f7bd9-headset-media-and-real-measurement-timing).

- Headset-first member voice: native device tracks request echo cancellation and automatic gain off, noise suppression on, fixed system input level, with readback from the same WebRTC factory before the microphone transmits. The Settings page tells members to use headphones. No speaker-mode promise.

- The Windows contained-transport host verifies numeric fractions on Windows PowerShell 5.1 and PowerShell 7 without changing amplitude, packet, isolation or identity requirements. [Reproduced reader difference](docs/WINDOWS-CONTAINED-TRANSPORT.md#host-json-reader-a-measured-fraction-is-still-a-number); not a voice-release clearance.

- The explicitly shared application now supplies exact stereo 10 ms frames with no second SDK buffer or duplicate buffer copy on the member path. The sender rechecks the original 100 ms frame deadline and selected process state before native submission. A delayed or failed old source cannot cancel a new selection; the real microphone's processing, local faders and release gates did not change.
- [Paired resource measurements](docs/benchmarks/GPUI-NATIVE-WAKE-RU.md): the diagnostic Windows EXE was 2.62 MiB smaller on both hosted images. Resident and committed memory, CPU and the Linux two-member workload are listed separately.

- The ordinary GPUI client no longer runs an invisible egui frame for every worker wake or keeps an extra egui texture for an authorized avatar. The legacy fallback retains its own behavior. This skips redundant work, not a voice-release fix.

- Two-member SFU verification identifies the original consent stage, receiver and per-second audio measures when an unchanged duplex or silence check fails. No new capture, retry, DSP change or release inference.

- On platforms where GPUI cannot confirm clipboard ownership, an explicit **Copy again** restores the same one-use group invitation without reading the clipboard. The next friend can still get a distinct link. Windows continues to use its verifiable Unicode transfer and separate busy-clipboard retry.

- Windows now keeps a one-use invitation on a failed clipboard write; only actual OS acceptance retires it. No-call device guidance and action notices expose the same text to screen readers. A held private clipboard is a required negative control.

- The visible Voice and audio row now works before sign-in and returns to Settings. The game HUD differentiates microphone-only mute from global sound-off, including when sharing; its privacy preference still hides both sharing states.

- Group-audio verification now keeps a smaller private buffer without relaxing its fixed-window, clock, speech or level bounds. A real Windows control checks a second invitation without requiring either friend to configure a server. No microphone-processing change or release is implied.

- Group owners can copy a separate one-use invitation for each friend without switching conversations. The previously copied link still works once; clipboard access alone never sends an invitation or signs anyone in.

- Added an independent full-window group speech check alongside, not instead of, the original cold and prearmed scenarios. It verifies source, permitted listeners, silence, all thirds and relative gain on three real GPUI processes with synthetic devices. It does not change call processing or clear the outstanding tone, device, rights or release gates.

- GPUI lets members explicitly verify the publisher of their already downloaded update without downloading the package twice. Stable ZIP/MSI and historical text now share one truthful verifier eligibility rule; integrity-only files no longer prompt installation. No stable delivery or automatic apply is implied.

- The closed Windows candidate route now verifies the GPUI source, all three explicitly modified upstream crates and the real rather than ANSI-decorated Cargo features. It refuses to mistake the old egui graph or an intermediate media proof for the complete client, and requires exact reviewer decisions and native tests before any packaging. No new release or binary is available.

- Ordinary `cargo run -p relayhush-desktop` now opens the real GPUI member interface. Native two-person calling uses the standard `voice` feature, while the historical egui fixtures and text package opt out explicitly. The source change does not add a downloadable installer or start a microphone.

- Added a separately pinned GPUI Windows source alternative that no longer needs `seahash` for optional clipboard metadata. It leaves normal plain-text behavior and the protected acceptance policy intact; the prepared-app test checks Cyrillic, accents and emoji through native clipboard and authenticated chat. A second source consumer compares the real upstream archive, all original legal text and both complete manifests before building. It never approves the linked program. Nothing is distributed by this diagnostic.

- The Windows source-wizard smoke now distinguishes observing the actual member interface from a successful clean close. A separate same-file virtual-output control found a delayed recorder start even with no WebRTC or member app; earlier audio failures remain recorded.

- The Windows developer source wizard now selects the GPUI/D3D11 voice client by default, rejects a stale text/egui build, and holds the verified client and server files until launch or a new operation. The old DX12 lab is explicitly separate. Ordinary members still have no published 0.2.0 installer; the README puts the actual text-only Windows download first.

- On an explicit group hearing resume only, request full-volume ordinary microphone forwarding without waiting for the newly attached remote track to request it a second time. The GPUI dock distinguishes a still-missing selected voice from a connected room. No changes to microphone consent, reduced-volume tracks, screen audio or other listeners. The original received-audio gates remain required.

- Fixed a GPUI consent bug: the ordinary download button no longer requests the temporary GitHub publisher helper. Corner state/version, package progress, optional publisher verification and format-specific manual steps are now distinct. An unmarked developer binary no longer advertises a startup check it cannot perform.

- Separate same-recording speech shape from the independent OS arrival times of each private fixture reader. A low whole-phrase score or failed gain interval remains a failure. Windows whole-machine CPU sampling now uses the OS logical-processor count and a longer hosted signed-in sample.

- GPUI mixer controls remain in the native accessibility tree while the media worker confirms a change. Specific member/lane labels, keyboard focus and screen-reader range actions do not alter global deafen or other listeners. A [three-window stock diagnostic](docs/GPUI-GROUP-VOICE-DIAGNOSIS.md) independently passed 19 speech turns but still caught simultaneous lower carrier levels at two receivers.

- Slow RTC statistics no longer hold up the actual call-control or frame loop. Only one read is pending; stale source/session values and failed reads cannot reuse old quality or speaking indicators. Device and WAN acceptance are unchanged.

- A participant's local voice/stream fader no longer revisits unrelated publications or sends a new subscribe for a wanted attached track. Mute, deafen, stop and explicit opt-in still have independent fail-closed paths. [Two different outstanding group-audio failures](docs/GPUI-GROUP-VOICE-DIAGNOSIS.md) are not treated as resolved by this change.

- Shortcut recording uses its own GPUI key context and keeps focus on its row. Windows automation found that cancelling a duplicate chord previously navigated away from Settings. The [Russian development report](docs/V020-USER-REPORT-RU.md) distinguishes working three-member speech turns from the still-failing carrier test.

- Added a one-click **My profile** pane for member photos, with a compact Settings fallback. File selection remains local until explicit upload. The two-window DM relay has both a fully passed run and earlier failed resume checks; actual remote avatar replacement/deletion and unauthorized denial passed.
- Contact actions now distinguish opening a specific friend’s DM from an existing sidebar conversation, including accounts with identical display names. An uninterrupted six-cycle mixer run and conflicting failing runs are documented separately; no new native binary is released.
- Profile photos and initials now have separate localized accessible names, including in the friend list. The original README mark follows the actual Gruvbox dark/light colors instead of the previous mint artwork.

- Preferences now retain a consistent full-height hit target and aligned values/keycaps, instead of compressing to a single line on small viewports. Windows screen sharing labels the actual Auto/480p/720p ceiling before preview.

- GPUI ordinary Linux client verified end to end for actual two-way sound, real independently selected devices and independently measured per-peer voice/stream gain. [Methods, 20-second footprint and limits](docs/GPUI-VERIFICATION.md).
- Fixed a native accessibility-tree collision when navigation and the conversation header both read “Разговоры”. An owner capability now separates group visibility from invitation/channel administration. [Evidence, including the actual first-run pixels](docs/GPUI-VERIFICATION.md).
- Source only: full member/space contact controls, reduced-motion native feedback and a 126-source GPUI inventory, not a final Windows license or hardware clearance.

- GPUI source: guarded local/remote screen frames, per-user voice and stream volume/mute, and explicit process-track sharing/listening. No stable release or physical-media proof is implied.

- GPUI: assistive technology now activates the call-sound preference by its own name, not a coordinate in a scrolled panel; repeated stale actions do not invert it again.
- GPUI: permission-scoped profile pictures, independent global shortcut editor, feedback toggle, responsive navigation and preserved chat drafts.


- Native GPUI window over the same authenticated chat and consent-gated call services, invite-first sign-in, compact room rail, adaptive navigation and Gruvbox themes.
- Windows tests now decode the multilingual README as UTF-8 and cancel update checks before examining installation metadata. Packaging / physical media checks still apply to exact final bytes.

### Invitations, calls and platform support

- Member onboarding takes a one-use private invitation and a display name. Windows users can explicitly remember their own login in Credential Manager. Operators, not each member, configure private relay credentials.
- The [two actual graphical clients](https://github.com/paintdrip/relayhush/actions/runs/52268020266) exchanged distinct remote signals; [private DM relay](https://github.com/paintdrip/relayhush/actions/runs/52268020242), separate three-participant SFU, selected native capture, per-action local audio feedback and Windows global shortcuts have independent scoped evidence.
- A keyboard-accessible native Gruvbox workbench with dark/light and Russian/English. Private per-identity avatars synchronize to other allowed users.
- Packaged Windows clients now recognize stable MSI vs portable upgrades; [read-only MSI verification](https://github.com/paintdrip/relayhush/actions/runs/52272688909) rejects a differently versioned, different-family, non-x64 or misidentified package. Historical dev builds never silently become a member installation.
- [Windows installer lifecycle](https://github.com/paintdrip/relayhush/actions/runs/52272305714) was verified with harmless fixture files, not a distributable voice client. On two Windows Server images standard users could launch/relaunch both portable versions, while MSI was refused by the hosted enterprise policy; no policy edits. The runner account tested actual MSI upgrade, rollback from a failed update and profile-preserving uninstall.
- Not a download announcement: exact clean codec/renderer build, final redistributable package with licenses, subscriber mix, full combined UX and final release proof remain gates. [Tracking checklist](docs/superpowers/plans/2026-12-28-v020-release.md).

## Unpublished 0.1.0-alpha.3 development history

- Authenticated private TURN conversations, actual two- and three-client SFU audio and remote screen delivery tested in isolated hosted virtual devices. Explicit microphone, output, screen and friend-revocation paths; final-frame fix.
- Redesigned native desktop with Russian-first and English UI, persistent dark/light appearance, separate background Windows mic/deafen shortcuts and four original local sounds.
- Private profile avatars with peer-visible changes/reset; original outline icon family, focus/hover transitions, true-pending skeletons and persistent reduced-motion option.
- Double-click source-build wizard for Windows: offline prerequisites, explicit network permission, private compilation, bounded local log and separate verification/launch.
- Source-built voice user path on Windows and a separately audited portable text-only ZIP. Stable/physical/stock-linked native binary gates remain open. [Detailed acceptance and setup](docs/ALPHA-3-REPORT-RU.md).

## 0.1.0-alpha.1 (development alpha, 2026-12-25)

- Native Rust desktop, real HTTP private spaces, SQLite persistence, invitation and bearer authentication.
- Optional native WebRTC voice via separately selected SFU or private relay/direct peer route. Explicit consent with per-peer route generation, scoped time-limited leases, bounded RTC operations and fail-closed intent cancellation.
- Windows WGC pre-bound source and own-window HUD preview, selected-only software screen transport and explicit remote viewing with bounded frames. Independent cancellation guards. No hardware-encoding or performance claim.
- Native synthetic PCM/video source/sink tests, two real TCP control clients, server and policy regressions, strict lint, Windows-platform cross-check. Real SFU connection failed in restricted loopback lab because netlink startup is denied; Windows physical and WAN acceptance are not complete.
- No production release, signed update or public deployment. See docs/ACCEPTANCE.md and docs/RELEASE-GATE.md.

### Expanded alpha checkpoint
- Exact-ID friends and direct messages, accept/revoke/block, distinct text and voice channels; existing SQLite migration preserved history. DMs peer-only while SFU eviction unavailable.
- Real RTC quality plans/observations and same-source republish; explicit Windows Media Foundation probe, strict hardware-only refused unless supported and measured, CPU fallback capped 720p30. Separate consented Windows process tree audio and explicit remote app-audio subscription, bounded queues.
- Configurable global Windows hotkeys and PTT transitions, actual call HUD and hide/position preferences, nonsecret UI preference persistence, background operation and explicit stop safeguards.
- Final expanded verification 73 native all-feature tests, one ignored network lab; strict lint; native voice available as source; separate Windows text-only preview requires hosted package gate.

### Published alpha and later verified SFU lab
- Public prerelease with complete original source and audited Windows x64 text-only portable ZIP, no public voice SDK binary, no signed updater. All hosted Windows/Linux CI green; independent public checksum and notice verification in [release record](docs/RELEASE-RECORD.md).
- Later [same-host synthetic actual compressed Opus SFU lab](docs/SFU-LOOPBACK-LAB.md) passed, added separate workflow and reproducible test; no modification of the released tag/assets, no physical or WAN testing claim.
