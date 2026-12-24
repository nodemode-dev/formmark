# Drawing

Double-click a glyph in the grid, or select it and press Enter, to open it on the canvas. All glyphs (or Escape with nothing selected) goes back to the grid. Page Up and Page Down step through the glyphs.

The canvas shows the glyph's metric lines (descender, baseline, x-height, cap height, ascender), its width line, and in an icon set the icon grid. Rulers run along the top and left. The inspector on the right shows the glyph, the selection, transforms, shape settings, the view and a tracing image.

Every change is one step in the shared undo history (Edit, Undo), the same history agents use.

## Tools

| Tool | Key | How |
| --- | --- | --- |
| Select | V | Click a point; Shift adds or removes; drag a box to select (Shift adds, Alt removes). Drag points with their handles; Shift keeps to one axis; hold Ctrl or Command to drag without snapping. Click a segment to take its two ends, double-click it for the whole contour. Double-click a point to make it smooth or a corner. Alt-click a segment to add a point. Alt and drag a point pulls handles out of it; Alt, Shift and drag slides it along its outline (see Handles below). Drag the width line to change the width. |
| Pen | P | Click for corner points, drag for smooth curve points; hold Alt while dragging to set only the next curve's handle, for a corner between two curves. Click the first point to close; start on the end of an open contour to continue it. Enter or Escape stops. |
| Curvature | C | Click points and FormMark draws a smooth curve through them. Click the first point to close. |
| Pencil | N | Draw freehand; FormMark fits few points and smooth curves to the stroke. Draw over an outline to redraw that part of it (see The pencil below). Shift draws a straight line. |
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

## Handles

- **Pull handles out of a point:** hold Alt (Option on a Mac) and drag a corner or a point without handles. One handle follows the pointer and the other goes the opposite way, so the point comes out smooth; Shift keeps the handles to 45 degree steps. When only one side of the point is a straight line, only that side gets a handle. Escape drops it.
- **Add handles, Remove handles** and **Balance** are in the inspector's Selection and in the Path menu. Add handles gives the straight lines at the selected points handles a third of the way along, and the shape stays the same until you move one. Remove handles takes them away again; a curve left without any becomes a straight line.
- **Double-click** a corner between two straight lines to make it smooth, handles included.
- **Slide a point:** hold Alt and Shift and drag a point on the outline. It moves along the curve as far as the points on either side, and the outline keeps its form. Between straight lines a corner moves along the line.
- **Tunni Lines:** select a point or a curve, and a dashed line joins the two handles of each curve there, with how far each handle reaches towards the place where the two would meet, in percent. Drag the line to move both handles together and make the curve tighter or softer; hold Shift to make both reach equally far; double-click the line to balance them. View, Tunni Lines turns them off.

TrueType curves share handles between points, so these tools ask you to use Path, Convert to Cubic Curves first. It gives every curve two handles of its own without moving the outline, and a built TTF gets TrueType curves again.

With Match Moves on, pulling, adding, sliding and balancing are done in every master whose points match.

## The pencil

Draw with the pencil (N) from one place on an outline to another, and the stroke replaces the part it runs along; the rest stays exactly as it was. Start at the end of an open contour to carry it on, and finish on its other end, or on another open contour's end, to close or join them. A stroke that touches nothing is a new contour. Hold Ctrl or Command to draw a new contour over an outline, or turn off Pencil redraws outlines in the inspector's Drawing section. Redrawing changes only the master you are in; Match masters brings the others in line afterwards ([[Variable-Fonts]]).

Smoothness in the same section says how far the curves may stray from the stroke, and Corner how sharp a turn has to be to become a corner.

## Outline check

With Check as I draw on (inspector, Outline check, or View, Check Outline as I Draw), FormMark looks over the outline after every change and rings what may be wrong. The list says what each one is. Point at a row to see its ring, click it to go there, press Fix to repair that one, or Fix all for everything it can repair.

It looks for open contours, points on top of each other, very short segments, needless points in a line, almost straight lines, flat edges a unit or two off a metric line, missing extreme points, curves that bend both ways, handles of no length, almost straight handles, handles that are too long or very uneven, almost smooth points, contours that run the wrong way, and coordinates between units.

**Font, Outline Audit** (or Whole font) does the same for every glyph: untick the kinds you meant to draw that way and press Fix ticked. A repair is only made when it leaves fewer problems than before. A point added or removed is added or removed in every master whose points match, so the masters still interpolate, and Undo takes the whole repair back.

## Moving and transforming

- **Adaptive** (in the bar over the canvas) lets the smooth points and handles between the one you move and the next corner or extreme move part of the way along, so a round shape stays round. It works for dragging, nudging and guides.
- **Sidebearings** (beside it) keeps the glyph's left and right sidebearings when the outline changes, and the width follows. Off, the width stays.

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

**A guide can hold its points.** Double-click a guide to make it hold every point and handle that lies on it: they get a small diamond, and dragging the guide moves them all. Points that come to lie on the guide later are held too. Double-click again to let them go, and hold Ctrl or Command to drag the guide alone. With Adaptive on, the curves beside the held points follow part of the way. Glyph, Guide Holds Its Points does the same from the menu.

## Quick measurements

With Quick Measurements on (View, Quick Measurements, Ctrl or Command, Shift and M), the canvas reads measurements without the Measure tool:

- Point at one point, then at another, to read the distance between them, the angle and dx and dy. Hold Alt (Option on a Mac) to keep the first point and measure several points from it.
- Select a point to read the straight lines on both sides of it: each line's length, its angle when it slopes, and how far it goes across and up along dotted lines, with the point's own position beside it. Curves are left out. View, Line Measurements turns this off on its own.
- Press Alt while dragging a node, a handle or a contour's edge to read the offset from where the drag began, the stem and bar the point makes and how much they changed, and the change in both sidebearings. Press it after the drag has started: Alt first pulls handles out of a point, and adds a point on an edge.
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
