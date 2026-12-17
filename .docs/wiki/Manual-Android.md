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

Open or share OTF, TTF, WOFF, WOFF2 and SVG files to FormMark from any app. A shared font opens as a project; shared SVGs are imported into the open icon set (open or make one first).

## Saving to the device

- **Builds and exports.** When Build Font, Build Icon Font or Export Icons finishes, each file in the result has **Save** (Android's save sheet: pick a folder and a name), **Share** (Android's share sheet), and **Save all** writes the whole build folder to a folder you pick.
- **Projects.** File > Save keeps the project inside the app. There is no command yet to save a project to the device; this is a known gap. Batch Export and the source exports from the File menu also write inside the app as far as the code shows.

## Agents on the device (Termux)

1. Install Termux.
2. Open the agent dock and choose the Termux tab. It shows two setup steps until Termux allows FormMark to run commands in it.
3. The tab lists the agent programs Termux has (Claude Code, Codex, OpenCode, Grok Build), each with a Start button.

Ollama is reached by its address.

## Touch

Tap a tool, then tap or drag on the canvas. Hold-to-measure and snap keys need a keyboard; plug one in for them.
