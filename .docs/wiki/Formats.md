# Formats

What FormMark opens and what it writes.

## Opening and importing

| You have | What happens |
| --- | --- |
| A `.fmark` project folder | Opens as it is; saving writes back to it. |
| A packed `.fmark` file (that folder as one file, from Save Packed Copy or FormMark for Android) | Opens as a project. On a computer Save asks where to put the folder; on Android Save writes to the same file. |
| A UFO 3 folder (`.ufo`) | Imports as a new one-master font. |
| A `.designspace` with its UFOs | Imports as a new font with its axes, masters and instances. |
| A Glyphs file (`.glyphs`, `.glyphspackage`) | Imports as a new font, through glyphsLib. |
| A VFJ file (`.vfj`, the JSON font source) | Imports as a new font with its masters, axes, instances, classes, kerning and feature code. |
| A font file (`.otf`, `.ttf`, `.woff`, `.woff2`) | Imports its outlines, metrics and names as a new font. TrueType outlines stay quadratic unless you ask for exact cubic ones. |
| SVG files, one icon each | Import into the open icon set with Import SVG, fitted to the grid. |
| An image | Traced into outlines in the icon studio. |
| A folder of SVGs, a font or an SVG sprite | Imports into the icon library as a set. |

Anything imported opens as a new unsaved project.

## Building fonts

| Format | Notes |
| --- | --- |
| OTF | CFF outlines, subroutinized, one per master or named static instance; optional hinting with otfautohint. |
| TTF | TrueType outlines; optional hinting with ttfautohint, fetched on request from formai-binaries. |
| Variable TTF | One file for the whole design space, with named instances, STAT and avar when mapped. |
| CFF2 | A variable OTF. |
| WOFF, WOFF2 | Web fonts made beside the TTF build. |
| Colour | COLR v0 or v1 with CPAL from an icon set's palettes, and an SVG table on request. |

## Exporting font sources

| Format | Notes |
| --- | --- |
| UFO 3 | One `.ufo` per master, and a `.designspace` 5 file with axes, masters, instances, sparse layers and rules when the font has axes. |
| `.glyphs` file | One file in format version 3, or 2 on request, through glyphsLib. Metrics expressions are written as the format's own left, right and width metrics keys (per layer where a master's keys differ) and read back from them. |
| VFJ | One JSON font source with every master as a layer of each glyph. |

Every export is read back with FormMark's own importer and compared with the project; whatever the format could not keep (icon set settings, substitution rules in a `.glyphs` or VFJ file, FormMark's feature settings) is listed in the result instead of being dropped silently.

## Icon fonts

TTF, WOFF2 and WOFF, a CSS file with one class per icon, a JSON map of names to code points, and an HTML cheatsheet. Code points stay the same between builds.

## Exporting icons

SVG, PNG, WebP, JPEG and PDF at any sizes and scales; ICO and ICNS; an Xcode asset catalogue; Android vector drawables and adaptive icons; SF Symbols templates; TypeScript, React, Vue and Svelte components; an SVG sprite; and a web favicon set. Exports can be zipped and saved as presets.

See [[Build-and-Export]] for the dialogs and choices.
