# FormMark wiki

FormMark is the Form family's icon and font studio. You draw icons, symbols and glyphs on one grid, keep them in a searchable library, and build icon sets, icon fonts and OpenType fonts, on your own computer with no account. Agent programs drive the same engine over MCP.

**Current version:** v0.22.0 · **Stack:** Python and FastAPI engine (fontTools, ufoLib2, ufo2ft), vanilla TypeScript and Vite window, Tauri 2 desktop shell, Kotlin and Chaquopy Android shell · **Platforms:** macOS, Windows, Linux, Android (experimental), web (from the source folder)

These pages are a way in. They grow as each version lands; today FormMark makes, opens, imports and saves projects, draws their glyphs on the canvas, cleans, combines and composes outlines, makes icon sets with live strokes, imports, tracing and colour, keeps every icon in a searchable library, sets up fonts with font info, character sets, spacing, metrics keys and a shaped text preview, kerns them with groups and OpenType features, interpolates masters along axes, builds fonts, icon fonts and icon exports, lets agents batch, read, look and build with you asked before every file write, and comes with demo projects (v0.13.0), in the family's window with a sidebar of pages (v0.14.0) that folds to a minirail, FormDeck's Home and the family's Preferences (v0.15.0), and a window that keeps its menus, its side panel and the Icon Library usable down to its smallest size (v0.16.0), with its menus in the system menu bar on macOS (v0.16.1), and FormMark for Android, language model providers with the Assistant, OpenCode, Grok Build and Ollama in the dock, and its own titlebar on Linux and Windows (v0.17.0). v0.18.0 added snap suggestions, quick measurements, colour gradients and variable colour, source exports and the kerning audit; v0.19.0 TrueType hinting by hand, variable components and skins, drawing and tracing tools, Python scripting, actions and batch export, and live booleans.

## Status at a glance

| Area | State |
| --- | --- |
| Projects, drawing, paths, icon sets, the library, font basics, kerning, features, variable fonts, builds and exports | Stable, in daily use |
| TrueType hinting by hand, variable components, skins, scripting, actions, batch export, live booleans (v0.19.0) | Working, **in testing**; known issues in the CHANGELOG (no hints in variable TTFs, pen pressure tried only with simulated events) |
| The Assistant and model providers, OpenCode and Ollama in the dock (v0.17.0) | Working, **in testing** |
| Desktop app | Built by formcompiler; no run on macOS or Windows recorded in this wiki |
| Android app (v0.17.0) | **Experimental**: no device check recorded; overlap removal, booleans, stroke outlining and CFF hinting are not available; projects cannot be saved to the device yet |
| iPad | **Not built** |
| Tests | `backend/tests` (window authority and MCP), run in CI; no window tests |

## User Manual

For the person using FormMark: [[User-Manual]] (the overview), then [[Manual-Getting-Around]], [[Manual-Menus]], [[Manual-Keyboard]], [[Manual-Android]] and [[Manual-Tasks]], with the feature pages below.

## Start here

- [[Getting-Started]] · download, install, start the window and the engine, build, the ports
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
- [[Agents-and-MCP]] · the dock, the agent programs (Claude Code, Codex, OpenCode, Grok Build, Cursor, Antigravity), the Assistant, the transports and how each program connects
- [[MCP-Tools]] · the MCP tools, prompts and resources
- [[Formats]] and [[Project-Folder]] · what FormMark opens and writes, and the `.fmark` folder in detail

## For developers

- [[Architecture]] · the engine, the window, the shells, the top-level folders and how an action flows
- [[Android]] · the APK, what works there, saving and its known gaps, Termux
- [[Development-Workflow]] · conventions, the HASHOUT logs and what CI runs
- [[Releasing]] · formcompiler, the version sites and the Android extra
- [[Troubleshooting]] · known problems and their fixes

For how the branches and releases of this repository work, read `.docs/BRANCHING.md`.

## Editing this wiki

The source of truth is `.docs/wiki/` in this repository. Edit pages there on a `docs/*` branch and merge through a pull request. The `wiki` workflow (`.github/workflows/wiki.yml`) publishes the folder to the GitHub wiki on every push to main that touches it; direct edits in the GitHub wiki UI are overwritten by the next publish. The GitHub wiki must have one page created by hand once before the first publish.

No emoji and no em dash on any page; use the interpunct `·`, a comma, a colon or parentheses. Versions are written `vX.Y.Z` with dots; times are US Eastern.

## Three facts worth knowing early

1. The engine owns all state and work. The window draws what the engine says and sends your edits back, and the command line and an agent's tools reach the same engine.
2. Icons are glyphs. An icon set and a font are the same kind of project, drawn with the same tools and built by the same pipeline.
3. Nothing leaves your computer. The engine listens on 127.0.0.1 only.
