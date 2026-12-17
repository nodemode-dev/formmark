# Font basics

A font project in FormMark is a glyph set with font info, metrics and features. This page covers the font view, Font Info, glyph info, character sets, spacing, metrics keys and the text preview. Every action here is also a command, so agents and the command line can do the same work.

## The font view

The bar above the glyph grid filters what you see:

- **Search** matches glyph names as you type.
- **Category** and **Script** narrow to letters, marks, figures or punctuation, and to Latin, Greek, Cyrillic, Arabic, Hebrew and more.
- **Show** picks glyphs with a colour mark, glyphs made only of components, empty glyphs, or glyphs left out of export.
- The **size** slider makes the cells larger or smaller.
- The **list** button switches to a table with name, Unicode, category, script, width, left and right sidebearings and colour mark.

## Font Info

Font, Font Info (Ctrl+Alt+I, Command+Option+I on a Mac) opens names, designer, licence and links, version, weight and width classes, the vertical metrics with their OS/2 and hhea twins, italic angle, underline and stems. Each field is saved as you leave it, as one undo step. **Set OS/2 and hhea from the metrics** fills the typo, win and hhea values from the ascender, descender and line gap, with the win values covering the tallest and deepest glyphs.

## Glyph info

With a glyph open, the inspector shows its category and script, a colour mark, whether it is exported, a note, and its metrics keys. Left and right sidebearings are fields there too.

## Character sets

Font, Character Sets lists the sets FormMark knows (Latin Basic, Latin-1, Latin Extended-A, B and Additional, Greek, Cyrillic, Hebrew, Arabic, punctuation, currency and figures). The report shows what the font has and lacks in each; **Add the missing glyphs** adds them with their standard names and Unicode values, and builds accented letters from their parts where the parts exist.

## Spacing

Font, Spacing (Ctrl+Alt+K, Command+Option+K) sets a line of glyphs with their sidebearings shaded. Type any text, or **/name** for a glyph by name, or pick a control string such as `nnonoo` and `HHOHOO`.

- Click a glyph to select it; its left, right and width are fields in the bar.
- Alt with the arrows moves the left side by one unit, Alt and Shift the right side; add Ctrl (Command) for ten.
- The arrows alone move the selection along the line; double-click a glyph to open it.
- **Propose Spacing** measures sidebearings for the glyphs in the line by rule and applies only the ones you check; see [[Kerning-and-Features]].

Font, Sidebearings and Widths (Ctrl+Alt+M, Command+Option+M) changes many glyphs at once: set or add to the left, right or width, fill the list with figures, lowercase, punctuation, a script or marked glyphs, and **Make Tabular** to give figures one width, each centred.

## Metrics keys

A metrics key ties one side of a glyph to another glyph. In the glyph info, write:

| Key | Means |
| --- | --- |
| `=n` | the same as n's side |
| `=|n` | n's other side, so b's left can follow d's right |
| `=o+10`, `=o-10`, `=n*0.5` | n or o's side, changed by the number |

When a glyph changes, the glyphs that follow it are respaced at once, through chains up to five long. Font, Apply Metrics Keys respaces the whole font.

## Text preview

Font, Text Preview (Ctrl+Alt+P, Command+Option+P) sets text in the open font with real shaping: features, kerning, Arabic joining and right-to-left and mixed text all work as they would in an app.

- Size, tracking and line height are sliders; **Waterfall** shows the first line at seven sizes.
- Type features to turn on or off, such as `smcp -liga`, or click the font's features shown as chips under the text.
- **Samples** fills in text for Latin, Arabic, Hebrew, Greek, Cyrillic and mixed scripts.
- The font menu compares with any font installed on your computer.
- **Proof as PDF** prints the preview; choose Save as PDF in the print dialog.

Editing a glyph changes it in the preview straight away; spacing and kerning follow a moment later.

## For agents

The commands behind this page are `font.get_info`, `font.set_info`, `font.set_metrics`, `font.glyphs`, `font.charsets`, `font.charset_report`, `font.add_glyphs`, `glyph.set_info`, `glyph.set_metrics`, `glyph.set_metrics_keys`, `font.apply_metrics_keys`, `font.set_tabular`, `font.preview_binary`, `font.system_fonts` and `font.reference_binary`. See [[Agents-and-MCP]].
