---
name: paths-and-composites
description: Curve handles (add, remove, balance), sliding points, guides that carry points, checking and repairing outlines, remove overlap, booleans and live (non-destructive) booleans, flipping, rotating, scaling and slanting chosen contours, path direction, extremes, simplify, offset, stroke, rounded corners, ink traps, slant, the knife and previews, plus accented and composite glyphs from components and anchors, in a running FormMark. Use when changing outlines or building composites.
---

# Paths and composites

Path operations, components and anchors in a running FormMark. Every operation below is one engine command, so it is one undo step and the window shows the result at once. Contours and points are numbered from 0 in the order `cmd_glyph_get` lists them.

## Preview before changing

`path.preview` answers what any operation would make without changing the glyph: `{name, op, params}` where `op` is the operation's short name (`offset`, `stroke`, `simplify`, `boolean`, `knife` and so on) and `params` is a JSON string of that operation's own arguments. It returns `svgPath`, `contours`, `points` and `outline`, and the real command then gives exactly `outline`. Preview when the person asked for a look, or before any operation whose size you are guessing (offset distance, stroke width, corner radius).

## Choosing what an operation acts on

| Argument | Meaning | Used by |
| --- | --- | --- |
| `contours` | Contour numbers like `0,2`; every contour when left out | remove_overlap, add_extremes, simplify, offset, stroke |
| `contours` with `op` | The contours to combine with; the others are what they act on. `subtract` cuts the given contours out of the rest | boolean |
| `points` | `contour:point` pairs of on-curve corners like `0:3,1:7`; every eligible corner when left out | round_corners, ink_trap (required) |
| `contours`, `points` or neither | What to flip, scale, slant or rotate; neither means the whole glyph with its components and anchors | transform |

## Flip, scale, slant and rotate

`path.transform` changes the chosen contours or points about the middle of their own box: `{name: "A", flip: "horizontal", contours: "0"}` mirrors contour 0 left to right, `vertical` top to bottom, and `rotate` (degrees, counter-clockwise), `scale_x`, `scale_y` (percent) and `slant` (degrees) may be given with it or alone; they happen in the order flip, scale, slant, rotate.

- A whole contour keeps its path direction when it is flipped, so no `path.correct_direction` is needed after it. Point numbers in a flipped contour run the other way from the same first point; read the glyph again before naming points.
- `origin` moves the fixed point: `bottom` keeps the box's lower edge, `baseline` keeps y 0, `origin` uses 0, 0.
- The masters of a variable font must be flipped alike or they stop interpolating: pass `all_masters: true`, and each master is flipped about its own centre in one undo step. Masters listed in `skipped` have other points and were not changed.
- The advance width stays. To mirror a glyph with its width scaled, or to move it, use `glyph.transform`.
- For the mirrored half of a symmetric shape, send the outline with the contour in it twice (`glyph.set_outline`), then flip the second one. `path.preview` does not cover `path.transform`; flipping again undoes a flip.

## Handles and points

- `path.add_handles` gives the straight segments at `points` handles a third of the way along; the shape stays until a handle moves. `path.remove_handles` takes them away, and a segment left without any is a line. `path.balance` evens out the two handles of each curve at `points`, or of every curve.
- `path.slide_point` moves one on-curve point along its outline and keeps the shape: `amount` 0 to 1 goes towards the next point, negative towards the one before.
- `glyph.move_guide` moves a guideline and every point and handle on it, so a height or a stem edge changes in one step; `carry: false` moves the guide alone. A guideline with `magnet: true` in `glyph.set_guidelines` does the same when the person drags it on the canvas.
- These need cubic curves: `path.to_cubic` converts TrueType curves exactly, in every master, for `names` or the whole font. Pass `all_masters: true` to the handle commands when the font has more than one master, or the glyph stops interpolating.

## Checking outlines

