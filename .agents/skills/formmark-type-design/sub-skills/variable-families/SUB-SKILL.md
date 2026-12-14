---
name: variable-families
description: Planning masters, axes and instances for a variable family in FormMark, keeping outlines compatible, and checking interpolation before a build. Use when making a font family with weights or widths, or a variable font.
---

# Variable families

## Plan the design space

- Decide the axes before the second master: weight is the usual first axis (`wght`, 100 to 900 in user values), width second (`wdth`). Each axis needs a master at each end.
- Add the axis with `cmd_axis_add`, then masters at its extremes with `cmd_master_add`. A master can also be extrapolated from two others with `cmd_master_extrapolate` as a starting point to redraw.
- Name instances for the weights people pick (Light, Regular, Bold) with `cmd_instance_add`; mark which are built as static fonts.

## Compatible outlines

Interpolation needs every master's glyph to have the same contours, the same points in the same order, and the same start points.

1. Draw the default master completely.
2. Make the other masters by changing point positions, never by adding or removing points.
3. Run `cmd_interp_check` after every batch of changes; it lists incompatible glyphs and why.
4. `cmd_interp_fix` repairs start points and contour order where it can.

## Checking the middle

The extremes can look right while the middle looks wrong. `cmd_interp_glyph` with a location such as `Weight=500` returns the in-between glyph; view several with `cmd_interp_previews`. Look for kinks in curves and stems that thin unevenly. Brace layers (`cmd_layer_add_intermediate`) fix a glyph at one location without a new master.

## Traps

- A new point in one master breaks the glyph in every instance. Add it to every master in one batch.
- Kerning differs per master; copy with `cmd_kern_copy_master` then adjust, rather than starting again.
- Changing an axis mapping moves every instance; check them after.
