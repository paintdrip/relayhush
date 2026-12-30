# Native desktop usability iteration

Goal: make it immediately clear where to talk, whom to contact, how to start a call, and whether audio/screen transmission is active. Preserve the existing native egui renderer, server APIs, media consent and authorization.

Approaches considered: cosmetic recolor (insufficient because the initials rail and settings are confusing); web shell (rejected because native footprint is a project goal); one named navigation sidebar and context-specific controls (selected). The signed-out view retains token privacy. No invented online presence or working media capability.

- Named groups, text/voice channels and DMs in one sidebar; visible add/join and contacts buttons. Hide sidebar voluntarily for narrow windows. Current conversation and active call remain independent.
- Call toolbar states the actual destination; peer/SFU descriptions remain explicit. Show screen settings shortcut only for a connected SFU call on Windows; use the existing preview/Share consent path. A text-only build states its limits.
- Settings pages: Account & appearance, Voice, Screen, Updates. Call dock opens Screen directly, without scrolling through device or TURN configuration. Leaving the Screen page hides local preview and remote view, while existing explicit sharing continues. Leaving settings uses the original cleanup.
- Friend rows prioritize messaging, put remove/block under a menu, and disclose pending requests; do not imply presence.
- Improve neutral cool slate palette, soft card treatment, mint accent, contrast and readable layout. Native widgets remain keyboard-focusable; user content unchanged in RU and EN.

References for pinned egui 0.31.1: [SidePanel](https://docs.rs/egui/0.31.1/egui/containers/panel/struct.SidePanel.html), [ScrollArea](https://docs.rs/egui/0.31.1/egui/containers/scroll_area/struct.ScrollArea.html), [Button](https://docs.rs/egui/0.31.1/egui/widgets/button/struct.Button.html), [eframe NativeOptions](https://docs.rs/eframe/0.31.1/eframe/struct.NativeOptions.html).

Implementation plan: test responsive layout policy and palette contrast; implement navigation and call actions in main.rs and layout tokens in theme.rs; make focused settings tabs and contacts; run formatting, workspace tests/lint and isolated native Xvfb capture. Record limitations separately.


### Appearance preferences
Only a fresh profile or an older one without a saved language starts in Russian.
Existing explicit English/Russian and light/dark settings are preserved. In Settings
→ Account & appearance the languages are shown by their own names (English / Русский)
and both Light and Dark are explicit choices. They apply immediately to windows,
dialogs, text and controls and are flushed into the non-secret native preferences.
The login has the compact language switch for users who cannot read the default.
Tests cover serializer migration, both palettes, identity-independent restart and
minimum 4.5:1 normal text contrast. See [eframe persistence](https://docs.rs/eframe/0.31.1/eframe/trait.Storage.html).
