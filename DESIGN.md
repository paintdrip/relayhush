# Relayhush design system — Gruvbox workbench

## Product and usage
Relayhush is a native private communication tool for small gaming groups.
A person uses it beside a running game: read a channel, message a friend,
join/leave voice, reliably see mic/screen state, and return to the game.
This is **Operate** mode: quiet precision, not a marketing dashboard. It must
stay useful at 760 logical pixels and on wide desktop monitors, in RU/EN and
both themes. The brief pins the Gruvbox workbench world and first surface.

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
Narrow: reduce navigation width (or explicit menu collapse), retain the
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
  coverage; 12 small labels, 14 controls/body, 16 section headings,
  21 conversation title, 26 welcome. No external fonts or fake monospace
  decoration. Restrict message measure to ~680 logical pixels.
- Grid: 4/8pt rhythm, compact 28–32pt desktop rows, 32–40pt important
  actions, minimum 4pt radius; contiguous panels, no nested cards or gradients.
  Modal boundaries use a single border, not stacked shadows.
- Feedback: preserve native Button focus/hover/pressed/disabled semantics,
  visible text/shape labels, existing state-aware loading skeleton/reduced
  motion, no additional animation or hidden gestures.

## Verification method
Independent contrast assertions across light/dark foreground, secondary,
action and selected surfaces. Actual Xvfb native text client with fictional
accounts, real API chat round trip, both theme switches, wide/narrow,
and collapsed navigation. Inspect captured renders, make a second pass based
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
