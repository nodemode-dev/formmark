---
name: truetype-hinting
description: FormMark's own TrueType hinting in a running FormMark, alignment zones and stem widths, manual hints per glyph (align, links, interpolate, shift, anchor, round, deltas), the native autohinter, the pixel preview through FormMark's bytecode interpreter and building hinted TTFs. Use when a font's TTF should be hinted, a glyph renders badly at small sizes, or a person asks about hints.
---

# TrueType hinting

FormMark hints TrueType fonts itself: each glyph keeps a list of hint commands per master, the build compiles them into TrueType bytecode (cvt, fpgm, prep and each glyph's instructions), and glyphs without hints of their own get FormMark's autohint. ttfautohint stays a separate choice in `build.font`.

## Zones and stems

`hint.list` answers a master's zones and stems with the glyph's hints. Until they are saved, zones and stems are measured from the outlines and metrics (`automaticZones` true): baseline, x-height, cap height, ascender and descender with the overshoot of round letters, and the dominant stem widths `X1` (vertical stems, x axis) and `Y1` (horizontal bars, y axis).

`hint.zones` stores them with a master: `reset: true` keeps what is measured now so it can be edited, `zones` and `stems` as JSON lists replace them, `clear: true` goes back to following the outlines, `all_masters: true` does it for every master. A zone is `{name, axis, pos, overshoot}`: `pos` is the flat edge, `overshoot` how far round shapes pass it (negative below). A stem is `{name, axis, width}`. Below about three quarters of a pixel an overshoot is flattened onto its zone.

## Hints

A hint is `{cmd, axis, ...}` with points as `[contour, index]` from `glyph.get`. `axis` y fits heights to the pixel grid, x fits widths. Hints run in their order, y first then x; then untouched points are smoothed between the hinted ones; final deltas run last.

- `align {pt, zone}`: puts the point on a zone of the same axis (the flat edge, or the overshoot when the point is a round extreme).
- `link {from, to, stem, round, min}`: places `to` at its distance from `from`, rounded, at least one pixel; with `stem` the stem width is used when the drawn distance is close to it. An untouched `from` is rounded first.
- `double {a, b, stem}`: both edges of a stem, kept around their middle with a whole number of pixels between them.
- `interpolate {pt, a, b}`: keeps the point in proportion between two points hinted before it.
- `shift {pt, ref}`: moves the point as far as `ref` moved.
- `anchor {pt}` touches the point where it is; `round {pt}` rounds it to the grid.
- `delta {pt, ppem, shift, phase}`: moves the point by `shift` pixels (a multiple of 1/8 from -1 to 1) at `ppem` (a size or `[from, to]`); `phase` middle runs in order, final after smoothing.

`hint.add` takes one hint or a list (`at` inserts before a position), `hint.change` merges fields into one hint or moves it with `to`, `hint.remove` takes positions or `all: true`. Each is one undo step and is checked: the points must exist, zones and stems must exist on the same axis. Changing a glyph's outline can leave a hint pointing at a point that is gone; `hint.list` marks it `missing` and the build skips it.

## The autohinter

`hint.autohint` writes FormMark's autohint into glyphs so a person can start from it and edit: zone alignments, links or double links for the stems it finds, interpolations and rounding for the other edges, shifts for the other points of an edge. Glyphs with hints are left alone unless `replace: true`; `names` limits it, `all_masters: true` runs every master. Glyphs without hints get the same autohint at build time anyway.

## Looking at the result

`hint.preview {name, ppem}` renders the glyph through FormMark's TrueType bytecode interpreter, hinted and unhinted, as monochrome bitmaps (`rows` top to bottom, `#` is ink, `x0` the left pixel, `y0` the top edge above the baseline). Check several sizes, for example 9 to 24, and compare stems: they should be even and the tops of letters on one row. `hint.program` shows the compiled assembly.

In the window, the TrueType hints tool on the canvas picks points, the inspector's TrueType hints section adds and edits hints and shows the pixel preview, and the Hints button draws the hints on the outline.

## Building

`build.font` with `hinter: "formmark"` hints static TTFs (and their WOFF and WOFF2) with FormMark's hints; `hint: true` also hints OTFs with otfautohint. The notes say how many glyphs used their own hints, how many the autohint, and how many hints were skipped. Variable TTFs are left unhinted. `hinter: "ttfautohint"` uses ttfautohint instead and ignores FormMark's hints. Run `build.verify` on the folder afterwards.

## Traps

- Hints belong to one master; autohint or add them in each master, or with `all_masters`.
- Instances built from axes use the first master's hints with zones blended between masters when every master stores the same zone and stem names.
- Hints address points by position; after redrawing a glyph run `hint.list` and fix or remove hints marked `missing`.
