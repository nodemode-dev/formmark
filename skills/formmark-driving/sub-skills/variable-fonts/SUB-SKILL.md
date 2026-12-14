---
name: variable-fonts
description: Axes and mappings, masters, named instances, interpolation and compatibility, alternate and intermediate layers, and icon weight and optical size axes in a running FormMark. Use when a project has or needs more than one master.
---

# Variable fonts

Axes, masters, named instances, alternate and intermediate layers, interpolation and compatibility, and weight and optical size axes for icon sets. Every change is one undo step.

## Places on the axes

Commands take places as `Axis=value` pairs in user units, by axis name or tag: `Weight=700`, `wght=700, wdth=85`. Axes left out sit at their default. `font.axes` answers master and instance places in design units (they differ only when an axis has a mapping) and STAT entries in user units.

## Build the design space

1. `axis.add` with `tag` (wght, wdth, opsz, slnt, ital, or four capitals for a custom axis), `minimum`, `default` and `maximum`. Existing masters sit at the default.
2. `master.set` renames the first master (Light, say) and can move it; `master.add` adds one at a place, copying a master's drawings (`source` a master name) or interpolating there (`source: instance`).
3. Redraw the new master's glyphs with the glyph commands and `master` set to its name.
4. `instance.add` names styles (Regular at Weight=400); `instance.set` toggles `static` and `variable` export.
5. `axis.set_map` sets an avar mapping as `user:design` pairs covering the minimum, default and maximum; master places move with it.

## Compatibility

- `interp.check` lists glyphs that cannot interpolate: contour and point counts, point kinds, components, anchors (hard), and order, start points and directions (fixable), with kink warnings. Read it before building anything variable.
- `interp.fix` fixes order, start points and directions to match the first master. Point counts need redrawing; say which glyph and master.
- Live stroke icons interpolate their centre lines and stroke width, so stroked outlines need not match.

## Looking at instances

`interp.glyph` answers one glyph at a place (path, width, points); `interp.previews` several; `interp.preview_binary` the shaping font there with interpolated widths and kerning. `master.extrapolate` makes a master beyond the others (a Black from Regular and Bold) and widens the axis.

## Layers

- `layer.add_alternate` switches a glyph to an alternate (made as `NAME.alt` if missing) from a place on an axis; it exports as a feature variation. `layer.remove_alternate` stops it.
- `layer.add_intermediate` adds a glyph's intermediate layer at a place, starting from the interpolation; `layer.set_intermediate` redraws it; `layer.remove_intermediate` removes it.

## Icon sets

`icon.weight_axis` with `light` and `bold` stroke widths in grid cells adds wght 100 to 900 with Light, Regular and Bold masters. `icon.optical_sizes` with `sizes` like `16, 20, 24` adds opsz masters with heavier strokes at small sizes.

## Traps

- Removing an axis is refused while two masters differ only along it.
- A mapping must rise: design values may not fall as user values grow.
- Adding a master where one already sits is refused.
