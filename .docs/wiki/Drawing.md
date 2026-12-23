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
- The inspector's Selection fields move the selection to an exact X and Y, or size it to a W and H. Transform rotates, scales, skews and flips about the centre of the selection, or of the whole glyph, with its components and anchors, when nothing is selected.

## Quick transformations

With the Select tool and something selected (double-click an outline to take the whole contour), one key changes the selection about its own centre:

| Key | What it does |
| --- | --- |
| W | Flips it left to right (Quick Mirror). W again flips it back. |
| E | Flips it top to bottom. With nothing selected E is the Ellipse tool; Shift+E is the Ellipse tool either way. |
| T, held | Drag round the centre to turn it. Shift turns in steps of 15 degrees. |
| S, held | Drag away from the centre to grow it, towards it to shrink it. Shift goes in steps of 5 percent. |
| L, held | Drag left or right to slant it; the bottom edge stays where it is. Shift goes in steps of 5 degrees. |

The angle or percentage shows beside the pointer while you drag. Let the mouse button go to keep it, or press Escape to drop it. Each flip or drag is one undo step.

- A flipped contour keeps its path direction, so a counter stays open. When only some of a contour's points are selected, only those points move.
- For the mirrored half of a symmetric letter, duplicate the contour (Ctrl or Command and D), press W and drag the copy into place.
- The Path menu has Flip Horizontal, Flip Vertical, Rotate 90 Degrees Left and Rotate 90 Degrees Right. With nothing selected they change the whole glyph, components and anchors included. The advance width stays.
- With Match Moves on, every master whose points match is changed the same way, each about its own centre, in the same undo step. Masters whose points differ are named and left alone.

## Snapping and guides

With Snap Suggestions on (View, Snap Suggestions, Ctrl or Command, Shift and semicolon), dragging a point, a handle, a whole contour or a component marks the places it can land near the pointer and highlights the nearest one, with a short label that says what it is (a cap height, the stem of n); letting go lands there. It suggests:

1. Grid: the icon grid's points.
2. Nodes: the other points of the glyph.
3. Handles: the other handles of the glyph.
4. Extremes: a point level with another contour's top, bottom, left or right extreme.
5. Stems: the near or far side of a stem, at the width measured in this glyph or a related one.
6. Sidebearings and metric lines: the left and right sidebearings, baseline, x-height, cap height, ascender, descender and their overshoots.
7. Guides: the glyph's guides.
8. Other masters: where the same point sits in the glyph's other masters.
9. Neighbouring glyphs: a stem edge or a measurement shared with related glyphs.

While dragging, Tab moves to the next suggestion and Shift and Tab to the one before; a number key from 1 to 9 keeps to that kind only (the numbers above), and 0 or the same number again brings back every kind; hold Ctrl or Command to drag without snapping. Preferences, Canvas turns each kind on or off. With Snap Suggestions off, points snap as before: to the metric lines, the width, guides, other points' positions and the icon grid when they come within 6 pixels, with a dashed line showing what they caught. Turn all snapping off in the inspector's View.

Drag from the top ruler for a horizontal guide or from the left ruler for a vertical one. Drag a guide to move it, and off the canvas to remove it. Guides belong to the glyph and are saved with it.

## Quick measurements

With Quick Measurements on (View, Quick Measurements, Ctrl or Command, Shift and M), the canvas reads measurements without the Measure tool:

- Point at one point, then at another, to read the distance between them, the angle and dx and dy. Hold Alt (Option on a Mac) to keep the first point and measure several points from it.
- Hold Alt while dragging a node, a handle or a contour's edge to read the offset from where the drag began, the stem and bar the point makes and how much they changed, and the change in both sidebearings. On an edge, press Alt after the drag has started, since Alt and a click on an edge adds a point.
- The Measure tool (M) gives the same readout, its ends caught by the points under the pointer, plus the slant of the line from the vertical and, for every stem the line crosses, the true thickness of that stem across it and the length the line runs inside it. Hold Shift while dragging to keep the line at 0, 45 or 90 degrees or at the font's italic angle. Every figure is in font units, in labels that stay the same size at any zoom and sit beside the line, never on the point measured. The line goes away when you let go.
- With the Measure tool, or holding Alt in any other tool, point inside the fill to read the thickness under the pointer between the two nearest sides, its angle and the slant of the stroke. The segment under the pointer is shaded from thin (blue) to thick (red), with its centre line and its thickness at both ends. Point at an outline instead to read the angle of that segment.
- With two or more points selected, their width and height stay on screen; with two on-curve points across a stem, the stem too.
- Every readout also compares across the font: the offset to the nearest metric line, cap height to x-height, the same point in up to two other masters with their stem, and the stem and sidebearings of up to two related glyphs (the ones typed in Context, otherwise n and o, H and O, or zero and one).

The readout sits over the canvas and never moves anything around it. Preferences, Canvas can keep it on screen until Escape or a click, and turns it off, as does View, Quick Measurements.

## Seeing more

- View in the inspector: Outline, Fill or Preview, node size, grid and snap. FormMark remembers these.
- Context in the bar draws other glyphs beside this one: type `nn@nn` to see the glyph between two n's, or **/a/b** for glyphs by name.
- Tracing image: Place image puts a picture from your computer behind the glyph, the em high, with opacity and size; unlock it to drag it into place. It stays on this computer and is not saved in the project.

## Standard stems

Each master keeps a list of standard stems: vertical stems (measured across, on x) and horizontal stems (measured up, on y), each with a name like X1 and a width in font units. Until you change them they are measured from the outlines. The Stems section of the inspector lists them; type a name or a width to change one, the plus beside Vertical or Horizontal adds one as wide as the selected (or first) stem of the glyph, and Auto stems learns the most common widths of the master from its glyphs (Font, Auto Stems does the same). Draw more and press Auto stems again to refine the list.

With Suggest stems on (View, Stem Suggestions):

- A green mark sits in the middle of every stem of the glyph that is exactly a standard stem.
- A stem within 8 percent of a standard stem gets a dashed mark and a label like 60 to 64 X1; click the label to make the stem that wide. The inner side moves; Alt and click moves the outer side. Fit glyph (Glyph, Fit Stems to Standard Stems) fits every such stem at once. Nothing changes until you click, and Undo takes it back.
- The rectangle tool snaps its width and height to a standard stem when they come within 8 pixels of one; hold Ctrl or Command to draw without snapping.
- Dragging a point across a stem suggests the standard widths with the other snap suggestions.

Font, Stem Analytics shows a histogram of every stem in the font per master, marks the standard stems under it, and offers the most common widths: Add vertical 60 adds one, Use dominant widths replaces the list. The standard stems are also the TrueType hinting stems (Font, TrueType Zones and Stems) and, when Font Info has no stem values of its own, the CFF stem snap values of built OTF fonts. Agents use `stems.list`, `stems.set` and `stems.auto`.

## Copy and paste

Ctrl or Command C copies the contours with a selected point (or the whole glyph) as SVG, which drawing apps paste. Paste adds SVG path data or a whole SVG document from the clipboard to the glyph. An agent can fit an SVG icon to the grid with `glyph.paste_svg` and `fit`.

## Keys

Help, Keyboard Shortcuts (Ctrl or Command and slash) lists every key.
