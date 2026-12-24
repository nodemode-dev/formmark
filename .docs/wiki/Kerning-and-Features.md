# Kerning and features

Kerning adjusts the space between particular pairs of glyphs, such as A and V. Features are the OpenType rules that substitute and position glyphs: ligatures, small caps, figures, Arabic joining, accents on letters and kerning itself. FormMark generates most features from your glyph names, anchors and kerning, and lets you write your own beside them.

## Kerning groups

Glyphs that share a shape on one side can share kerning. A V-shaped left side is shared by V, W and Y, so one group pair covers AV, AW and AY.

- A glyph's **left side group** is used when it comes second in a pair (the V in AV).
- A glyph's **right side group** is used when it comes first (the A in AV).

Open Kerning, Kerning Groups. Drag a glyph from the list onto a group card, or onto **New group** to start one named after it. The cross on a glyph takes it out; double-click a group's name to rename it. A glyph is in one group per side.

## Kerning in words

Kerning, Kerning (Ctrl+Alt+J, Command+Option+J on a Mac) sets a line of text in your font. Type any text or choose a language's word list.

- Click between two glyphs to pick the pair. The bar shows its value and where it comes from: the two groups, an exception, or a pair of glyphs.
- Alt with the arrows kerns by 5 units, with Shift by 1, with Ctrl (Command) by 50. The arrows alone move along the line.
- Drag the second glyph left or right, or type a value.
- **Exception** kerns these two glyphs apart from their groups. **Lock** keeps a pair's value through bulk changes.
- **Words with pair** fills the line with words that hold the pair.
- Right-click a pair for the same choices, a proposal by rule, and removing the pair.

Arabic and Hebrew words run right to left and kern the same way.

## The pairs table

Kerning, Kerning Pairs lists every pair. Filter by a name or kind, sort by name or value, and double-click a value to change it. Select rows (Shift for a range, Ctrl or Command to add one), then set, add, scale, lock, unlock or delete them together. **Scale** multiplies every unlocked pair; **Copy From Master** copies kerning into another master with a scale.

## Proposals by rule

FormMark can propose spacing and kerning from your outlines. It measures the white space beside each glyph, or between two glyphs, in thin horizontal slices, counts space only to a set depth so open shapes do not swallow too much, and matches it to a reference: H for capitals, n for lowercase, zero for figures. Nothing changes until you check the proposals you want and apply them.

- **Propose Spacing** is in the spacing view.
- **Propose Kerning** is in the pairs table; it can apply values to the glyphs' groups.

## The feature editor

Features, Feature Code (Ctrl+Alt+F, Command+Option+F) opens your feature code in the OpenType feature file language.

- Keywords, classes and numbers are coloured; glyph and class names complete as you type (Tab or Enter to accept).
- The code compiles as you type. An error is marked on its line with the message in the bar.
- Save with Ctrl+S (Command+S) or the button; Revert drops unsaved changes.

## Generated features

The list beside the editor shows what FormMark makes from your glyph set and keeps up to date:

| Feature | Made from |
| --- | --- |
| kern | kerning pairs and groups |
| mark, mkmk | anchors: `top` on letters, `_top` on marks |
| liga, dlig | names like `f_i`, `f_f_i`, `c_t.dlig` |
| case, smcp, c2sc | `.case` and `.sc` glyphs |
| frac, numr, dnom | `.numr` and `.dnom` figures with `fraction` |
| tnum, pnum, onum, lnum | `.tf`, `.pf`, `.osf` and `.lf` figures |
| sups, subs, sinf, zero, salt | `.sups`, `.subs`, `.sinf`, `.zero`, `.salt` glyphs |
| ss01 to ss20 | `.ss01` to `.ss20` glyphs, with names you give them |
| init, medi, fina, isol | Arabic forms named with those suffixes, or encoded as presentation forms |

A feature gives each letter one replacement. When two glyphs claim the same letter, the closer name is used: I becomes `i.sc` rather than `dotlessi.sc`, and `caron` becomes `caron.salt` rather than `caron.alt`. Lock the feature to choose the other one.

Uncheck a feature to stop generating it. **Lock** copies its code into your code, where you can edit it; from then on it is yours. A feature you write yourself is never generated. **Languages** adds language systems such as `latn TRK` beside the scripts FormMark finds in the font.

## Features in the preview

Text Preview shows the font's features as chips under the text. Click once to turn one on, again to turn it off, and again to leave it as apps apply it.

## Icon fonts

In an icon set, every icon can be typed by a word when the icon font is used with ligatures on: its name, or the word in the Icon panel's **Ligature word**.

## For agents

The commands are `kern.list`, `kern.resolve`, `kern.set`, `kern.adjust`, **kern.lock**, `kern.bulk`, `kern.groups`, `kern.group`, `kern.rename_group`, `kern.copy_master`, `kern.scale`, `kern.words`, `assist.space`, `assist.kern`, `features.get`, `features.set`, `features.check`, `features.generate`, **features.lock**, `features.set_generate`, `features.set_name`, `features.set_languages` and `icon.set_ligature`. See [[Agents-and-MCP]].
