# Variable fonts

A variable font holds a whole family in one file: weights, widths or sizes along axes, between drawings called masters. FormMark keeps the design space in the project and saves it as a designspace that fontmake builds as it is.

## Axes and masters

Font, Axes and Masters (Ctrl+Alt+A, Command+Option+A) holds everything about the design space.

- **Axes**: choose Weight, Width, Optical size, Slant, Italic or a custom four-letter tag, give the lowest, default and highest values, and Add axis. Change a name or range in its row.
- **Mapping** draws the axis's avar curve: user values across, design values up. Drag a point up or down, double-click the line to add one, and save. Masters keep their places as you change it.
- **Masters**: name a master and where it sits, like `Weight=700`, and choose whether it starts as a copy of another master or as the interpolation at that place. **Extrapolate** makes a master beyond the others, such as a Black from Regular and Bold, and widens the axis.
- **Instances** are the named styles apps list (Regular, SemiBold). Static and Variable say whether each is exported as its own font and as a named instance of the variable font. The STAT names follow from them.

The demo family `assets/demo/FormMark-Demo-Duo.fmark` has a Light and a Bold to try this on.

## Switching masters

When a font has more than one master, a master menu appears in the font view's bar and in the canvas's Masters panel. The grid, the canvas, kerning and the preview all show the master you choose, and edits go to it.

## Compatibility

Masters interpolate only when each glyph has the same structure in all of them. **Check** in the Axes and Masters dialog lists the glyphs that do not: different numbers of contours or points, curves where another master has lines, missing components or anchors, and contours in another order, starting at another point or running the other way. The last three can be fixed with one button. Points where a smooth curve kinks between masters are listed as warnings.

On the canvas, the Masters panel names the open glyph's problems, offers the same fix, and circles the points that kink.

## Seeing the interpolation

- In the canvas's Masters panel, move an axis slider to draw the glyph at that place as a dashed outline over the master you are editing.
- In Text Preview, the axis sliders and the instance menu set the whole line at any place, with widths and kerning interpolated too.

## Alternate and intermediate layers

- An **alternate** switches a glyph to another drawing partway along an axis, like a dollar sign that drops its stroke in heavy weights. Give the glyph and where it switches, like `Weight=600`; FormMark makes the alternate glyph if needed and exports the switch as a feature variation.
- An **intermediate layer** corrects one glyph at a place between masters without a whole new master. It starts as the interpolation there; agents can redraw it with `layer.set_intermediate`.

## Icon sets

Icon, Weight Axis gives live stroke icons Light and Bold masters at the stroke widths you choose: one drawing at every weight. Icon, Optical Sizes makes masters for sizes such as 16, 20 and 24 pixels, with heavier strokes at small sizes. Stroke icons interpolate by their centre lines and stroke width.

## For agents

The commands are `axis.add`, `axis.set`, `axis.remove`, `axis.set_map`, `master.add`, `master.extrapolate`, `master.remove`, `master.set`, `instance.add`, `instance.set`, `instance.remove`, `font.axes`, `interp.check`, `interp.fix`, `interp.glyph`, `interp.previews`, `interp.preview_binary`, `layer.add_alternate`, `layer.remove_alternate`, `layer.add_intermediate`, `layer.set_intermediate`, `layer.remove_intermediate`, `icon.weight_axis` and `icon.optical_sizes`. See [[Agents-and-MCP]].
