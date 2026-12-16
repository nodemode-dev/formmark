---
name: kerning-and-features
description: Kerning groups, pairs, exceptions and locks, spacing and kerning proposals, OpenType feature code and generated features, and icon ligatures in a running FormMark. Use when kerning, spacing or writing features.
---

# Kerning and features

Kerning groups, pairs, exceptions and locks, rule-based proposals, and OpenType feature code with FormMark's generated features. Every change is one undo step; reads change nothing.

## Groups

- `kern.groups` lists groups and each glyph's groups. A glyph's `left` group is used when it comes second in a pair; its `right` group when it comes first. In UFO these are `public.kern2.NAME` and `public.kern1.NAME`.
- `kern.group` with `side`, `name` and `glyphs` adds glyphs, taking them out of their other group on that side; `replace: true` sets the members exactly; an empty list with `replace: true` removes the group and its pairs; `remove: true` takes glyphs out. `kern.rename_group` renames a group and every pair that uses it.

## Pairs

- Name a group in a pair as `@NAME`: `@A @V` is a group pair, `A @V` or `@A V` an exception, `A V` a glyph pair.
- `kern.resolve` with glyph names in reading order answers what applies between each neighbour, and from where (glyphs, exception, groups). Read it before changing anything.
- `kern.set` sets one pair; 0 removes it; `delta: true` adds. `kern.adjust` adds to whatever pair applies between two glyphs, or creates one at `level` groups, exception or glyphs.
- `kern.list` pages through pairs with `filter`, `kind`, `sort`, `min`, `max`, `offset` and `limit` (up to 5,000).
- `kern.bulk` sets, adds, scales or deletes many pairs (`A V -50; @T o -80`). `kern.lock` locks pairs so bulk changes, scaling, copying and `kern.set` skip them unless `force`.
- `kern.audit` lists exceptions (and which are redundant, equal to their group value), glyph pairs whose outlines collide or come closer than `distance`, and common pairs with no kerning that the rule would kern. `kern.exception` makes (`op: make`), removes or converts (`op: convert`, `to: groups`, `left` or `right`) one exception; `kern.remove_redundant` removes the redundant ones. Group pairs stay the source of truth: only convert to groups changes them.
- Right-to-left pairs (Hebrew, Arabic and other right-to-left letters, and their unencoded alternates) are stored in logical order, first glyph first; `kern.list` and `kern.resolve` mark them `rtl`, the audit and the spacing rule measure them in visual order, and builds place them in right-to-left lookups. `kind: rtl` lists only them.
- `kern.scale` multiplies a master's unlocked pairs; `kern.copy_master` copies between masters with a scale.
- `kern.words` gives words from twelve languages that hold a pair, to show the person.

## Proposals by rule

`assist.space` proposes sidebearings and `assist.kern` proposes pair values, measured from outlines against H, n or zero. They change nothing. Show the person the proposals and apply only what they accept, with `glyph.set_metrics` or `kern.bulk`. Never apply proposals unasked.

## Features

- `features.get` answers the person's code, the settings, and each generated feature with its code and state: `on`, `off` or `mine` (written in the person's code, so never generated).
- `features.check` compiles without changing anything; with `text` it checks code before saving. The error has the line and column in the person's code. Report it with the line.
- `features.set` replaces the person's code and answers the check. Keep the person's existing code: read it, change what was asked, write it back whole.
- Generated features: kern (with right-to-left pairs for Arabic and Hebrew), mark and mkmk from anchors (`top` on bases, `_top` on marks), liga and dlig from names like `f_i` and `f_f_i.dlig`, case, smcp and c2sc from `.sc`, frac from `.numr`, `.dnom` and `fraction`, figure sets from `.tf`, `.osf`, `.lf`, `.pf`, superiors, slashed zero, `ss01` to `ss20`, positional Arabic forms, and language systems from the scripts in the font.
- `features.set_generate` turns a generated feature off or on; `features.lock` copies its code into the person's code to edit by hand; `features.set_name` names a stylistic set; `features.set_languages` adds language systems like `latn TRK`.
- In an icon set, `icon.set_ligature` sets the word that types an icon; the icon's name is used otherwise.

## Traps

- A feature the person wrote wins: generating stops for that tag. Do not lock a generated feature over one they wrote.
- Locked pairs are refused by `kern.set` without `force`; ask the person before forcing.
- Kerning values are font units; negative tightens.
