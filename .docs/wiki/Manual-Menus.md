# Menus

FormMark's menus are File, Edit, View, Glyph, Path, Font, Kerning, Features, Icon, Window and Help. Each holds the window's own commands first, then the engine's commands for that area (`frontend/src/ui/menubar.ts` sorts them by name). A menu with nothing for the open project says so, for example "Open a glyph for path commands". Keys are for Windows and Linux; use `Cmd` for `Ctrl` on macOS. Part of the [[User-Manual]].

## File

New Icon Set (`Ctrl+N`), New Font (`Shift+Ctrl+N`), Open or Import (`Ctrl+O`), Save (`Ctrl+S`), Save As (`Shift+Ctrl+S`), Revert to Saved, Close Project; Build Font... (`Ctrl+B`), Build Icon Font... (`Alt+Ctrl+B`), Export Icons... (`Shift+Ctrl+E`), Batch Export... (`Alt+Shift+Ctrl+B`) with its export profiles; Demo Projects and Open Demo Project; Project Summary; Run Script and the saved scripts; Export UFO, Export .glyphs File, Export VFJ, Export SFD Source, Export BDF Bitmaps and Export EOT. See [[Projects]], [[Build-and-Export]] and [[Scripting]].

## Edit

Undo (`Ctrl+Z`), Redo (`Shift+Ctrl+Z`), Saved Selections... (`Alt+Ctrl+S`), Actions... (`Shift+Ctrl+Y`) and Record Action, the action sets (run, preview, save, import, export), live booleans, skins and the TrueType hint commands.

## View

Scripting (`Alt+Ctrl+R`), Show TrueType Hints, Snap Suggestions, Quick Measurements, Line Measurements, Tunni Lines, Check Outline as I Draw, Play the Axes, Variation Preview, Follow Agents, and the canvas views. See [[Drawing]] and [[Variable-Fonts]].

## Glyph

Edit Glyph, Back to All Glyphs, Close Contour, Open Contour at Point, Reverse Contour Direction, Set Start Point, Delete Points, Copy as SVG, Paste SVG, Match Moves Across Masters, Match Moves Scaled, Match Masters, Adaptive Moves, Keep Sidebearings, Guide Holds Its Points, TrueType Hints Tool; and the engine's glyph commands: adding, renaming, duplicating and deleting glyphs, Unicode values, widths and sidebearings, metrics keys, components and anchors, Build Composite, Decompose Components, background images and tracing, colour layers and paints, bitmap strikes and SVG sources, glyph axes and layers, variable components, Delta Transform and Transform Glyph. See [[Drawing]] and [[Paths-and-Components]].

## Path

Add Handles, Remove Handles, Balance Handles, Convert to Cubic Curves, Apply Live Booleans, Release Live Booleans, Flip Horizontal (`W` on the canvas), Flip Vertical (`E` on the canvas with something selected), Rotate 90 Degrees Left, Rotate 90 Degrees Right, Distribute Horizontally, Distribute Vertically. The outline operations (Remove Overlap, Combine Contours, Correct Path Direction, Add Extremes, Simplify, Offset Outline, Outline Stroke, Round Corners, Ink Trap, Slant, Knife and the rest) are described on [[Paths-and-Components]].

## Font

Font Info... (`Alt+Ctrl+I`), Character Sets..., Generate Glyphs... (`Alt+Ctrl+G`), Axes and Masters... (`Alt+Ctrl+A`), Sidebearings and Widths... (`Alt+Ctrl+M`), Spacing (`Alt+Ctrl+K`), Text Preview (`Alt+Ctrl+P`), TrueType Zones and Stems...; and Outline Audit, Compare Fonts, Check Glyph Set, Stem Analytics, Check Compatibility and Fix Compatibility, masters, axes and instances, Check Before Building, Build Font, Build Icon Font, Verify Built Fonts, Install Font for Testing and Remove Test Font. See [[Font-Basics]] and [[Variable-Fonts]].

## Kerning

Kerning (`Alt+Ctrl+J`), Kerning Pairs, Kerning Groups, Audit Kerning; and setting, adjusting, locking, scaling and copying kerning between masters, kerning words, Propose Spacing, Propose Kerning and Remove Redundant Exceptions. See [[Kerning-and-Features]].

## Features

Feature Code (`Alt+Ctrl+F`); Check Features, Generated Feature Code, Lock Generated Feature, Generate Feature, Name Stylistic Set, Feature Languages.

## Icon

Check Icon Set, Make Filled Variant, Make Outline Variant, Optical Sizes..., Weight Axis..., Text to Outlines..., Trace Image..., Trace Image in Colour...; and icon-set settings, the grid, live strokes, palettes and colour layers, Import SVG Icons, icon ligatures, and the library commands (search, tag, star, smart sets, import a folder, an icon font or a sprite, find duplicates and similar icons, place, export, back up and restore). See [[Icon-Studio]] and [[Library]].

## Window

Icon Library (`Shift+Ctrl+L`), the dock's tabs and the Assistant, and Install an agent program (each agent program that is not on this computer; not on Android).

## Help

Keyboard Shortcuts (**Ctrl+/**), What FormMark Sends, What the Person Sees, and the compact readouts agents use (Compact Glyphs, Compact Kerning, Compact Metrics).
