# Projects

A FormMark project is a `.fmark` folder: `formmark.json` (the kind, the name, the masters and the icon-set data), one UFO 3 package per master in the project's masters folder, and a designspace file when the project has axes. Both UFO and designspace are open formats other font tools read, and a project folder diffs well in git.

Everything FormMark exports is a single file: SVG, PNG, PDF, ICO and ICNS per icon, and OTF, TTF and WOFF2 per font.

## Making and opening

- File, New Icon Set (Ctrl or Command and N) or New Font (with Shift): a name, units per em, and for an icon set the grid.
- File, Open or Import (Ctrl or Command and O): a `.fmark` project opens as it is. A UFO, designspace, `.glyphs`, `.glyphspackage`, OTF, TTF, WOFF or WOFF2 becomes a new project that is not saved until you save it. TrueType outlines stay quadratic unless you ask for cubic ones.
- File, Save and Save As write the `.fmark` folder. Saving writes a new copy beside the old one first, so a failed save never leaves half a project, and files of your own in the folder, a git history for example, stay where they are. When Save As meets a different project at the path you give, FormMark names it and asks before replacing it.
- File, Save Packed Copy writes the same folder as one `.fmark` file, to send or to open on another device. FormMark opens a packed file like any project; Save then asks where to put it. On Android every project is saved in this form ([[Android]]).
- With unsaved changes, opening another project (from Home, by a double-click on its file, or as a demo) and Close Project ask first: Save, go on without saving, or Cancel. Revert to Saved asks too, because it also empties the undo history.
- Unsaved work is kept in FormMark's data folder: if FormMark stops, the project opens again with its changes and its undo history.

## Glyphs

Add a glyph by name (A, arrow-right) or by Unicode value (U+2318). A known name gets its Unicode value, and a Unicode value alone gets the standard name. Arrows move between glyphs and Delete removes the selected one; every change is one undo step. Agents draw outlines with `glyph.set_outline` from SVG path data or points.
