# The project folder

A FormMark project is a folder whose name ends in `.fmark`. It is made of open, standard files, so it diffs well in git and other font tools can read its parts.

```text
My Font.fmark/
  formmark.json          FormMark's own settings for the project
  project.designspace    axes, masters, instances and rules, for a font with more than one master
  masters/
    Light.ufo/           one UFO 3 folder per master
    Bold.ufo/
```

## formmark.json

The small file that makes the folder a FormMark project:

- `format` and `version`: always `formmark` and the format's version, 1.
- `kind`: `icons` for an icon set, `font` for a font.
- `name`: the project's name, also the family name.
- `axes` and `masters`: the same axes and masters the designspace holds, so a project with one master needs no designspace.
- `icons`: an icon set's grid, style, palettes and the code points its icon fonts use, kept so a code point never changes between builds.
- `exportPresets`: the export choices saved by name.

## The masters

Each master is a UFO 3 folder: `fontinfo.plist` for the font's names and metrics, a glyphs folder with one `.glif` file per glyph, groups.plist and kerning.plist, `features.fea` for the OpenType code you wrote, and `lib.plist` for the rest. FormMark keeps its own settings in the UFO lib under keys that start with `ai.formmark.`: feature settings and kerning locks (`ai.formmark.features`), icon layers, live strokes, ligatures, and which guides of a glyph hold their points (`ai.formmark.magnetGuides` in its `.glif` file).

Glyph names are the project's own and become `.glif` file names by the UFO rules, so `A` is stored as `A_.glif` on every system.

## The designspace

`project.designspace` is the designspace 5 file that variable font tools read: the axes with their mappings, the masters as sources, named instances, alternate glyph rules and brace layers. Sparse masters keep only the glyphs they change.

## Saving and opening

- Saving writes `formmark.json`, `project.designspace` and the masters again from the open project, so they always match what you see. Everything else in the folder stays as it is: a `.git` folder, notes, licences, scripts, and files of your own beside the masters.
- The new files are written beside the folder first and then take the place of the old ones. When a save cannot be finished the last one is put back, and FormMark says why; after a power cut that happens when the project is opened or saved again.
- Opening reads and checks everything before the open project is replaced; a broken file is reported and nothing changes.
- A demo, or anything imported from another format, opens as a new unsaved project, so saving asks where to put it.
