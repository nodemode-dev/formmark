# Android and touch

FormMark for Android is new in v0.17.0. It is the same window and engine as on a computer, with a few features missing. It has not yet been checked on a device by the FormMark project: treat it as a test version. Part of the [[User-Manual]]; the developer's page is [[Android]].

## Installing

1. You need Android 14 or later on a 64-bit ARM (arm64) device.
2. Download formmark-X.Y.Z-android-arm64.apk from the release (formai.tools/download).
3. Open it and allow your browser or file manager to install apps when Android asks.

## Layouts by screen

On a wide window with a mouse (DeX, Chromebook-class, large screens) FormMark keeps the desktop layout; tablets and phones get touch-sized controls. Every menu stays in the menu row, which scrolls sideways when it does not fit.

## What works

Drawing, the icon library, fonts, kerning and features, variable fonts, building fonts and icon fonts, exporting icons, and TrueType hinting (v0.17.1). The Assistant works with a model provider from Preferences > Providers.

## What says it is not available

Removing overlaps, path booleans, turning strokes into outlines (so stroked SVGs and stroked library icons are left out), CFF hinting and `.glyphs` import. Font builds keep overlaps and skip CFF subroutinisation, and the build result says so. Terminal tabs and the desktop agent programs are not on Android.

## Opening files

Tap Open or Import, then Choose File for a `.fmark` project, a font or a VFJ file, or Choose Folder for a project folder from a computer or a `.ufo`. You can also open or share OTF, TTF, WOFF, WOFF2 and SVG files to FormMark from any app, and tap a `.fmark` file in the Files app. In its Downloads view Android does not pass the file's name on, so FormMark is not offered for a `.fmark` there: use Choose File. A shared font opens as a project; shared SVGs are imported into the open icon set (open or make one first).

## Saving to the device

FormMark needs no permission for your files. Android's own sheet asks where each one goes: Documents, Downloads, a card, or a cloud folder.

- **Projects.** File > Save As asks for a place and writes the project as one `.fmark` file. Save writes to that file again. FormMark on a computer opens it as it is (File > Open or Import).- **Builds and exports.** When Build Font, Build Icon Font, Export Icons, Batch Export or a source export finishes, a list shows the files. **Save** puts one where you choose, **Share** hands it to another app, and **Save All** writes them all to a folder you pick. Until then only FormMark can see them.
- **Scripts and action sets.** Save as File and Export open the save sheet.

## Agents on the device (Termux)

1. Install Termux.
2. Open the agent dock and choose the Termux tab. It shows two setup steps until Termux allows FormMark to run commands in it.
3. The tab lists the agent programs Termux has (Claude Code, Codex, OpenCode, Grok Build), each with a Start button.

Ollama is reached by its address.

## Touch

Tap a tool, then tap or drag on the canvas. Points, handles and guides catch a finger from about 20 pixels away; a mouse or trackpad keeps its fine aim. On a phone the inspector is under the canvas. Hold-to-measure and snap keys need a keyboard; plug one in for them.
