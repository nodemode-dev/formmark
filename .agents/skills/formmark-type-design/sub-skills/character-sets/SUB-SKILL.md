---
name: character-sets
description: Choosing the characters a font needs in FormMark, building accented and composite glyphs from components and anchors, and adding many glyphs in one batch. Use when extending a font to a language or a standard character set.
---

# Character sets and composites

## What a font needs

`cmd_font_charsets` lists the sets FormMark knows; `cmd_font_charset_report` with a set name says which characters are present and which are missing. Start from the basic Latin set, then add what the person's languages need. Ask which languages matter before adding a large set: every glyph is drawing, spacing and kerning work.

## Components, not copies

An accented letter is a base glyph plus a mark, placed by anchors.

1. Give each base glyph anchors where marks attach: `top` above the x-height or cap height, `bottom` below the baseline, `ogonek` and others where needed. `cmd_glyph_add_anchor` adds one; `cmd_glyph_set_anchors` sets them all.
2. Give each mark the matching attaching anchor, written with a leading underscore: `_top`, `_bottom`.
3. `cmd_glyph_build` builds a composite from its name (`aacute` from `a` and `acutecomb`), placing the mark by the anchors.

Uppercase marks are usually flatter: draw `acutecomb.case` and friends for capitals when the lowercase marks look too tall above them.

## Many glyphs at once

Add glyphs as one `formmark_batch` of `glyph.add` steps (or `cmd_font_add_glyphs` for a list of names), then build the composites in a second batch of `glyph.build` steps. Each batch is one undo step, so the person can take back a whole set if it is wrong.

## Checking

`cmd_agent_glyphs` lists every glyph with its Unicode values; a composite with no outline of its own shows the base's width. Proof accented letters beside their bases on `formmark://proof.html` and check marks sit at one height across the set.
