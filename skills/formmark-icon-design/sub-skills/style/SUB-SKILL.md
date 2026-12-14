---
name: style
description: Stroke weight, caps, joins, corner radius, filled against outlined icons and how much detail each size holds, for an icon set in FormMark. Use when setting or matching a set's style.
---

# Style

## One stroke

- Pick one stroke width for the set and keep it: 2 units on a 24 grid is common, 1.5 for a lighter set. `cmd_icon_set_style` stores it; live stroke icons (`cmd_icon_set_stroke`) keep their centre lines editable and expand at build.
- Inner details may drop to a lighter stroke only if every icon does the same.
- `cmd_icon_check_set` measures each icon's stems against the set's width and reports the ones that drift.

## Caps, joins and corners

- Round caps and joins read as friendly and survive small sizes; square caps read as precise. Choose once.
- Outer corners take one radius across the set (2 units on a 24 grid is typical); inner corners take the outer radius minus the stroke, or zero.
- `cmd_path_apply_corner` rounds corners to a shape the set keeps.

## Filled and outlined

A set may have both styles, but as two complete variants, not mixed within one style. `cmd_icon_variant` makes the second style from the first as a starting point to correct.

## Detail per size

| Size | What fits |
| --- | --- |
| 16 | The silhouette and one detail |
| 24 | The silhouette and two or three details |
| 32 and up | Secondary details, small inner shapes |

Use `cmd_icon_optical_sizes` when one drawing must work at very different sizes; draw a simpler master for the small size rather than shrinking the large one.
