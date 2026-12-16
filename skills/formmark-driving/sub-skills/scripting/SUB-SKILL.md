---
name: scripting
description: Python scripts on the open FormMark project through script.run and the formmark scripting API (Font, Master, Info, Kerning, Groups, Glyph, Contour, Point, Component, Anchor, Guideline), the person's approval of every script, output, tracebacks, progress, cancel and the ./formmark script command line. Use when many glyphs need the same change, when no single command does the job, or when asked to write or run a FormMark script.
---

# Scripting

`script.run` runs Python on the open project with FormMark's own API. One run is one undo step; an error or a cancel changes nothing. Prefer a plain command or `formmark_batch` when one exists: a script is for loops, conditions and arithmetic over many glyphs.

## The person is asked every time

- A script runs with the person's rights, so `cmd_script_run` is asked every time, even from a dock tab, with the script's name, length, fingerprint and first lines; the whole script opens read-only in the window's Scripting page. Write short, readable scripts with a comment saying what they do. Say what the script will change before the call.
- What runs is exactly what was shown: with `path`, the file is read once, before the question. Never edit a file between asking and running.
- Headless (no window) the call is refused. Never run `./formmark script` from your shell to get around the question: it refuses inside agent programs.
- A declined script is not retried the same way.

## Calling it

- `code` (the source) or `path` (a `.py` file, or a saved script's name), `args` (`left=40 right=40`, or a JSON object), `name` (shown in the window and as the undo step).
- `apply: false` runs the script and answers `changedGlyphs` and `changes` without changing anything: use it first for a large change, then run it for real.
- The answer: `state` (`done`, `checked`, `error`, `cancelled`, or `running` after `timeout` seconds), `output` (what the script printed, last 20,000 characters), `error`, `traceback` (the script's own lines only), `changedGlyphs`, `revision`, `seconds`.
- `wait: false` answers at once; follow with `script.status`, stop with `script.cancel`. One script runs at a time.
- `script.list`, `script.read`, `script.save` (`name`, `source`; or `path` for a `.py` file anywhere) and `script.delete` manage the person's saved scripts; saving and deleting also ask.

## The API in one screen

Ready names: `font`, `CurrentFont()`, `CurrentGlyph()`, `AllFonts()`, `args`, `argv`, `formmark`.

- `formmark.run("command.name", **params)` runs any catalogue command on the script's project; `formmark.progress(done, total, text)`; `formmark.SetCurrentGlyph(name)`; errors are `formmark.FormMarkError`.
- Font: `font["A"]` (default master: the window's, else the first), `for g in font`, `font.keys()`, `newGlyph(name, unicodes=[0x41], width=600)`, `removeGlyph`, `glyphOrder`, `info`, `masters`, `master(name)`, `axes`, `addAxis`, `instances`, `addInstance`, `kerning`, `groups`, `features.text`, `selectedGlyphNames`, `build(formats, folder)`.
- Master: `name`, `location`, `info`, `kerning`, `master["A"]`. Info: UFO field names (`font.info.familyName`, `master.info.xHeight`).
- Kerning: `master.kerning[("T", "public.kern2.o")] = -40`, `get`, `del`, `items()`. Groups: `font.groups["public.kern1.O"] = ["O", "Q"]` (one group per side for each glyph).
- Glyph (one master): `name` (setting renames everywhere), `unicodes`, `width`, `leftMargin`, `rightMargin`, `bounds`, `leftMetricsKey`, `rightMetricsKey`, `widthMetricsKey`, `contours`, `components`, `anchors`, `guidelines`, `layers`, `getLayer(master)`, `appendContour(points)`, `appendComponent(base, offset)`, `appendAnchor(name, (x, y))`, `appendGuideline((x, y), angle, name)`, `clear*()`, `moveBy`, `scaleBy`, `getPen()`, `draw(pen)`, `removeOverlap()`, `correctDirection()`, `decompose()`, `note`, `markColor`, `export`.
- Contour: `points`, `clockwise`, `reverse()`, `appendPoint((x, y), "line")`, `bounds`. Point: `x`, `y`, `type` (`line`, `curve`, `qcurve`, `move`, `offcurve`), `smooth`. Component: `baseGlyph`, `offset`, `scale`, `transformation`. Anchor: `name`, `x`, `y`. Guideline: `name`, `x`, `y`, `angle`.

## Traps

- A glyph object is one master. Change every master with `for layer in font[name].layers:`.
- Sidebearings of an empty glyph are `None`; check `glyph.bounds` first.
- Objects point at items by place: after removing a contour, read `glyph.contours` again.
- A script cannot open, save or close the project. The person saves; say so when you finish.
- If the person changed the same glyphs while a long script ran, nothing is applied and the error names them; run it again.
- Busy C calls (a long `time.sleep`) stop on cancel only when they return.

## Example

```python
# Space every lowercase letter at 40/40 in every master.
import formmark
names = [g.name for g in font if g.name.islower() and len(g.name) == 1]
for i, name in enumerate(names):
    formmark.progress(i + 1, len(names), name)
    for layer in font[name].layers:
        if layer.bounds:
            layer.leftMargin, layer.rightMargin = 40, 40
print("Spaced", len(names))
```

The full reference with more examples is `.docs/wiki/Scripting.md` in the FormMark repository.
