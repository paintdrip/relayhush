# Relayhush design system — Gruvbox workbench

## GPUI member interface

The Windows voice branch uses a responsive call grid with round profile photos,
explicit microphone state on the local tile and a centered active call dock.
The 52 px idle dock expands to 66 px while active. Keep chat accessible when
the same conversation supports text. The audio page offers an input picker,
a bounded local level check and the confirmed active selection during a call.

In text history, use a small always-visible ⋯ disclosure beside the local timestamp for actions, not permanent toolbars under every message. The current client hides historical reactions without changing their protocol or storage. Copy/owner pin actions are shown only for the one expanded row. Put a labeled paperclip icon beside the composer and keep Ctrl+V for focused text/image paste with explicit image preview and Send. A real pin appears as a compact two-line amber-accent bar directly below the chat heading: one pin icon, short text/Photo and small count. The primary action jumps to the actual history row; the count opens a compact scoped list. An older pinned item is opened only through an explicit authorized bounded context request, with Back to latest; ordinary refresh never jumps. No empty pin button or decorative duplicate message cards.

In Settings, **Voice and audio** is a local-preferences page even before the first invitation. Back and Escape return to Settings. In the opt-in game HUD, microphone-only mute and global sound-off have distinct short labels; the combined sharing status still respects hide-while-sharing.

A conversation gets one owner action for invitations: **Invite → Copy invitation → Invite**. After copying, a short status explains how to invite the next person. Do not add a sharing panel, automatically request another code, or expose a private link in status text. Each action keeps the same position in both languages and themes.
64 logical px space rail, 226 px channel pane, 56 px conversation header, 42 px native text inputs and 52 px anchored call dock. Below 760 logical pixels, the user switches between navigation and conversation rather than shrinking the editor away. Only actual account, room, participant, message and operation state is rendered. The [GPUI migration](docs/GPUI-WORKBENCH.md) retains the Gruvbox palette, using one amber action and 14–15 px control / message type. Do not copy Discord assets or use the previous egui screenshots as GPUI evidence.

The update corner names the actual version, never a generic promotional badge. One short status, one primary action and a separate quiet publisher section distinguish downloading a package from running a temporary verifier. Hide controls with no channel; show real byte progress only for the active job. Keep both languages and narrow layouts scrollable.

After a group member turns listening back on, the dock uses a quiet amber text state only while an actual permitted voice subscription is still detached. The microphone remains a separate explicit action. Neither a green connection dot nor an attachment asserts that speech reached a physical headset.

## Product and usage
Relayhush is a native private communication tool for small gaming groups.
A person uses it beside a running game: read a channel, message a friend,
join/leave voice, reliably see mic/screen state, and return to the game.
This is **Operate** mode: quiet precision, not a marketing dashboard. It must
stay useful at 760 logical pixels and on wide desktop monitors, in RU/EN and
both themes. The brief pins the Gruvbox workbench world and first surface.

