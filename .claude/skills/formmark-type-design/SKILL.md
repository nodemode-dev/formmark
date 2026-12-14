---
name: formmark-type-design
description: "Use when asked to design, draw, extend, space, kern or finish a typeface, display font, monospace or variable family in FormMark, to add a language's letters, or to judge whether glyphs look right. Type design judgement for an agent: proportions, stems and contrast, overshoot, the control glyphs to draw first, accents from components and anchors, character sets, spacing by control glyphs, kerning by groups, proofing in words, masters and instances, and a release check before building. Pairs with formmark-driving, which names the tools; this pack decides what to draw and in what order. Not for icon sets (formmark-icon-design) or for changing FormMark's code (formmark-harness)."
license: Apache-2.0
metadata:
  product: FormMark
  pack-version: "0.12.0"
  audience: operating agent
---

# Type design in FormMark

A font is judged in words, not glyph by glyph. Every decision here serves rhythm: even colour on the page, letters that sit on one baseline and one x-height, and white space that is as deliberate as the black. FormMark gives the tools; this pack gives the order and the judgement. Tool names and arguments come from `formmark-driving` and the live server.

## Route first

| Task | Load |
| --- | --- |
| Proportions, stems, contrast, overshoot, the control glyphs, drawing a letter as points | `sub-skills/drawing-letters/SUB-SKILL.md` |
| Which characters a language needs, accents as components, anchors, building many glyphs at once | `sub-skills/character-sets/SUB-SKILL.md` |
| Sidebearings, spacing by control glyphs, kerning groups, pairs, exceptions, proofing in words | `sub-skills/spacing-and-kerning/SUB-SKILL.md` |
| Masters, axes, compatible outlines, instances, interpolation checks | `sub-skills/variable-families/SUB-SKILL.md` |
| The check before a build, what to build, verifying the files | `sub-skills/release/SUB-SKILL.md` |

## The order that works

1. Read what exists: `formmark_status`, then `cmd_agent_metrics` and `cmd_agent_glyphs`. One line per glyph is enough to plan; read points only for the glyphs you will change.
2. Set the vertical metrics before drawing: units per em, ascender, descender, x-height, cap height. Changing them later moves every glyph's relation to the others.
3. Draw the control glyphs first: `H O n o` for a Latin font, then `a e s` and the figures `zero one`. Everything else borrows stems, curves and spacing from them.
4. Space the control glyphs before drawing more. Spacing found late means redrawing widths.
5. Draw outward by shared structure: `n h m u` from `n`, `b d p q` from `o`, `E F L T` from `H`. Build accented letters as components, never as copies.
6. Kern last, by group, and only after spacing is settled.
7. Proof in words at every stage with `formmark://proof.html` and `cmd_kern_words`; read the page the way the person will.

## Working as an agent

- Draw many glyphs as one `formmark_batch`: one undo step, one question to the person. A batch fails whole and names the step, so a bad outline never leaves half a set behind.
- Read compactly. `cmd_agent_glyphs` with `outline: true` gives every glyph's path rounded to units on one line; it is far cheaper than reading each glyph.
- Look at what you drew: `formmark://png/128/NAME.png` for one glyph, `formmark://proof.html` for the whole font.
- `cmd_agent_window` says which glyph the person has open; do not redraw the glyph they are editing without asking.
- Builds and installs write files, so the person is asked first with every argument shown. Say what you will build before you ask.

## Traps

- Overshoot is not optional: round and pointed shapes that stop at the baseline or x-height look too small.
- Optical, not arithmetic: an `O` as wide as `H` looks narrower; horizontal strokes thinner than vertical ones look equal.
- A copied outline drifts when the original changes. Components follow.
- Kerning a pair to fix bad spacing breaks every other pair with those glyphs. Fix the spacing.
- Never pass `discard: true` without the person's word.
