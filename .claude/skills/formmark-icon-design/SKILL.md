---
name: formmark-icon-design
description: "Use when asked to design, draw, extend or tidy an icon set in FormMark, to make a themed set (weather, files, media, navigation), to match icons to an existing set, or to ship a set as an icon font, SVG files or app icons. Icon design judgement for an agent: the grid and its padding, keyline shapes, one stroke weight, corners and caps, metaphors people already read, names, drawing many icons in one batch, the set check, and delivery with consent before files are written. Pairs with formmark-driving, which names the tools; this pack decides what to draw. Not for letters and fonts (formmark-type-design) or for changing FormMark's code (formmark-harness)."
license: Apache-2.0
metadata:
  product: FormMark
  pack-version: "0.12.0"
  audience: operating agent
---

# Icon design in FormMark

An icon set reads as one family when every icon shares a grid, a stroke, a corner and a level of detail. A single good icon in a mismatched set looks worse than a plain one that matches. FormMark keeps the grid, the style and the check; this pack gives the judgement. Tool names come from `formmark-driving` and the live server.

## Route first

| Task | Load |
| --- | --- |
| The grid, padding, keyline shapes, optical size of circles, squares and triangles | `sub-skills/grid-and-keylines/SUB-SKILL.md` |
| Stroke weight, caps, joins, corners, filled against outlined, detail per size | `sub-skills/style/SUB-SKILL.md` |
| Picking a metaphor, naming icons, finding a reference in the library | `sub-skills/metaphor-and-names/SUB-SKILL.md` |
| Drawing a whole set in batches, checking it, fixing drift | `sub-skills/making-a-set/SUB-SKILL.md` |
| Icon fonts, SVG and code exports, app icons, what the person is asked | `sub-skills/delivery/SUB-SKILL.md` |

## The order that works

1. `formmark_status`; with no icon set open, `cmd_project_new` with `kind: icons` and the grid (24 unless the person says otherwise). `cmd_icon_settings` reports the grid, padding and stroke.
2. Plan the names and metaphors for the whole set before drawing one. Check each name with `cmd_library_search` so it matches what people expect.
3. Draw two or three icons that span the set's shapes (one round, one square, one with detail) and look at them together before drawing the rest.
4. Draw the rest as one `formmark_batch` of `icon.import_svg` steps, each an SVG document whose viewBox is the grid.
5. `cmd_icon_check_set`, fix what it reports as another batch, then look again.
6. Deliver: `cmd_build_iconfont` or `cmd_export_icons`. Both write files, so the person is asked first.

## Working as an agent

- A batch is one undo step and one question; if any step fails nothing changes and the error names the step.
- Look before you build: `formmark://png/48/NAME.png` for one icon, `formmark://proof.html` for the set side by side.
- `cmd_agent_window` says which icon the person has open; leave it alone unless asked.
- The window follows your changes when the person is idle, so they see each icon as it lands.

## Traps

- Drawing in font units: an icon set's artboard is the units per em (1000), not the grid. Send SVG with a grid viewBox through `icon.import_svg`, which fits it.
- Mixed metaphors: a floppy disk for save and a cloud arrow for upload in one set is fine; two different save icons is not.
- Detail creep: a 24 grid icon with more than three or four ideas in it turns to noise at 16 pixels.
- Never pass `discard: true` without the person's word.
