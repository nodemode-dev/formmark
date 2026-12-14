---
name: making-a-set
description: Drawing a whole icon set in FormMark through batches of SVG on the grid, reusing shared parts, checking the set and fixing drift. Use when producing many icons at once or tidying an existing set.
---

# Making a set

## Drawing

Send each icon as an SVG document on the grid; `icon.import_svg` fits the viewBox to the artboard and makes the glyph. Each step is a `command` of `icon.import_svg` with `params` holding `name` (like `cloud`) and `svg`: one svg element whose viewBox is `0 0 24 24` around one or more path elements, such as a cloud drawn as `M7 18h10a4 4 0 0 0 0-8 6 6 0 0 0-11.6 1.5A3.5 3.5 0 0 0 7 18Z`.

Put every icon of the set in one `formmark_batch`. A batch of up to 500 steps is one undo step and one question to the person; if one step fails, nothing changes and the error names it.

For outlined sets, either send filled outlines at the stroke width, or send centre lines with `fill="none"` and a stroke and make them live stroke icons with `cmd_icon_set_stroke`, which keeps them editable.

## Reusing parts

Draw a shared part (the cloud, the document sheet, the arrow) once and copy its path data into each icon that uses it, so the set shares exact geometry. Change it later in every icon in one batch.

## Checking

1. `cmd_icon_check_set`: stroke drift, shapes outside the padding, points off the grid, empty icons.
2. `formmark://proof.html`: every icon side by side; uneven weight and size show here first.
3. `formmark://png/16/NAME.png` for the icons with the most detail; if they blur, simplify.

Fix as one batch and check again. Read the whole set compactly with `cmd_agent_glyphs` and `outline: true` when comparing paths.

## Tidying an existing set

Run the check first and fix only what it reports, plus what the person points at. Do not redraw an icon the person made because it differs from your taste; ask.
