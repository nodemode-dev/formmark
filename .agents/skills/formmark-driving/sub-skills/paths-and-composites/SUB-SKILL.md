---
name: paths-and-composites
description: Remove overlap, booleans, path direction, extremes, simplify, offset, stroke, rounded corners, ink traps, slant, the knife and previews, plus accented and composite glyphs from components and anchors, in a running FormMark. Use when changing outlines or building composites.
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

## The operations

- Clean up an outline after drawing or importing: `path.remove_overlap`, then `path.correct_direction` (outer contours counter-clockwise, counters clockwise), then `path.add_extremes`. Curves stay curves.
- `path.remove_redundant` drops points on a straight line between their neighbours; `path.simplify` with a `tolerance` in units merges curves across smooth points.
- `path.offset` with a positive `distance` grows and a negative one shrinks; `path.stroke` turns open or closed contours into a stroke outline with `width`, `cap`, `join`, `miter` and `dash` like `40 20`.
- `path.round_corners` with `radius` (and `smooth` for a softer fillet), `path.ink_trap` with `depth` and `width`, `path.slant` with `angle` (and `correct` to keep stems and horizontals).
- `path.knife` with `x1, y1, x2, y2` cuts along a line whose two ends lie outside the fill. It is refused when an end is inside, or when the line misses the outline.

## Components and anchors

- `glyph.build` makes a composite from Unicode decomposition: `{name: "Aacute"}` adds the glyph when missing and sets components `A` and `acutecomb`, placed by anchors. It uses `acutecomb.case` over capitals when the project has it. It is refused, naming the part, when a part's glyph is missing: add and draw that glyph first.
- Anchors: bases carry `top` and `bottom`, marks carry `_top` and `_bottom`. `glyph.add_anchor` adds or moves one in every master; `glyph.set_anchors` replaces a master's list. After anchors change, `glyph.align_components` moves the marks onto them. Without anchors, marks are centred and lifted by how far the base rises above the x-height.
- `glyph.add_component` and `glyph.set_components` place components by hand; a glyph cannot contain itself through any chain.
- Components are live: edit `A` and every glyph that uses it changes. `glyph.users` lists those glyphs before an edit that would surprise the person. `glyph.decompose` turns components into editable outlines.

## Traps

- Booleans with every contour or none given are refused for subtract, intersect and exclude: there is nothing on the other side.
- Point and contour numbers change after any operation. Read the glyph again before the next one.
- Paths are edited one master at a time (`master`, the first when left out); components and anchors added with `add_component` and `add_anchor` go to every master unless `all_masters` is false.
