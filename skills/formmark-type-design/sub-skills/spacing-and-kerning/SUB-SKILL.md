---
name: spacing-and-kerning
description: Spacing a font in FormMark from its control glyphs, setting sidebearings in batches, kerning by groups with exceptions only where needed, and proofing pairs in real words. Use when asked to space, respace or kern a font.
---

# Spacing and kerning

## Spacing comes first

Good spacing makes most kerning unnecessary. Space with the control glyphs:

1. `H`: the same sidebearing both sides; the space between two `H`s should match the space inside `H`.
2. `O`: smaller sidebearings than `H`, because round sides bring less white space to the gap.
3. `n` and `o` the same way for the lowercase; `n` slightly more on the left than the right.
4. Every other glyph borrows: straight sides take the `H` or `n` value, round sides the `O` or `o` value.

`cmd_assist_space` proposes sidebearings by measuring white space against a reference glyph; nothing changes until you apply. Apply each group (uppercase, lowercase, figures, punctuation) as one `formmark_batch` of `glyph.set_metrics` steps.

Read the current sidebearings compactly with `cmd_agent_glyphs`: each line is name, Unicode values, width, left, right.

## Kerning by groups

- Put glyphs that share a side shape in one kerning group: `O C G Q` share a left side; `H I` and every straight-sided capital share both. `cmd_kern_group` makes or changes a group.
- Kern group to group. One pair `public.kern1.O` with `public.kern2.A` covers dozens of glyph pairs.
- Use an exception (a glyph pair inside a group pair) only when one member really differs, and say why.
- `cmd_assist_kern` proposes values for pairs; apply with `kern.set` in one batch, only where the change is at least 10 units.
- `cmd_agent_kerning` reads every pair and group compactly.

## Proofing

`cmd_kern_words` with a left and right character gives real words that hold the pair; check the pair in those words, not in isolation. Typical first pairs: `T o`, `V a`, `A V`, `L T`, `P a`, `r comma`, `f quoteright`. Look at `formmark://proof.html` after each round.

## Traps

- Kerning to fix spacing: if a glyph needs the same kern with most partners, its sidebearing is wrong.
- Over-kerning: values that close gaps completely make words look tighter than the rest of the text.
- Locks: a locked pair (`cmd_kern_lock`) is the person's decision; leave it.
