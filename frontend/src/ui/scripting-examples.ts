export interface ScriptExample { name: string; title: string; code: string }

export const EXAMPLES: ScriptExample[] = [
  {
    name: 'rename-glyphs.py',
    title: 'Rename glyphs',
    code: `# Rename every glyph ending in .alt to .ss01, in every master, with its
# components, kerning and groups. args: from=.alt to=.ss01
import formmark

font = CurrentFont()
old = formmark.args.get("from", ".alt")
new = formmark.args.get("to", ".ss01")
renamed = []
for name in font.keys():
    if name.endswith(old) and name[: -len(old)] + new not in font:
        font[name].name = name[: -len(old)] + new
        renamed.append(name)
print("Renamed", len(renamed), "glyphs:", ", ".join(renamed))
`,
  },
  {
    name: 'set-sidebearings.py',
    title: 'Set sidebearings',
    code: `# Set both sidebearings of the selected glyphs, or of every glyph with an
# outline, in every master. args: left=40 right=40
import formmark

font = CurrentFont()
left = float(formmark.args.get("left", 40))
right = float(formmark.args.get("right", left))
names = font.selectedGlyphNames or [g.name for g in font if g.contours]
for i, name in enumerate(names):
    formmark.progress(i + 1, len(names), name)
    for layer in font[name].layers:
        if layer.bounds:
            layer.leftMargin = left
            layer.rightMargin = right
print("Spaced %d glyphs at %g and %g" % (len(names), left, right))
`,
  },
  {
    name: 'add-anchors.py',
    title: 'Add anchors',
    code: `# Give lowercase letters top and bottom anchors, centred on the outline,
# in every master, where they have none yet.
font = CurrentFont()
added = 0
for master in font.masters:
    top = master.info.xHeight or 500
    for glyph in master:
        if not (len(glyph.name) == 1 and glyph.name.islower()) or not glyph.bounds:
            continue
        have = {a.name for a in glyph.anchors}
        x0, y0, x1, y1 = glyph.bounds
        middle = round((x0 + x1) / 2)
        if "top" not in have:
            glyph.appendAnchor("top", (middle, top))
            added += 1
        if "bottom" not in have:
            glyph.appendAnchor("bottom", (middle, 0))
            added += 1
print("Added", added, "anchors")
`,
  },
  {
    name: 'batch-kerning.py',
    title: 'Batch kerning',
    code: `# Make kerning groups for round letters and set a list of pairs in every
# master. A side is a glyph name or a group (public.kern1.* on the left,
# public.kern2.* on the right).
font = CurrentFont()
rounds = [n for n in ("O", "Q", "C", "o", "c", "e") if n in font]
font.groups["public.kern1.round"] = rounds
font.groups["public.kern2.round"] = rounds
pairs = {
    ("T", "public.kern2.round"): -60,
    ("public.kern1.round", "T"): -40,
    ("V", "public.kern2.round"): -50,
}
for master in font.masters:
    for (left, right), value in pairs.items():
        if (left in font or left in font.groups) and (right in font or right in font.groups):
            master.kerning[(left, right)] = value
    print(master.name, len(master.kerning), "pairs")
`,
  },
  {
    name: 'build-font.py',
    title: 'Check and build',
    code: `# Check the font, then build OTF and WOFF2 files. args: folder=/path/to/folder
# (FormMark's builds folder when left out).
import formmark

report = formmark.run("build.validate")
for problem in report["errors"]:
    print("Error:", problem["text"])
if report["errors"]:
    raise SystemExit("Fix the errors above first.")
built = CurrentFont().build(formats="otf,woff2", folder=formmark.args.get("folder", ""))
for path in built["files"]:
    print(path)
`,
  },
];

export const BLANK = `# A new script. font is the open project; print() writes below.
# Every change lands as one undo step when the script ends without an error.
font = CurrentFont()
print(font, len(font), "glyphs")
`;
