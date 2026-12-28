# Native outline icons and motion

`crates/desktop/src/icons.rs` defines original 24-unit rounded outline geometry, rendered as cached 64px alpha masks at 16 logical px. Real egui image-and-text buttons retain labels and accessibility, with palette tint and shape differences for muted/deafened/stopped states. No new fonts, artwork or dependencies. `motion.rs` adds 120ms interaction transitions and a pending-only 80ms repaint interval. The Appearance option Reduce motion is saved with the existing preferences (older files default to false). Reduced motion retains static loading indicators and focus outlines. Existing content remains visible during refresh; empty contacts and the selected empty conversation get bounded skeletons only during their actual request.

Verification: `cargo test -p relayhush-desktop --locked`, `cargo clippy --workspace --all-targets --locked -- -D warnings`, and the branch-only `desktop-outline-ux-lab` (native feature check and real X11 desktop capture, actual isolated server with one short delayed message response). Visual artifacts include signed-in chat, loading, dark/light settings and compact 125% Linux virtual DPI; these are not physical Windows DPI or game FPS evidence. No native codec executable is distributed.

Pinned egui documentation: [Button 0.31.1](https://docs.rs/egui/0.31.1/egui/widgets/struct.Button.html), [Context 0.31.1](https://docs.rs/egui/0.31.1/egui/struct.Context.html).

[Native feature and desktop verification](https://github.com/paintdrip/relayhush/actions/runs/52260409371) ([16 synthetic-account screenshots](https://github.com/paintdrip/relayhush/actions/runs/52260409371/artifacts/18035104004); Actions artifact retention is limited).

**Integrated avatars + icons:** [native desktop run 52261873130](https://github.com/paintdrip/relayhush/actions/runs/52261873130), downloaded Actions archive SHA-256 `55066e95d167f80a0238d463cee07e16640966885a829e01b776b53dab75dcb9`. Unedited fictional-account frames (no credentials or real people):
- [alpha3-outline-chat.png](screenshots/alpha3-outline-chat.png), SHA-256 `17a09c790fa341b72a12538dbabff44ad42b9cac2f6d8db671d5cf10d8eaa422`.
- [alpha3-outline-settings-light.png](screenshots/alpha3-outline-settings-light.png), SHA-256 `6780403278eeaad564b6f30ce8e1b44bc80b4ed4ea3b22711172702c2bfa10c0`.
- [alpha3-outline-loading.png](screenshots/alpha3-outline-loading.png), SHA-256 `5be3121032ab643f2bfec0bd219ebdc988d118dc73b3a91fcc3be57166665176`.