The wordmark uses the same parchment, charcoal and amber theme tokens as the workbench, including GitHub’s light appearance. It is an original relay pulse, not a copied service logo. Avatars expose distinct named photo/initials states through stable per-placement identities, following the [GPUI accessibility interface](https://gpui.rs/docs/app/accessibility/); screen readers need not infer whether a profile photo is present from its colors.

The two participant faders mean “on my computer”: lowering a friend's voice must not subscribe again, change a video, or resubmit the stream lane. A repeated edit after a failed native apply may reconcile both local audio lanes; it still cannot authorize a screen or start the microphone.

## Critique of the incumbent actual native screenshots
The earlier verified dark/light images in `docs/screenshots/` show useful
labels, but equal rounded controls make the high-priority action hard to scan;
the bright Contacts block competes with the selected chat on every screen;
large chrome and over-wide sidebar consume working space; oversized centered
welcome graphics and an eyebrow/title pair duplicate navigation context;
the composer is a floating card instead of a working editor row. Settings
uses both an outline and heavy shadow. Keep the actual permission/capability
labels, matching identities and tested chat/voice flows; replace the visual
world, not the functionality.

## Direction chosen
A compact, warm **workbench** inspired by Gruvbox's legibility during long
desktop sessions. No imitation of an IDE command-line costume: native text,
labelled outline icons, understandable conversation hierarchy, and normal
system controls. Distinct from a default dark gaming UI and from warm
marketing cards. Accent belongs to the current selection and meaningful action;
one solid amber CTA per context. Secondary navigation is flat.

Wide layout:
```
[ menu · Relayhush ] [ current workspace ]        [ update · Settings ]
+--------------------+----------------------------------------------+
| Contacts           | group / channel       context · Invite       |
| New group · Join   |----------------------------------------------|
| Groups             | avatar  Author  11:24 UTC                     |
|   Night Crew       |         Actual message, limited measure       |
| Text channels      |                                              |
|   # general       >|                                              |
| Voice channels     |                                              |
| Direct messages    |----------------------------------------------|
|   Jules            | [ compact message editor             ] Send  |
| avatar · account   |                                              |
+--------------------+----------------------------------------------+
[ Call status · controls, or truthful text-only capability warning  ]
```
Narrow: use a 224pt navigation width (or explicit menu collapse), retain the
composer and call strip; below the composer threshold stack editor/send.
No horizontal overflow, no clipped primary actions. Keep explicit
keyboard focus and existing reduced-motion behavior.

## Tokens
- Dark content #282828, secondary panel #3c3836, warm rail #32302f,
  raised #504945, selected #454033, foreground #ebdbb2, muted #d5c4a1.
- Light content #fbf1c7, panel #ebdbb2, raised #f2e5bc, selected #d5c4a1,
  foreground #3c3836, muted #504945.
- Primary amber fill #d79921 with #282828 label; selection/focus text
  #fabd2f on dark and dark amber/orange #7c3600 on light. Brand orange
  #d65d0e, muted olive #98971a (decorative/state vocabulary, never status
  by color alone). Dedicated accessible danger text in each theme.
- Type: existing embedded native egui proportional family with Cyrillic
  coverage; 12 timestamps, 13 secondary labels, 15 controls/body, 22 section headings,
  21 conversation title, 26 welcome. No external fonts or fake monospace
  decoration. Restrict message measure to 720 logical pixels.
- Grid: 4/8pt rhythm, 34pt desktop rows, 34–44pt important
  actions, 20pt optical icon cells with 1.8pt stroke, 4pt radius; contiguous panels, no nested cards or gradients.
  Modal boundaries use a single border, not stacked shadows.
- Feedback: preserve native Button focus/hover/pressed/disabled semantics,
  visible text/shape labels, existing state-aware loading skeleton/reduced
  motion, no additional animation or hidden gestures.

## Product README and showcase

