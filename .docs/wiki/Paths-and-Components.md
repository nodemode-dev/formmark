# Paths and components

The Path menu holds the operations that change outlines as a whole: cleaning them up, combining them, growing, stroking and cutting them. Components and anchors build accented and composed glyphs out of others, so a change to one glyph reaches every glyph built from it.

Every operation runs in the engine. The menu, the command line and an agent's tools give exactly the same points, and each operation is one step in the shared undo history.

## What an operation acts on

Select a point on a contour to choose that contour. With nothing selected, most operations act on the whole glyph.

| Operation | Acts on |
| --- | --- |
| Remove Overlap, Add Extremes, Simplify, Offset Outline, Outline Stroke | The contours with a selected point, or every contour |
| Union, Subtract, Intersect, Exclude | The selected contours against all the others. Subtract cuts the selected contours out of the others |
| Round Corners, Ink Trap | The selected corner points (Round Corners takes every corner between straight lines when none is selected) |
| Correct Path Direction, Remove Redundant Points, Slant | The whole glyph |
| Flip Horizontal, Flip Vertical, Rotate 90 Degrees | The selected points with their handles, or the whole glyph with its components and anchors |
| Add Handles, Remove Handles | The selected points |
| Balance Handles | The curves at the selected points, or every curve |
| Convert to Cubic Curves | The open glyph in every master, or every glyph of the font when none is open |

## Flipping and rotating

**Flip Horizontal** mirrors left to right, **Flip Vertical** top to bottom, and **Rotate 90 Degrees Left** and **Right** turn a quarter, each about the centre of the selection. On the canvas W and E flip, and T, S and L held while you drag turn, scale and slant: see [[Drawing]].

## Handles

**Add Handles** turns the straight lines at the selected points into curves you can bend, **Remove Handles** does the reverse, and **Balance Handles** evens out the two handles of each curve. **Convert to Cubic Curves** turns TrueType curves into cubic ones with two handles each, without moving the outline. On the canvas you can pull handles out of a point, slide a point along its outline and drag Tunni Lines: see [[Drawing]].

## Cleaning up

- **Outline Audit** (Font menu) looks over every glyph for drawing problems and repairs the kinds you tick: see [[Drawing]].
- **Remove Overlap** (Ctrl+Shift+O, Command+Shift+O on a Mac) merges overlapping contours into one clean outline. Curves stay curves, and contours keep their starting points where they can.
- **Correct Path Direction** (Ctrl+Shift+R) turns outer contours counter-clockwise and counters clockwise, as fonts expect, without moving a point.
- **Add Extremes** puts points where curves reach their furthest left, right, top and bottom, which hinting and many tools need.
- **Remove Redundant Points** removes points on a straight line between their neighbours, and points on top of the point before.
- **Simplify** merges neighbouring curves across smooth points wherever one curve stays within the tolerance, in units.

## Combining

Union, Subtract, Intersect and Exclude combine the selected contours with the rest. For a circle cut out of a square, draw both, select a point on the circle and choose Subtract.

## Offset, stroke, corners and slant

These open a small dialog on the right. The canvas shows the result as a dashed outline while you change the numbers, with the count of contours and points it would make; Apply makes it, Cancel or Escape leaves the glyph as it was.

- **Offset Outline** grows the outline by a distance, or shrinks it with a negative distance, with round, miter or bevel corners.
- **Outline Stroke** turns lines into filled outlines: a width, butt, round or square ends, miter, round or bevel corners, a miter limit and dashes such as 40 20. Open contours can be stroked too. Keep the original contours to stroke a copy.
- **Round Corners** replaces corners between straight lines with a circular arc of the radius. Smooth fillet gives a softer curve whose curvature flows into the straight lines.
- **Ink Trap** cuts a notch into a corner, so that ink spreading at small sizes does not fill it.
- **Slant** leans the glyph about the baseline. Rotation correction keeps horizontal strokes level and stems closer to their upright thickness.

## The knife

Pick the knife (K) and drag a line across the filled outline. FormMark cuts along it, and the pieces meet exactly on the cut. Both ends of the line must lie outside the fill; inside a counter counts as outside.

## Align and distribute

Align Left, Right, Top, Bottom and the two centres line up the contours with a selected point against their combined box. With one contour selected, it lines up against the glyph's width and between the descender and the ascender, so Align Centres Horizontally centres an icon. Distribute Horizontally and Vertically space three or more contours evenly.

## Components

A component is another glyph placed inside this one: a live reference, not a copy. Edit the original and every glyph that uses it changes, in the grid and on the canvas at once.

- **Build composite** (in the inspector, or Glyph, Build Composite) makes an accented or composed glyph from its Unicode decomposition. Building Aacute gives components A and acutecomb, placed by their anchors. FormMark adds the glyph if it is missing, and uses acutecomb.case over capitals when the project has it. The parts must exist first.
- The inspector lists the glyph's components. Click one to open its glyph.
- **Decompose Components** (Glyph menu) turns components into the glyph's own outlines, so they can be edited separately.

## Anchors

Anchors are named points that say where marks attach. A base glyph such as A carries `top` and `bottom`; a mark such as acutecomb carries `_top` (or `_bottom`) where it meets the base. Aligning a composite moves each mark's `_top` onto the base's `top`.

Add anchor in the inspector adds the next useful one (`top`, `bottom`, `_top`, `_bottom`) at the outline's centre, at its top or bottom. Change an anchor's name, x or y in its row, or remove it with its close button. Anchors show on the canvas as named diamonds. After moving anchors, Align components puts the marks back on them. Without anchors, a mark is centred over the base and lifted by as much as the base rises above the x-height.
