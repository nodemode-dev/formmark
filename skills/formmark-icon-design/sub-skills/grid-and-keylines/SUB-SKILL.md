---
name: grid-and-keylines
description: The icon grid, its padding and the keyline shapes that make circles, squares and tall or wide icons look the same size in FormMark. Use when starting a set or when icons look unevenly sized.
---

# Grid and keylines

## The grid

- 24 by 24 is the common default for interface icons; 16 or 20 for dense toolbars; 32 or 48 for illustrative sets. `cmd_icon_set_grid` changes it.
- Keep a padding of 2 units on a 24 grid (the live area is 20 by 20). Nothing but a deliberate overhang crosses it.
- Put points on whole grid units, or on halves for odd stroke widths, so edges land on pixels at 1x.

## Keyline shapes

Equal boxes do not look equal. On a 24 grid with 2 padding, a common keyline set:

| Shape | Size on the grid |
| --- | --- |
| Circle | 20 across |
| Square | 18 by 18 |
| Portrait rectangle | 16 wide, 20 tall |
| Landscape rectangle | 20 wide, 16 tall |

A circle needs to be larger than a square to look as large, because it covers less area. Triangles need their point to reach past the square's edge for the same reason.

## Centring

Centre by eye, not by bounding box: an icon heavy on one side (a play triangle, a speech bubble with a tail) moves slightly toward its light side so its weight sits in the middle.

## Checking

`cmd_icon_check_set` reports points off the grid and shapes outside the padding. View the set at small size with `formmark://png/24/NAME.png` for each icon; uneven sizes show at once.
