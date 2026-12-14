---
name: drawing-letters
description: Proportions, stems, contrast, overshoot and the control glyphs for drawing letters in FormMark, and how to send a letter as path data or points. Use when drawing or correcting glyph outlines.
---

# Drawing letters

## Metrics first

Set them with `cmd_font_set_metrics` before the first outline. A common text starting point at 1000 units per em: ascender 750, descender -250, cap height 700, x-height 500. Display faces push the x-height up; book faces keep it lower. Read them back with `cmd_agent_metrics`.

## Stems and contrast

- Pick one vertical stem for the uppercase (`H`) and one for the lowercase (`n`), the lowercase slightly lighter. Every straight vertical in the font uses these.
- Horizontal strokes are thinner than vertical ones by the contrast you chose; even a low contrast sans thins them a little so they look the same weight.
- Curves are slightly heavier at their thickest point than the straight stem, or they look weak.
- Diagonals (`V W A`) thin where they meet, or the joins clot.

## Overshoot

Round and pointed shapes cross the line they sit on: about 1 to 2 percent of the cap height below the baseline and above the cap height or x-height (10 to 15 units at 1000 per em). `O` overshoots both ways; `V` overshoots at its point; `A` at its apex.

## The control glyphs

Draw `H O n o` and space them before anything else. `H` fixes the uppercase stem and the straight-sided spacing; `O` fixes the round; `n` and `o` do the same for the lowercase. Then `a e s` give the lowercase its character and the figures `zero one` fix the figure width.

## Sending an outline

- Path data: `cmd_glyph_set_outline` with `svg_path` in font units, y up, on the baseline (`y_down: false`). Send whole contours with `Z`.
- Points: the same tool with `points`, for straight-sided glyphs.
- Pasted SVG: `cmd_glyph_paste_svg` with `fit: true` scales a drawing to the em height and sets it on the baseline.
- Outer contours run counter-clockwise and counters clockwise; `cmd_path_correct_direction` (see formmark-driving) fixes a reversed one.
- Points on extremes (the leftmost, rightmost, top and bottom of each curve) make cleaner hinting and interpolation.

## Checking

Read the result with `formmark://png/128/NAME.png`, then compare with its neighbours on `formmark://proof.html`. If a glyph looks darker or lighter than the rest in the proof, fix the stems before spacing it.
