---
name: icon-sets
description: An icon set's grid and style, live stroke icons, importing SVG, tracing images, text to outlines, colour layers and palettes, variants, the set check and icon SVG resources in a running FormMark. Use when working in a project of kind icons.
---

# Icon sets

Working in an icon set (`kind` icons) in a running FormMark: the set's style, live strokes, importing SVG, tracing, text, colour, variants and the set check. All sizes in these commands are in grid cells unless named units; `icon.settings` says how many units one cell is.

## Read the set first

`icon.settings` returns the grid, padding, stroke width, caps, joins, corner radius, guides, palettes and `cell`. Draw inside the padding: from `padding * cell` to `unitsPerEm - padding * cell` on both axes.

## Drawing an outline icon

1. `glyph.add` with the icon's name (width defaults to the em).
2. `glyph.set_outline` with the centre lines as open contours (`move` first point) or closed ones, in font units with y up.
3. `icon.set_stroke` with the name: the lines become a live stroke at the set's width, caps and joins. Give `width`, `cap` or `join` only to differ from the set.
4. Later edits to the lines go through `icon.set_source`, not `glyph.set_outline`, or the stroke is lost.

`icon.set_style` changes the set's stroke width or corner radius and redraws every live icon; per-icon widths are replaced.

## Bringing art in

- `icon.import_svg` with `files` as a JSON list of `{name, svg}` imports many at once; one `svg` with `name` imports one. Read `skipped` and each `dropped` list in the result and tell the person what was left out; `white shapes` there means they came in as solid shapes.
- `icon.trace` with a PNG file path in `image` (8-bit, non-interlaced) traces into an icon; `colours` 2 to 8 makes colour layers.
- `icon.text` with `text` and `font` (a name from `icon.fonts`, or a font file path) draws text as outlines.

## Colour

`icon.add_layer` moves contours into a colour layer glyph (`name.layerN`) drawn in a palette colour given as a number or a hex value (new hex values join the palette). `icon.set_layer_colour`, `icon.recolour` (across the set), `icon.set_palette` and `icon.swap_palette` change colours. `icon.layers` reads them back with SVG path data.

Colour layers work in fonts too. `colour.set_paint` gives a layer a solid, linear, radial or sweep paint (stops are palette numbers with alpha, points are font units, with an optional transform and composite mode); with `master` it changes one master only, so the paint varies over the axes. `colour.set_bitmap` and `colour.remove_bitmap` keep a PNG per pixel size, `colour.set_svg`, `colour.set_svg_colour` and `colour.remove_svg` keep an editable SVG source, and `colour.read` reads all of it back. A build with colour `colr1` writes gradients as COLRv1 and flat layers as COLRv0; any colour build adds sbix, CBDT/CBLC and the SVG sources.

## Checking and reading

- `icon.check_set` returns each icon's issues: stroke width, padding, grid fit, empty. Fix what the person agrees to fix; do not silently change their icons to pass the check.
- `icon.svg`, or the MCP resource `formmark://icon/NAME.svg`, gives an icon as an SVG document to look at without changing anything.
- `icon.variant` makes a linked variant like `heart.outline` or `heart.filled`.

## Traps

- These commands refuse in a font project. Check `kind` in `formmark_get_doc` first.
- Live stroke widths are in cells: 2 on a 24 grid is 2/24 of the em, not 2 units.
- A colour layer glyph (`icon.layerOf` set) is part of another icon; edit it, but do not treat it as an icon of its own in counts or exports.
