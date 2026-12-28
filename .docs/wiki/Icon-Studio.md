# Icon studio

An icon set is a FormMark project of kind icons: every icon is a glyph on a square artboard the size of the em, divided into a grid. These tools are for icon sets; they hide in fonts.

## The set

The Icon panel in the inspector holds the set's settings at the bottom:

- **Grid** is the number of cells across the artboard (16, 20, 24, 32 and 48 are the common ones). One cell is the em divided by the grid, so a 1000-unit em on a 24 grid has cells of 41.67 units.
- **Padding** is the number of cells kept clear on every side. The keylines guide draws it.
- **Stroke** and **Corner radius** are the set's stroke width and corner radius in cells. Changing them redraws every live stroke icon.
- **Guides** shows overlays on the canvas: keylines from the padding, the Apple app icon grid, the Apple squircle mask, Material keylines, Google Play keylines, golden circles, thirds and diagonals.

## Live strokes

Most outline icon sets are drawn as lines with a stroke. Tick **Live stroke** and the icon's contours become its centre lines: you edit the lines, and FormMark draws the stroke around them while you drag. The icon can have its own width, caps and joins, or follow the set. Untick Live stroke to expand the stroke into plain contours you can edit point by point.

## Previews

**At size** shows the icon at 12, 16, 20, 24, 32, 48 and 64 pixels on a dark and a light background, in ink or in the accent colour. **Pixels** shows how the icon lands on a 16, 20, 24, 32 or 48 pixel grid. Both follow the canvas while you drag.

## Importing SVG

Drop SVG files on the window, or choose Icon, Import SVG Icons. Each file becomes one icon, named from its title or its file name, and its viewBox is fitted to the artboard. Transforms, arcs, `use` references, both fill rules, sizes in percent and style sheets are resolved; metadata, definitions, editor leftovers and invisible shapes are dropped, and clip paths, masks, text and style rules with other selectors than elements, classes and ids are left out with a note. White shapes beside dark ones come in as solid shapes, not as holes, and the note says so. An SVG drawn only with strokes of one width, cap and join comes in as a live stroke icon at that width.

## Tracing and text

- **Trace Image** traces a picture into the open or selected icon (or a new icon named after the file), fitted inside the padding. **Trace Image in Colour** splits it into up to four colour layers.
- **Text to Outlines** draws text from any installed font into the icon, fitted inside the padding.

## Colour

A colour icon is made of colour layers: each layer is a glyph of its own (heart.layer0, heart.layer1) placed in the icon and drawn in a palette colour. In the Icon panel's Colour section:

- Click a swatch to choose the current colour; change a swatch to edit that palette colour for the whole set; the last swatch adds a colour.
- **Make colour layer** moves the selected contours (or all of them) into a new layer in the current colour.
- Each layer's colour can be changed from its row. **Pick from canvas** then a click on the canvas takes the colour of the layer under the pointer.

Agents and the command line can also recolour one palette colour across the whole set, add alternative palettes and swap them in.

## Variants

Icon, Make Outline Variant and Make Filled Variant duplicate the icon as heart.outline or heart.filled. The pair is linked: each lists the other.

## Weights and sizes

Icon, Weight Axis gives a set of live stroke icons Light and Bold masters at the stroke widths you choose, so one drawing serves every weight from 100 to 900. Icon, Optical Sizes makes masters for pixel sizes such as 16, 20 and 24, with heavier strokes at the small sizes. Switch masters in the canvas's Masters panel and move its sliders to see any weight or size; see [[Variable-Fonts]].

## Ligature words

With ligatures on, typing an icon's name in the icon font shows the icon. Set a different word in the Icon panel's Ligature word; see [[Kerning-and-Features]].

## Checking the set

Icon, Check Icon Set lists icons that differ from the set: a stroke width other than the set's (for drawn icons, the measured stems), shapes reaching into the padding, many points off the half-cell grid, and empty icons. Click an icon in the report to open it. The demo set in `assets/demo/FormMark-Demo-Icons.fmark` has two icons drawn thinner on purpose; the check names them.

## Corner components

Draw a corner shape in a glyph named like `_corner.notch`, with its origin where it meets the corner. Select corner points of an icon and choose Path, Apply Corner Component: the shape is placed at each corner along the outgoing side, then added to the outline or cut from it, with a live preview.
