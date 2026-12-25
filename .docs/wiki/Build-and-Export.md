# Build and export

FormMark builds fonts and icon fonts in its engine and exports icons as files, app icons and code. Builds go to a folder you choose, or to the builds folder in FormMark's data folder. When the folder you choose already has files of the same names, the originals you imported for example, FormMark names them and asks before it replaces them. Cancel leaves them as they are.

## Building a font

File, Build Font (Ctrl+B, Command+B on a Mac) opens with a check of the project and the hinting tools. Choose formats:

- **OTF (CFF)** and **TTF**: one font per master, or one per named instance marked Static when the font has axes and instances.
- **Variable TTF** and **Variable OTF (CFF2)**: the whole design space in one file, with named instances, STAT, axis mappings and alternate layers. Every glyph must pass the compatibility check.
- **WOFF2** and **WOFF**: web fonts made beside the TTF builds.

**Hint automatically** hints CFF fonts with otfautohint and TrueType fonts with ttfautohint. FormMark does not include ttfautohint; check the download box to let it fetch its own checked copy the first time. A font that cannot be hinted is still built, and the note says why.

**Colour layers** adds COLR v0 or v1 with CPAL from your colour layers.

Before building, FormMark checks the family name, metrics, duplicate code points and missing components (these stop a build) and open contours, overlaps and empty mapped glyphs (these are fixed in the build). Contours with TrueType curves that overlap nothing keep every point. The finished files are listed; **Install for testing** installs an OTF or TTF for your account so other apps can use it, and the command `build.uninstall` removes FormMark's test fonts.

## Building an icon font

File, Build Icon Font (Ctrl+Alt+B, Command+Option+B) builds the set as TTF, WOFF2 and WOFF with:

- a Private Use Area code point per icon, the icon's own if it has one, kept in the project so it never changes between builds;
- ligature words, so typing an icon's name shows it;
- colour icons as COLR tables;
- a CSS file with `@font-face` and a class per icon, such as `icon icon-arrow-left`;
- a JSON file of code points and words;
- an HTML cheatsheet with search, where clicking an icon copies its classes.

## Exporting icons

File, Export Icons (Ctrl+Shift+E, Command+Shift+E) exports from the project or from the export basket.

| Format | What you get |
| --- | --- |
| SVG | one file per icon, with currentColor and a chosen precision |
| PNG, WebP, JPEG | each size at each scale, like `home-24@2x.png` |
| PDF | one vector page per icon |
| ICO, ICNS | Windows and macOS icon files |
| Xcode asset catalogue | template image sets as PDF and an app icon |
| Android vectors, adaptive icon | vector drawables, and foreground, background and monochrome layers |
| SF Symbols | templates with Ultralight, Regular and Black from the weight axis |
| TypeScript, React, Vue, Svelte | a data module or one component per icon |
| SVG sprite | one file of symbols |
| Web favicons | favicon.ico, PNG sizes, apple-touch-icon, an SVG favicon and a web manifest |

Set sizes, scales, a prefix and suffix, the naming case and a colour; export at any place on the axes, like `Weight=600`; zip the result. Two icons whose names give the same file, like `lucide:x` and `tabler:x` or `A` and `a`, each get their own; the note after the export lists them. Save the settings as a preset to use again; presets are kept with the project.

## The export basket

In the icon library, **Add to basket** collects icons from any set. Export the basket from Export Icons with From set to The export basket. Icons whose licence asks for credit are listed in a CREDITS.txt beside the files.

## Batch export

File, Batch Export runs saved export profiles over the open project and a list of files. It never replaces a file it reads. When a destination already has files of the same names, nothing of that row is written, and at the end FormMark names them and asks whether to run again and replace them. Two versions of one family in the same batch both stay: the later one gets a number in its file names, such as `Inter-Regular-2.ttf`, and its UFO sources or icon font a folder of their own, such as `Inter-2`.

## For agents

The commands are `build.validate`, `build.hinters`, `build.font`, `build.iconfont`, `build.verify`, `build.install`, `build.uninstall`, `export.icons`, `export.basket`, `export.presets` and `export.preset`. See [[Agents-and-MCP]].
