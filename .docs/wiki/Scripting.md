# Scripting

FormMark runs Python scripts on the open project. A script sees the project as objects (a font with its info, masters, axes, instances, glyphs, kerning, groups and features; glyphs with their contours, points, components, anchors and guides) and changes it by setting their values. Every change a script makes goes through the engine like any other change, so the window shows it, and the whole run is one step on the undo list. A script that stops with an error, or that you cancel, changes nothing.

There are three ways to run one:

- **The Scripting page** (sidebar, View, Scripting, Ctrl+Alt+R or Command+Option+R): an editor with line numbers and colours, Run (Ctrl+Enter), Cancel, an Arguments field, a progress bar, and the output below with any error's traceback; the line that failed is marked. Saved scripts are kept in the scripts folder of FormMark's data folder and listed on the left; Open reads a Python file, Save keeps the script in FormMark, Save as File writes a Python file anywhere. Five examples are listed under Examples.
- **The command `script.run`**, for agents and the command line: `code` (the source) or `path` (a Python file, or a saved script's name), `args`, and `apply: false` to see what a script would change without changing anything. `script.status`, `script.cancel`, `script.list`, `script.read`, `script.save` and `script.delete` go with it.
- **`./formmark script FILE.py --project PATH.fmark`** runs a script with no window: it opens the project, runs the script and saves the project in place (or to `--output PATH`). When a different project is already at that path the script is not run, unless you add `--replace`. `--dry-run` saves nothing, `--json` prints one JSON answer. Words after the file are the script's arguments: `./formmark script space.py left=40 right=40 --project Sans.fmark`.

Long scripts run in the engine's job system, one at a time, so the window stays usable; `formmark.progress()` moves the bar, and Cancel stops the script at its next line.

## Scripts and agents

A script runs with your rights: it can read and write files like any program you start. So an agent's `script.run` is treated like a file write: FormMark asks you every time, even from a tab of the dock, and never for good. The question shows the script's name, its length, a fingerprint and its first lines, and the whole script opens read-only in the Scripting page under **Sent by agents**. What runs is exactly what you were shown, even when the agent named a file. `./formmark script` refuses to run from inside an agent program's shell unless you type yes at a terminal.

## The API

The script starts with these names ready: `font` (the open project, or `None` with none open), `CurrentFont()`, `CurrentGlyph()` (the glyph open in the editor), `AllFonts()`, `args` and `argv`, and the module `formmark`. `import formmark` works too. The names follow the conventions of other Python font libraries, so most scripts read as you expect.

### formmark

| Name | What it is |
| --- | --- |
| `formmark.CurrentFont()`, `CurrentGlyph()`, `AllFonts()` | The project, the glyph in the editor, a list of the one project |
| `formmark.SetCurrentGlyph(name)` | Open a glyph in the editor when the script ends |
| `formmark.args`, `formmark.argv` | `key=value` arguments as a dict (values read as JSON where they can be), the other words as a list; a JSON object fills `args` |
| `formmark.progress(done, total=None, text="")` | Move the progress bar |
| `formmark.run(command, **params)` | Run any catalogue command on the script's project and get its answer, like `formmark.run("build.validate")` |
| `formmark.commands()` | The names `run` takes |
| `formmark.FormMarkError` | Raised when FormMark refuses a change |

### Font

`len(font)`, `name in font`, `font["A"]`, `for glyph in font`, `font.keys()`, `del font["A"]`. `font["A"]` is the glyph in the default master: the master shown in the window, else the first.

| Attribute or method | |
| --- | --- |
| `name`, `kind`, `path` | The project's name (settable), `font` or `icons`, the `.fmark` path |
| `info` | Font info of the default master (see Info) |
| `masters`, `defaultMaster`, `master(name or index)` | The masters |
| `axes`, `addAxis(tag, minimum, default, maximum, name="")`, `removeAxis(name)` | Axes: `name`, `tag`, `minimum`, `default`, `maximum`, `hidden`, `map` (settable) |
| `instances`, `addInstance(name, location, static=True, variable=True)` | Named instances: `name`, `location`, `static`, `variable` (settable), `remove()` |
| `glyphOrder` | The glyph order; set it to a reordering of every name |
| `newGlyph(name, unicodes=None, width=None)`, `removeGlyph(name)`, `glyph(name, master=None)` | Add a glyph to every master, delete one, or get one in a given master |
| `kerning` | The default master's kerning (see Kerning) |
| `groups` | Glyph groups: `font.groups["public.kern1.O"] = ["O", "Q"]` |
| `features.text`, `features.check()` | Your feature code, and whether it compiles |
| `selectedGlyphNames`, `selectedGlyphs` | The glyphs selected in the window; set them to select others when the script ends |
| `build(formats="otf,ttf,woff2", folder="", **more)` | Build the font (`build.font`), or an icon set's icon font, from the project as the script left it. Files of the same names already in the folder stop it, unless you add `overwrite=True` |

### Master

`name` (settable), `index`, `location`, `info`, `kerning`, `master["A"]` and `for glyph in master` give glyphs in that master.

### Info

UFO field names as attributes: `font.info.familyName`, `master.info.ascender = 780`. Names, the licence, the version and units per em are shared by every master; the rest belong to one. `None` clears a field. `info.keys()` lists the fields that are set.

### Kerning

`kerning[("T", "o")] = -40`, `kerning[("public.kern1.T", "o")]`, `kerning.get(pair, default)`, `del kerning[pair]`, `pair in kerning`, `len`, `keys()`, `items()`, `values()`, `update(dict)`, `clear()`, `asDict()`. A side is a glyph or a kerning group (`public.kern1.` on the left, `public.kern2.` on the right).

### Glyph

A glyph object is one glyph in one master. `glyph.layers` lists it in every master, `glyph.getLayer(master)` gives one.

| Attribute or method | |
| --- | --- |
| `name` | Setting it renames the glyph everywhere: masters, components, kerning, groups |
| `unicodes`, `unicode` | Unicode values (shared by every master) |
| `width`, `leftMargin`, `rightMargin`, `bounds` | Advance width and sidebearings; setting a sidebearing moves the outline or changes the width, and glyphs that follow it by metrics keys follow |
| `leftMetricsKey`, `rightMetricsKey`, `widthMetricsKey` | Metrics expressions like `=n` or `=o+10`; empty clears |
| `contours`, `components`, `anchors`, `guidelines` (also `guides`) | Lists of objects, below |
| `appendContour(points)` | Points as `(x, y)`, `(x, y, type)`, `((x, y), type)` or dicts; type `line`, `curve`, `qcurve`, `move` or `offcurve` |
| `appendComponent(base, offset=(0, 0), scale=(1, 1), transformation=None)` | Add a component |
| `appendAnchor(name, (x, y))`, `appendGuideline((x, y), angle, name)` | Add an anchor or a guide |
| `removeContour`, `removeComponent`, `removeAnchor`, `removeGuideline` | Take an item, or its index |
| `clearContours()`, `clearComponents()`, `clearAnchors()`, `clearGuidelines()`, `clear()` | Empty them |
| `moveBy((dx, dy))`, `scaleBy(factor, origin=(0, 0))` | Move or scale outlines, components and anchors |
| `getPen()`, `getPointPen()`, `draw(pen)`, `drawPoints(pen)` | Draw into the glyph with any pen, or draw the glyph into one |
| `removeOverlap()`, `correctDirection()`, `decompose()` | The Path menu's commands on this layer |
| `note`, `markColor`, `export`, `selected` | Note, mark colour (`#rrggbb`), whether it is exported, whether it is selected |

**Contour**: `points`, `len`, `index` (settable to reorder), `open`, `bounds`, `clockwise` (settable), `reverse()`, `appendPoint((x, y), type="line", smooth=False)`, `insertPoint(i, ...)`, `removePoint(point)`, `moveBy`, `remove()`.
**Point**: `x`, `y`, `position`, `type`, `smooth`, `index`, `moveBy`.
**Component**: `baseGlyph`, `offset`, `scale`, `transformation`, `moveBy`, `remove()`.
**Anchor**: `name`, `x`, `y`, `position`, `moveBy`, `remove()`. **Guideline**: `name`, `x`, `y`, `angle`, `position`, `remove()`.

Objects point at an item by its place, so after you remove a contour, take `glyph.contours` again rather than keeping old ones.

## Examples

Rename glyphs:

```python
font = CurrentFont()
for name in font.keys():
    if name.endswith(".alt"):
        font[name].name = name[:-4] + ".ss01"
```

Set sidebearings of the selection in every master:

```python
import formmark
left = float(formmark.args.get("left", 40))
for name in font.selectedGlyphNames:
    for layer in font[name].layers:
        if layer.bounds:
            layer.leftMargin = left
            layer.rightMargin = left
```

Add anchors:

```python
for master in font.masters:
    for glyph in master:
        if glyph.name in ("a", "e", "o") and glyph.bounds:
            x0, y0, x1, y1 = glyph.bounds
            glyph.appendAnchor("top", ((x0 + x1) / 2, master.info.xHeight))
```

Batch kerning:

```python
font.groups["public.kern2.round"] = ["o", "c", "e"]
for master in font.masters:
    master.kerning[("T", "public.kern2.round")] = -60
    master.kerning[("V", "public.kern2.round")] = -50
```

Check and build:

```python
import formmark
report = formmark.run("build.validate")
if report["errors"]:
    raise SystemExit("; ".join(e["text"] for e in report["errors"]))
for path in font.build(formats="otf,woff2", folder="/Users/me/Fonts/Build", overwrite=True)["files"]:
    print(path)
```

## When a script fails

The output shows Python's traceback with your script's lines only, and the run changes nothing. If something you changed in the window while a long script ran is also something the script changed, the script's changes are not applied and the error says which glyphs; run it again. A script cannot open, close or save the project from inside (the command line saves after the run).
