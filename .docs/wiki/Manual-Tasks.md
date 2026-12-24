# Common tasks

Step by step, with the labels FormMark shows. Part of the [[User-Manual]].

## Draw an icon set

1. File > New Icon Set (`Ctrl+N`). The Icon menu's set settings and grid commands set the grid ([[Icon-Studio]]).
2. Double-click an empty glyph in the grid to open the canvas.
3. Draw with the Pen (`P`), Rectangle (`R`) and Ellipse (`E`). Turn a stroke into a live stroke so its weight stays editable ([[Icon-Studio]]).
4. Page Down goes to the next glyph. Escape with nothing selected goes back to the grid.
5. Icon > Check Icon Set lists problems.
6. File > Export Icons... (`Shift+Ctrl+E`): choose SVG, PNG, an app icon set, code components, a sprite or web favicons, and a folder.

## Start from the library

1. Open the Icon Library (`Shift+Ctrl+L`).
2. Search, and press `Space` on an icon to preview it at six sizes.
3. Press `Enter` to place it in the open set, or double-click to place it and edit the copy.

## Make a font

1. File > New Font (`Shift+Ctrl+N`).
2. Font > Font Info... (`Alt+Ctrl+I`): family name, style, metrics.
3. Font > Character Sets...: add the glyphs a language needs.
4. Draw each glyph; Font > Generate Glyphs... (`Alt+Ctrl+G`) makes accented letters from components.
5. Font > Spacing (`Alt+Ctrl+K`) and Kerning (`Alt+Ctrl+J`); Font > Text Preview (`Alt+Ctrl+P`) to read it.
6. File > Build Font... (`Ctrl+B`): choose the formats and the hinting. Install Font for Testing (Font menu) tries it in other apps.

## Make a variable font

1. Font > Axes and Masters... (`Alt+Ctrl+A`): write a style name such as Bold or Condensed and press Add variation, or add the family's other font file as a master.
2. Press Match masters: every glyph gets the same points in all masters, and the ones that need drawing are named.
3. Open a glyph and turn on Preview in the Masters panel. Correct the new master while the text below follows, with Match Moves for changes both masters need.
4. Press Play all, and tick Go beyond the masters, to find glyphs that go wrong on the way.
5. Make instances from the stops on the axes, then File > Build Font... with the variable TTF ([[Variable-Fonts]]).

## Clean up the outlines of a font

1. Font > Outline Audit... lists the problems by kind and by glyph.
2. Untick the kinds you meant to draw that way, and press Fix ticked. Undo (`Ctrl+Z`) takes it all back.
3. Click a glyph in the list to open it; the Outline check section rings what is left ([[Drawing]]).

## Build an icon font

1. With an icon set open, File > Build Icon Font... (`Alt+Ctrl+B`).
2. Choose the options in the dialog and build; [[Build-and-Export]] lists what an icon font build writes.

## Let an agent help

1. Open the dock (`Ctrl+J`) and choose Claude Code (or Codex, OpenCode, Grok Build).
2. Ask, for example: "space the lowercase of this font and propose kerning for the common pairs".
3. The window follows the agent's changes; anything that writes files asks you first, every time.
4. Undo (`Ctrl+Z`) takes back a change; a batch is one undo step.

## Use the Assistant

1. Preferences > Providers: choose a provider, enter its key, pick a model, and Turn the Assistant on.
2. Window > Assistant opens it in the dock. Ask in words; it runs FormMark's commands on the open project and never saves, builds or writes files.

## Save a build on Android

1. File > Build Font... and wait for the result.
2. Press Save beside a file and choose a folder in Android's save sheet, or Save all and pick a folder.