The public README is a Read/Persuade surface, distinct from the in-game
Operate workbench. A short native-Rust/private-group lead, one clear current
download state, a genuine large screenshot and two supporting real theme/
compact images lead into features, requirements and self-hosting. Use the
existing original wordmark/Gruvbox palette, accessible descriptive alt text,
no badge wall, no invented installer, no fake marketing renders or metrics.
Keep technical failure history and full test details linked in the ledger.
The [latest actual screenshots](docs/gpui-screens/README.md) are exact
visually reviewed fixture pixels, never the older egui interface. The
[Impeccable design guidance](https://github.com/pbakaus/impeccable) and
[UI/UX Pro Max guidelines](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill/blob/main/.claude/skills/ui-ux-pro-max/SKILL.md)
inform the restrained hierarchy, real content, consistent grouping and
accessibility. The repository's chosen Gruvbox direction remains authoritative.

## Verification method
Independent contrast assertions across light/dark foreground, secondary,
action and selected surfaces. Actual Xvfb native text client with fictional
accounts, real API chat round trip, both theme switches, wide/narrow,
and collapsed navigation. Inspect captured renders, make a subsequent pass based
on actual defects. State limits honestly: Linux virtual display is not Windows
DPI/renderer, physical media, nor a screen-reader conformance certification.

Method references read directly (official artifacts, no external scripts or
installers executed): [Anthropic frontend-design](
https://github.com/anthropics/skills/blob/main/skills/frontend-design/SKILL.md),
[Impeccable skill](
https://github.com/pbakaus/impeccable/blob/main/.agents/skills/impeccable/SKILL.md)
and [Operate](https://github.com/pbakaus/impeccable/blob/main/.agents/skills/impeccable/reference/operate.md),
[Craft Floor](https://github.com/pbakaus/impeccable/blob/main/.agents/skills/impeccable/reference/craft-floor.md),
[Critique](https://github.com/pbakaus/impeccable/blob/main/.agents/skills/impeccable/reference/critique-rubric.md),
[Polish](https://github.com/pbakaus/impeccable/blob/main/.agents/skills/impeccable/reference/polish.md);
[UI/UX Pro Max skill](
https://github.com/nextlevelbuilder/ui-ux-pro-max-skill/blob/main/.claude/skills/ui-ux-pro-max/SKILL.md),
[Quick Reference](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill/blob/main/.claude/skills/ui-ux-pro-max/references/quick-reference.md)
and [Pro Rules](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill/blob/main/.claude/skills/ui-ux-pro-max/references/pro-rules.md).
The native egui stack is preserved; web/mobile tooling and touch-specific
44pt rules are not claimed as desktop implementation evidence.

UI/UX Pro Max local, read-only search on the verified installed artifact:
`desktop communication productivity compact` (density 8, motion 2) returned
a dense app shell and Flat Design; retain its scan-first structure, not its
generic teal SaaS palette or web-only animation snippets (the user's pinned
Gruvbox world wins). Focus query returned explicit visible keyboard controls
and a 2px contrast indicator; navigation query supported meaningful context
and reserved sticky chrome. We used the existing native egui controls and
applied these recommendations directly, not a web framework.

The Impeccable engine is not available in this subagent session, so its
official written guidance was read and applied manually to the native Xvfb
render/critique/polish passes; no generated design-engine result is implied.

## Native critique → polish, actually run
The [first render pass](https://github.com/paintdrip/relayhush/actions/runs/52275257542) exposed a composer border under the call strip and a clipped compact DM hint. A font/spacing-derived bounded editor and a shorter hint fixed both. The [second pass](https://github.com/paintdrip/relayhush/actions/runs/52277546946) repeated actual EN/RU invitation, account, and chat flows in both themes at 760/1600; the full border and hint were visually checked. [Exact screenshot provenance](docs/screenshots/GRUVBOX-NATIVE-2026-12-28.md).


## Alignment and settings iteration
After the user reviewed the first Gruvbox release candidate, Impeccable
Operate/Critique/Polish and UI/UX Pro Max's UX and icon guidance were applied
again to the real native pixels. The issue was not palette: small glyphs
had uneven optical mass, actions used different insets, there were too many
separate compact group administration buttons, and the settings tabs competed
with their own Close action. UI/UX Pro Max local read-only queries
`icon sizing alignment visual hierarchy desktop spacing settings --domain ux`,
`icon button accessible label --domain icons` and
`settings information architecture progressive disclosure --domain ux`
supported consistent icon cells, stable hover geometry, 4/8 rhythms, visible
semantic labels and progressive disclosure.

The new shell has a 44pt signed-in rail, 34pt native button rows, common
20pt icon masks with centered optical bounds, 15pt body and controls,
16/24pt adaptive conversation gutters and 36pt message/account avatars.
Group administration lives in one named menu without losing Invite, refresh
channels or create-channel actions; refresh groups remains explicit. The
settings panel uses one native close action, fixed vertical named navigation,
and a separate scrollable content area; width and height are bounded to the
actual viewport. Profile file selection remains explicit, Windows gets its
native Choose file action, and manual path entry is progressive disclosure.
Escape still distinguishes settings from shortcut rebinding. No new UI
framework, icon asset dependency or media protocol changes.

[Actual first v2 native render](https://github.com/paintdrip/relayhush/actions/runs/52289677721)
confirmed real synthetic chat and message delivery, full-height composer
border and increased spacing. The next iteration simplified visually crowded
sidebar utility actions and the tiny human-icon silhouettes. That first
run failed its settings OCR assertion, so it is not acceptance of settings,
theme or DPI. Final verification must use the exact revised render.

[Final v2 native lab PASS](https://github.com/paintdrip/relayhush/actions/runs/52291951442)
at 1.0 and 1.25, both themes, 760/1000/1600 logical widths. The real first
settings capture exposed horizontal layout inheritance; the corrected
bounded vertical pane was actually rendered and checked. Both locales,
real chat delivery, theme switch and settings-category navigation were
verified. See [v2 screenshots and provenance](docs/screenshots/GRUVBOX-POLISH-V2.md).

Local sound belongs to a participant, not the whole channel: click/right-click a participant, with independent voice/stream levels and mute, keyboard-operable sliders and a global deafen override. Native audio settings disclose only current devices and supported processing options. Capture preview, sharing, watching, sharing a process tree and hearing that track are different affirmative actions.

GPUI interactions use short input-triggered opacity transitions (95 ms), native focus outlines and no idle pulse. Space-admin actions stay in the channel pane; destructive contact actions require a second, explicit confirmation. Asynchronous room loading must not dislodge a person reading older messages. The join form reserves the validation line so pasting an invitation does not move the name field under the pointer.

The screen view shows a confirmed incoming frame only after explicit watch. Watching video never subscribes to process sound. Stopping either track does not change the other.

Preferences use 36-logical-pixel rows within a 580-pixel reading column. Labels stay aligned while current values and shortcut keycaps sit on the right, with a single complete accessible button name. The natural-height preference list scrolls instead of shrinking controls when space is limited.


The account strip is an actual “My profile” button, keeping the avatar/name composition intact. Its dedicated pane makes the ordinary photo action reachable without scrolling past sound and hotkey options. Narrow workbenches have the same photo entry in Settings. Selecting is local; upload is separate. Recovery credentials and sign-out stay in Settings, away from routine photo changes.

**Shortcut editor focus.** Recording is local to the selected shortcut row, with its normal focus ring and no application-wide Esc/Close/Tab side effects. Esc cancels and preserves the prior assignment without leaving Settings. Confirmation requires both visible independent chords to survive a true process restart.

**Participant faders:** preserve the row, its reported last-confirmed percentage and native focus while awaiting a real local media receipt. Do not remove the two sliders or stream stop action, shift keyboard focus to another member, or show an unconfirmed percentage as applied. The additional member identity belongs in the accessible name, not a row of decorative badges.

### One invitation, two decisions

Keep fresh group issuance in the conversation header. If the OS cannot report whether the clipboard accepted a copy, the unobtrusive action below the conversation says **Copy again / Скопировать снова**. Repeating is never a new invitation. Use the existing focusable text-button, status role and theme tokens; no persistent banner, celebratory animation or clipboard inspection.

### Windows identity
The application icon is a warm asymmetric speech silhouette enclosing the original relay pulse. Its returning tail and pale endpoint remain distinct from a generic equalizer. The smallest sizes receive a heavier stroke. Use the same mark for the running window, Explorer and member package; avoid a separate shortcut theme.


## Native interactions: January 2027
Use outlined secondary actions and explicit field labels before hover; keep routine channel navigation lightweight. Reserve the bright primary fill for the next positive action. Group related settings and wrap secondary text; keyboard focus must stay visible under the pointer. The hotkey editor, image crop, chat image draft and screen-source chooser separate *preview* from *commit*: selecting content never sends, records or transmits it. Use [the native acceptance map](docs/2027-01-02-UX-ACCEPTANCE-RU.md), [controls](docs/2027-01-02-controls.md), [settings](docs/2027-01-02-settings.md) and [the visual audit](docs/2027-01-02-operate-audit.md).
