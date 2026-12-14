# Drawing

Double-click a glyph in the grid, or select it and press Enter, to open it on the canvas. All glyphs (or Escape with nothing selected) goes back to the grid. Page Up and Page Down step through the glyphs.

The canvas shows the glyph's metric lines (descender, baseline, x-height, cap height, ascender), its width line, and in an icon set the icon grid. Rulers run along the top and left. The inspector on the right shows the glyph, the selection, transforms, shape settings, the view and a tracing image.

Every change is one step in the shared undo history (Edit, Undo), the same history agents use.

## Tools

| Tool | Key | How |
| --- | --- | --- |
| Select | V | Click a point; Shift adds or removes; drag a box to select (Shift adds, Alt removes). Drag points with their handles; Shift keeps to one axis; hold Ctrl or Command to drag without snapping. Click a segment to take its two ends, double-click it for the whole contour. Double-click a point to make it smooth or a corner. Alt-click a segment to add a point. Drag the width line to change the width. |
| Pen | P | Click for corner points, drag for smooth curve points; hold Alt while dragging to set only the next curve's handle, for a corner between two curves. Click the first point to close; start on the end of an open contour to continue it. Enter or Escape stops. |
| Curvature | C | Click points and FormMark draws a smooth curve through them. Click the first point to close. |
| Rectangle | R | Drag from a corner; Shift for a square, Alt from the centre. Set Corner in the inspector for a rounded rectangle. |
| Ellipse | E | Drag from a corner; Shift for a circle, Alt from the centre. |
| Polygon and star | Y | Drag; Sides sets the corners, Star % turns it into a star. |
| Measure | M | Drag a line to read its length and angle, and the thickness of every stem it crosses. |
| Knife | K | Drag a line across the filled outline to cut it into pieces; Shift keeps to 45 degree steps. Start and end outside the fill. See [[Paths-and-Components]]. |
| Hand | H | Drag to pan; hold Space with any tool. |
| Zoom | Z | Click to zoom in, Alt-click to zoom out, drag an area to fill the window. |

## Points

- Smooth points keep their handles in one line. A smooth point between a line and a curve is a tangent point: its handle stays on the line.
- Glyph, Harmonize Smooth Points evens out the curvature where two curves meet (G2), so the join has no visible kink.
- Glyph, Curve Tension: Circle or Squircle sets the handles of the selected curves (or every curve) to a circle's 55 percent or a squircle's 75 percent.
- Glyph menu: Reverse Contour Direction, Set Start Point, Open Contour at Point, Close Contour, Join Contours, Duplicate Contours (Ctrl or Command and D), Delete Points (Delete), Decompose Components.

## Moving and transforming

- Arrows nudge the selected points by 1 unit, with Shift by 10, with Shift and Ctrl or Command by 100.
- With two or more points selected, a box with eight grips appears. Drag a grip to scale from the opposite side; Alt scales from the centre, Shift keeps proportions.
- The inspector's Selection fields move the selection to an exact X and Y, or size it to a W and H. Transform rotates, scales, skews and flips about the centre of the selection, or of the whole glyph when nothing is selected.

## Snapping and guides

Points snap to the metric lines, the width, guides, other points' positions and the icon grid when they come within 6 pixels; a dashed line shows what they caught. Turn snapping off in the inspector's View, or hold Ctrl or Command while dragging.

Drag from the top ruler for a horizontal guide or from the left ruler for a vertical one. Drag a guide to move it, and off the canvas to remove it. Guides belong to the glyph and are saved with it.

## Seeing more

- View in the inspector: Outline, Fill or Preview, node size, grid and snap. FormMark remembers these.
- Context in the bar draws other glyphs beside this one: type `nn@nn` to see the glyph between two n's, or `/a/b` for glyphs by name.
- Tracing image: Place image puts a picture from your computer behind the glyph, the em high, with opacity and size; unlock it to drag it into place. It stays on this computer and is not saved in the project.

## Copy and paste

Ctrl or Command C copies the contours with a selected point (or the whole glyph) as SVG, which drawing apps paste. Paste adds SVG path data or a whole SVG document from the clipboard to the glyph. An agent can fit an SVG icon to the grid with `glyph.paste_svg` and `fit`.

## Keys

Help, Keyboard Shortcuts (Ctrl or Command and slash) lists every key.
