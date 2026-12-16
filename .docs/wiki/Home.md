# FormMark wiki

FormMark is the Form family's icon and font studio. You draw icons, symbols and glyphs on one grid, keep them in a searchable library, and build icon sets, icon fonts and OpenType fonts, on your own computer with no account. Agent programs drive the same engine over MCP.

These pages are a way in. They grow as each version lands; today FormMark makes, opens, imports and saves projects, draws their glyphs on the canvas, cleans, combines and composes outlines, makes icon sets with live strokes, imports, tracing and colour, keeps every icon in a searchable library, sets up fonts with font info, character sets, spacing, metrics keys and a shaped text preview, kerns them with groups and OpenType features, interpolates masters along axes, builds fonts, icon fonts and icon exports, lets agents batch, read, look and build with you asked before every file write, and comes with demo projects (0.13.0), in the family's window with a sidebar of pages (0.14.0) that folds to a minirail, FormDeck's Home and the family's Preferences (0.15.0), and a window that keeps its menus, its side panel and the Icon Library usable down to its smallest size (0.16.0), with its menus in the system menu bar on macOS (0.16.1), and FormMark for Android, language model providers with the Assistant, OpenCode, Grok Build and Ollama in the dock, and its own titlebar on Linux and Windows (0.17.0).

## Start here

- [[Getting-Started]] · install, start the window and the engine, the ports
- [[Projects]] · the `.fmark` folder and the single files FormMark exports
- [[Drawing]] · the canvas, its tools and keys
- [[Paths-and-Components]] · the Path menu, the knife, composites and anchors
- [[Icon-Studio]] · icon sets, live strokes, SVG import, tracing, colour and the set check
- [[Library]] · every icon you have, searchable, with licences and credits
- [[Font-Basics]] · font info, character sets, spacing, metrics keys and the text preview
- [[Kerning-and-Features]] · kerning groups and pairs, proposals by rule, and OpenType features
- [[Variable-Fonts]] · axes, masters, instances, compatibility and interpolation
- [[Build-and-Export]] · fonts, icon fonts, icon files, app icons and code
- [[Scripting]] · Python scripts on the open project: the Scripting page, script.run, ./formmark script and the API reference
- [[Agents]] · the dock, the five agent programs, MCP and the command line

For how the branches and releases of this repository work, read `.docs/BRANCHING.md`.

## Three facts worth knowing early

1. The engine owns all state and work. The window draws what the engine says and sends your edits back, and the command line and an agent's tools reach the same engine.
2. Icons are glyphs. An icon set and a font are the same kind of project, drawn with the same tools and built by the same pipeline.
3. Nothing leaves your computer. The engine listens on 127.0.0.1 only.