- `audit.font` counts the problems of each kind and names the glyphs; `audit.glyph` says where each one is and whether it can be repaired. `audit.fix` repairs them in `names` (every glyph when left out), all kinds or only those in `checks`, as one undo step. A repair that would leave as many problems as before is not made, so some stay: read `audit.glyph` again and look.
- Report the counts and ask before repairing a whole font: slightly uneven handles or an edge just off a metric line can be meant. Leave out the kinds the person wants to keep.
- Coordinates between units (`fraction`) are only looked at when `checks` names them.

## The operations

- Clean up an outline after drawing or importing: `path.remove_overlap`, then `path.correct_direction` (outer contours counter-clockwise, counters clockwise), then `path.add_extremes`. Curves stay curves.
- `path.remove_redundant` drops points on a straight line between their neighbours; `path.simplify` with a `tolerance` in units merges curves across smooth points.
- `path.offset` with a positive `distance` grows and a negative one shrinks; `path.stroke` turns open or closed contours into a stroke outline with `width`, `cap`, `join`, `miter` and `dash` like `40 20`.
- `path.round_corners` with `radius` (and `smooth` for a softer fillet), `path.ink_trap` with `depth` and `width`, `path.slant` with `angle` (and `correct` to keep stems and horizontals).
- `path.knife` with `x1, y1, x2, y2` cuts along a line whose two ends lie outside the fill. It is refused when an end is inside, or when the line misses the outline.

## Live booleans

`path.boolean` changes the outline for good. A live boolean keeps its operands as ordinary, editable contours and components and computes the result whenever the glyph is drawn: the canvas fills the result and dashes the operands, and builds, previews, stems and exports (`.glyphs`, VFJ, SFD, icons) use the result. `.fmark` and UFO keep the operands with the stack in each glyph's lib (`ai.formmark.booleans`).

- `boolean.add` with `{name, op, operands}`: `op` is union, subtract, intersect or exclude, and `operands` is an ordered list, the first being what the others act on: `c0` a contour, `k0` a component, `r0` the result of an earlier operation. `{name: "O", op: "subtract", operands: "c0 c1"}` then `{name: "O", op: "union", operands: "r0 k0"}` builds a stack. It goes to every master unless `all_masters` is false.
- `boolean.get` reads the stack, the result (`resultPath`, counts) and notes; `glyph.get` lists the stack in `booleans` and its `svgPath` is the result.
- `boolean.set` replaces the stack as JSON (to change an operation or reorder), `boolean.remove` drops one operation by number.
- `boolean.apply` makes the result the outline (aligned across masters) and drops the stack; `boolean.release` drops the stack and keeps the operands as drawn. Both take `names`, all glyphs with live booleans when left out, in one undo step.
- `boolean.check`, and `interp.check`, report a result that is not point-compatible across masters even though its operands are; variable builds refuse it. Move the operands so they overlap the same way in every master, or apply and fix by hand.
- When a contour is deleted or contours are reordered, the stack follows the contours it can still find; operands that are gone drop out.

## Components and anchors

- `glyph.build` makes a composite from Unicode decomposition: `{name: "Aacute"}` adds the glyph when missing and sets components `A` and `acutecomb`, placed by anchors. It uses `acutecomb.case` over capitals when the project has it. It is refused, naming the part, when a part's glyph is missing: add and draw that glyph first.
- Anchors: bases carry `top` and `bottom`, marks carry `_top` and `_bottom`. `glyph.add_anchor` adds or moves one in every master; `glyph.set_anchors` replaces a master's list. After anchors change, `glyph.align_components` moves the marks onto them. Without anchors, marks are centred and lifted by how far the base rises above the x-height.
- `glyph.add_component` and `glyph.set_components` place components by hand; a glyph cannot contain itself through any chain.
- Components are live: edit `A` and every glyph that uses it changes. `glyph.users` lists those glyphs before an edit that would surprise the person. `glyph.decompose` turns components into editable outlines.

## Traps

- Booleans with every contour or none given are refused for subtract, intersect and exclude: there is nothing on the other side.
- Point and contour numbers change after any operation. Read the glyph again before the next one.
- Paths are edited one master at a time (`master`, the first when left out); components and anchors added with `add_component` and `add_anchor` go to every master unless `all_masters` is false.
