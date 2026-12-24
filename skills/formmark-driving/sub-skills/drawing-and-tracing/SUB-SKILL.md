---
name: drawing-and-tracing
description: Draw contours from points (pencil curve fitting, brush strokes with a nib and pressure, polygon corners and smooth points), harmonize smooth points, place background images, and trace one glyph or a folder of images into clean outlines, in a running FormMark. Use when turning points, sketches, scans or rendered images into outlines.
---

# Drawing and tracing

Every command that changes a glyph is one engine command, so it is one undo step. Coordinates are font units with y up.

## Drawing from points

- `path.fit_points` (read only) fits clean curves through `points`, a JSON list `[[x, y], ...]` in drawing order: corners where the line turns sharper than `corner` degrees, smooth points elsewhere, straight runs as lines when `lines` is true. `tolerance` is how far the curves may stray, in units. `extremes` adds points at the horizontal and vertical extremes. `closed` closes the contour. It answers `outline`, `svgPath` and counts without changing anything.
- `curves` is `cubic`, `quadratic` or `auto`; auto (the default) gives quadratic curves when the master's outlines are mostly quadratic, as TrueType sources are. Give `name` and `master` so auto can look.
- `path.brush_outline` (read only) answers the filled outline of a stroke: `points` as `[[x, y, pressure], ...]` with pressure 0 to 1, an elliptical nib `nib` units wide at `angle` degrees with `roundness` 0.05 (flat) to 1 (round); `min_scale` is the nib's size at no pressure.
- `path.draw` adds a drawn contour to a glyph: `tool` is `pencil` (fitted points), `brush` (pressure stroke) or `polygon` (`[x, y]` is a corner, `[x, y, true]` a smooth point, `[x, y, true, dx, dy]` a smooth point with that tangent; curves through smooth points are fitted). `all_masters` adds the same contour to every master so the glyph stays compatible.
- `path.redraw` draws a stroke into the outline that is there: `points` that start and end on an outline (within `reach` units, 12 when left out) replace the part they run along, points from the end of an open contour carry it on, and points between two open ends join or close them. `did` says which happened. Refused when the stroke touches nothing. It changes one master; run `interp.match` on the glyph afterwards in a font with several.
- `glyph.add_contours` adds contours you already have (the `[[[x, y, type, smooth], ...], ...]` form `glyph.set_outline` takes), in one master or with `all_masters` in every one, keeping what is there.
- `path.harmonize` lines up the handles of smooth points (`align`, on by default) and slides each point along its handles so curvature runs on without a jump. `points` picks `contour:point` pairs; every smooth point when left out.

## Background images

- `glyph.set_image` places a PNG or JPEG (a file path or a data URL in `image`) behind a glyph, saved with the project as the UFO glyph image. A new image spans the ascender to descender band with its bottom on the descender; `x`, `y` and `height` place it otherwise. Without `image` it changes the placed one: `x`, `y`, `height`, `opacity` (0.05 to 1) and `locked`. `all_masters` places it in every master.
- `glyph.image` reads the placement as a transformation from image pixels (y up) to units, and the PNG as a data URL unless `data` is false. `glyph.remove_image` takes it away.

## Tracing

- `glyph.trace_preview` (read only) answers what tracing would make; `glyph.trace` replaces the glyph's contours with it (`replace` false adds them). Both trace the glyph's background image, or `image` placed by `x`, `y` and `height`.
- Choosing the ink: `threshold` (0 to 255, pixels darker are ink), or `colour` like `#c0392b` with `spread` (how far a pixel's colour may be). `invert` traces the light parts instead.
- Shaping the result: `tolerance` in units (chosen from the image resolution when left out), `corner` in degrees (40), `min_area` in square units drops specks and holes, `lines` makes straight runs lines, `extremes` puts points at extremes (both on by default), `smooth` 0 to 4 softens pixel steps, `curves` as above.
- `width` is `keep` (the default), `image` (the image's right edge) or `fit` (`sidebearing` units on each side).
- `font.trace_folder` traces every PNG and JPEG in `folder` into the glyph its file name names, as one undo step: `A.png` into A, `a_.png` or `uni0061.png` into a, a single character into the glyph with that character. Missing glyphs are added unless `create` is false; `width` defaults to `image`; `height` and `bottom` place every image; `attach` keeps each image as its glyph's background. Skipped files come back in `skipped` with the reason.

## Traps

- Tracing reads images up to 4 million pixels; a stored background image is kept at most 2048 pixels on its long side.
- An image of a whole em traced with the default placement lands where it was drawn; an image cropped to the ink needs `x`, `y` and `height`.
- Drawing into one master of a multi-master glyph makes it incompatible; use `all_masters`, or draw the same contour in each master.
