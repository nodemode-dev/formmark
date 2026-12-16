---
name: font-basics
description: A font's info and vertical metrics, the glyph table, character sets and missing glyphs, sidebearings, tabular figures, metrics keys and the preview font in a running FormMark. Use when working in a project of kind font.
---

# Font basics

Font info, glyph data, character sets, spacing and metrics keys in an open font project. Each change is one undo step; read commands change nothing.

## Read first

1. `font.get_info` gives the master's info with UFO field names (`familyName`, `unitsPerEm`, `openTypeOS2TypoAscender`, `postscriptStemSnapH` and so on).
2. `font.glyphs` lists glyphs with Unicode, category, script, width, components, mark and export flag. Filter with `category`, `script`, `mark` (hex or `any`), `components`, `empty`, `search`, or `names` for a few glyphs; `sides: true` adds left and right sidebearings, which is slow on big fonts unless `names` is given.
3. `font.charsets` lists the character sets; `font.charset_report` with `charset` says what the font has and lacks.

## Change

- `font.set_info` with one UFO `field` and its `value` as text; stems are numbers separated by spaces or commas. `font.set_metrics` with `ascender`, `descender`, `x_height`, `cap_height` and `line_gap` sets the vertical metrics and, unless `sync` is false, fills OS/2 and hhea from them.
- `font.add_glyphs` with `names`, a `range` like `0100-017F` or a `charset` like `latin-ext-a` adds glyphs with standard names and Unicode values and builds accented letters from components where the parts exist (`build: false` leaves them empty).
- `glyph.set_info` sets a glyph's `note`, colour `mark` (hex, or empty to clear) and `export` flag.
- `glyph.set_metrics` with `names` and `left`, `right` or `width` sets sidebearings; `delta: true` adds instead; `all_masters: true` changes every master. Glyphs following them by metrics keys are respaced and listed in `followed`.
- `font.set_tabular` gives the named glyphs one width (the widest when `width` is left out), each centred.

## Metrics keys

`glyph.set_metrics_keys` with `name` and `left`, `right` or `width` as expressions: `=n`, `=|n` (n's other side; `=|o` on o's right copies its own left), `=o+10`, `=n*0.9`, `=(n+o)/2`. Empty clears a key. An expression updates whenever a glyph it names changes, in the same undo step, through any chain; one that would loop is refused and the loop is named. Setting a side with `glyph.set_metrics` replaces that side's expression. `font.apply_metrics_keys` respaces the whole font.

`font.generate_glyphs` makes glyphs from names (`aacute`, `uni0108`, `f_f_i`, `a.sc`, `A.alt`): composites placed by anchors, ligatures from parts, copies for small caps and alternates, with Unicode values; `dry_run` answers the plan. `selection.save`, `selection.list` and `selection.get` keep named sets of glyphs, or of nodes in one glyph, in the project.

## Preview

`font.preview_binary` answers a small OpenType (base64) with widths, features and kerning but empty outlines, for shaping only. Its `warning` is set when the features do not compile; report it to the person. `font.system_fonts` and `font.reference_binary` give installed fonts for comparison. The person sees the shaped text in Font, Text Preview; there is no command that renders it to an image.

## Traps

- Most of these refuse in an icon set; check `formmark_status` or `project.info` for `kind: font` first.
- Sidebearings of an empty glyph are null; set its `width` instead.
- `font.add_glyphs` skips names already present and says so; it never replaces a glyph.
- Metrics keys name glyphs, not characters: `=n`, not `=U+006E`.
