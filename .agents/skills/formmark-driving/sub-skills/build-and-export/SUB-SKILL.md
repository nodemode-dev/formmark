---
name: build-and-export
description: Building OTF, TTF, variable and web fonts, hinting, colour tables, icon fonts with CSS and cheatsheets, exporting icon files, app icons and code, presets, the export basket and installing test fonts from a running FormMark. Use when anything is to be written to disk.
---

# Build and export

Building fonts and icon fonts, exporting icon files and code, presets, the export basket, and installing a font to test. Builds write files and answer their paths; one build or export runs at a time.

## Before building

`build.validate` lists errors that stop a build (family name, metrics, duplicate code points, missing components) and warnings the build fixes (open contours, overlaps, empty mapped glyphs). Fix errors first; tell the person about warnings. `build.hinters` says whether otfautohint and ttfautohint are ready.

## Fonts

`build.font` with `formats` from otf, ttf, variable, cff2, woff, woff2:

- otf and ttf build one font per master, or one per named instance marked static when the font has axes and instances.
- variable and cff2 need an axis, two masters and a clean `interp.check`.
- woff and woff2 are made beside the TTF builds (or beside OTF when no TTF is built).
- `hint: true` hints with otfautohint (CFF) and ttfautohint (TrueType). ttfautohint is not shipped; `download: true` fetches FormMark's checked copy from formai-binaries. Ask the person before downloading. A font that could not be hinted is still built; the note says why.
- `hinter` chooses the TrueType hinting: `none`, `ttfautohint`, or `formmark` for FormMark's own hints and autohinter (see `sub-skills/truetype-hinting/SUB-SKILL.md`).
- `colour` colr0 or colr1 adds COLR and CPAL tables from colour layers; `svg: true` adds an SVG table.

The answer has the folder, the files, notes and warnings. Report the folder and file names, not file contents.

## Font sources

`export.ufo` writes UFO 3 masters and, when the font has axes, a `.designspace`; `export.glyphs` writes one `.glyphs` file (`version` 3, or 2); `export.vfj` writes one VFJ. They work for fonts and icon sets alike and need no clean validation. Each answer has `files` and `notCarried`: the written file is read back with FormMark's importer and every difference is listed there. Tell the person what is in `notCarried`; an empty list means nothing was lost.

## Icon fonts

`build.iconfont` builds TTF, WOFF2 and WOFF with Private Use Area code points stored in the project, so they never change between builds; new icons get new code points. It writes a CSS file (class prefix `prefix`), a JSON of code points and ligature words, and an HTML cheatsheet. Colour layers become COLR v0 unless `colour` says otherwise.

## Icon files and code

`export.icons` with `formats` from svg, png, webp, jpg, pdf, ico, icns, xcode, android, adaptive, sfsymbols, ts, react, vue, svelte, sprite and web:

- `source` project (all icons or `names`), basket, or library (`names` as library icons like `lucide:x`).
- `options` JSON: `sizes`, `scales`, `precision`, `currentColour`, `colour`, `background`, `prefix`, `suffix`, `case` (kebab, snake, camel, pascal, keep), `appName`, `zip`.
- `location` like `Weight=600` exports a variable set at that place; sfsymbols uses the wght axis for Ultralight, Regular and Black when there is one.
- Library icons keep their licences; a CREDITS.txt is written when any icon needs credit. Tell the person.

`export.preset` saves formats and options under a name with the project; `export.presets` lists them; `export.icons` with `preset` uses one. `export.basket` adds, removes or clears items like `lucide:arrow-left` or `project:home`.

## Testing a font

`build.install` installs a built OTF or TTF for the person's account; `build.uninstall` removes FormMark's test fonts. Only install when the person asks.

## Traps

- A build with validation errors is refused; the error lists what to fix.
- A second build while one runs is refused; wait for the first.
- Folders left out go under FormMark's data folder in `builds/`.
- A build or export into a `folder` that already has a file of the same name writes nothing and names the files. They may be the person's originals, so ask before you send `overwrite: true`.
