---
name: variable-fonts
description: Axes and mappings, masters, named instances, interpolation and compatibility, delta transforms that keep stems (small caps, superiors, condensed and slanted variants), alternate and intermediate layers, and icon weight and optical size axes in a running FormMark. Use when a project has or needs more than one master.
---

# Variable fonts

Axes, masters, named instances, alternate and intermediate layers, interpolation and compatibility, and weight and optical size axes for icon sets. Every change is one undo step.

## Places on the axes

Commands take places as `Axis=value` pairs in user units, by axis name or tag: `Weight=700`, `wght=700, wdth=85`. Axes left out sit at their default. `font.axes` answers master and instance places in design units (they differ only when an axis has a mapping) and STAT entries in user units.

## Build the design space

1. `axis.add` with `tag` (wght, wdth, opsz, slnt, ital, or four capitals for a custom axis), `minimum`, `default` and `maximum`. Existing masters sit at the default.
2. `master.set` renames the first master (Light, say) and can move it; `master.add` adds one at a place, copying a master's drawings (`source` a master name) or interpolating there (`source: instance`).
3. Redraw the new master's glyphs with the glyph commands and `master` set to its name.
4. `instance.add` names styles (Regular at Weight=400); `instance.set` toggles `static` and `variable` export. `instance.from_axes` makes one for every combination of `stops` (`Weight: Light=300, Bold=700; Width: Condensed=75, Normal=100`); the usual names within each axis when left out.
5. `axis.set_map` sets an avar mapping as `user:design` pairs covering the minimum, default and maximum; master places move with it.

Shorter ways to a new master, when its style has a usual name:

- `master.add_variation` with `name: "Condensed"` (Bold, Light Expanded, Oblique) adds the axis the name speaks of when it is missing and puts the master where the name belongs. `shape: true` also changes every glyph's width and stems towards the name, with the same points. Tell the person it is a sketch to correct: counters, joins and accents still need a designer's eye.
- `master.import_font` with `path` adds another font file of the family (the Bold beside an open Regular). Read `missing` and `incompatible` in its answer, then run `interp.match`. Open a TTF with `cubic: true` first: matching leaves TrueType curves alone.
- `master.adjust` changes one master's `width`, `stems` and `bars` in percent and keeps the points; stems left out keep their thickness.

## Compatibility

- `interp.match` makes glyphs drawn with different points interpolate: order, direction and starts, points added where they lie on the outline, handles where another master has a curve. Shapes stay within about a unit. `left` names the glyphs it could not match and why; those need drawing. Prefer it to `interp.fix`, which only handles order, starts and directions.
- `interp.check` lists glyphs that cannot interpolate: contour and point counts, point kinds, components, anchors (hard), and order, start points and directions (fixable), with kink warnings. Read it before building anything variable.
- `interp.fix` fixes order, start points and directions to match the first master, and leaves point counts to `interp.match`.
- Live stroke icons interpolate their centre lines and stroke width, so stroked outlines need not match.

## Looking at instances

`interp.glyph` answers one glyph at a place (path, width, points); `interp.previews` several; `interp.preview_binary` the shaping font there with interpolated widths and kerning. `master.extrapolate` makes a master beyond the others (a Black from Regular and Bold) and widens the axis.

## Delta transforms (keeping stems)

`glyph.delta_transform` scales, condenses or expands, and slants glyphs in every master at once while their stems stay as they were: each master's result is interpolated or extrapolated to the weight where the geometric scale brings the measured stems back to their targets, then scaled. One undo step.

- Small caps from capitals: `{names: "A B C", scale_x: 80, scale_y: 80, suffix: ".sc"}` makes `A.sc` and the rest. Condensed: `{names: "n", scale_x: 85}`. Oblique: `{names: "n", slant: 12}` keeps vertical stems measured across the slant.
- `keep` is vertical (default), horizontal or both. Both keeps contrast too, and needs two axes that move stems independently (weight and contrast or width); with one axis it is refused and says what the horizontal stems would become, unless the font's contrast is the same along the axis.
- `stem_v` and `stem_h` set targets: units (`80`), a percentage of the source (`90%`), or one per master in order (`40,160`). Superiors usually want lighter stems than the source.
- `dry_run: true` answers, per master, the place it moved to, the stems before, the target and after, and notes such as extrapolation; read it before changing anything. A font with one master or no axis is refused: add a master on a weight axis first.

## Layers

- `layer.add_alternate` switches a glyph to an alternate (made as `NAME.alt` if missing) from a place on an axis; it exports as a feature variation. `layer.remove_alternate` stops it.
- `layer.add_intermediate` adds a glyph's intermediate layer at a place, starting from the interpolation; `layer.set_intermediate` redraws it; `layer.remove_intermediate` removes it.

## Icon sets

`icon.weight_axis` with `light` and `bold` stroke widths in grid cells adds wght 100 to 900 with Light, Regular and Bold masters. `icon.optical_sizes` with `sizes` like `16, 20, 24` adds opsz masters with heavier strokes at small sizes.

## Traps

- Removing an axis is refused while two masters differ only along it.
- A mapping must rise: design values may not fall as user values grow.
- Adding a master where one already sits is refused.
