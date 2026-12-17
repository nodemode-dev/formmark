# Architecture

FormMark is one engine that owns every project and one window that shows it. The engine (Python and FastAPI on `127.0.0.1:8440`) holds the open project, runs every command, keeps undo and redo, does the geometry and builds fonts. The window (vanilla TypeScript and Vite on 5440) draws what the engine says and does only the tool math of the moment. The desktop shell (Tauri 2) and the Android shell (Kotlin and Chaquopy) start the same engine and show the same window. The longer design notes are in `docs/ARCHITECTURE.md`; the laws every part keeps are in `CLAUDE.md`.

## Top-level folders

| Folder | What lives there |
| --- | --- |
| `backend/` | The engine: `backend/app/cmd/` (the command catalogue, one module per area under `backend/app/cmd/commands/`), `backend/app/doc/` (the project model, the project and its undo journal, load and save, and the font operations), `backend/app/build/` and `backend/app/export/` (font builds and exports), `backend/app/library/` (the icon library), `backend/app/scripting/`, `backend/app/routers/`, `backend/app/services/` (providers, agent finder and the rest), `backend/tests/`, and the entry points `backend/formmark_engine.py` (desktop) and `backend/formmark_android.py` (Android) |
| `frontend/` | The window: `frontend/src/ui/` (shell, menus, sidebar, canvas, dialogs, preferences), `frontend/src/io/`, `frontend/src/dock/` (the family's shared dock), `frontend/src/styles/` |
| `src-tauri/` | The desktop shell: the frozen engine's lifetime, the title bar, menus and file associations |
| `android/` | The Android shell ([[Android]]) |
| `skills/` | The skill packs: `skills/formmark-harness` (changing FormMark's code), `skills/formmark-driving` (using the app), `skills/formmark-type-design`, `skills/formmark-icon-design` |
| `agents/` | `agents/manifest.json`, what FormMark offers agents |
| `apps/` | `apps/formmark.json`, the registry entry for formcompiler, and `apps/products-row.json`, the portal row |
| `setup/` | Every script the `./formmark` dispatcher runs, the MCP stdio launcher, the notices generators, `setup/build_android` |
| `docs/` | `docs/ARCHITECTURE.md`, `docs/RELEASE.md`, `docs/PORTS.md`, `docs/NEW_APP.md` |
| `assets/` | Icons and pictures |

## How an action flows

1. A person drags a point on the canvas (`frontend/src/ui/canvas/`). The tool previews the gesture locally, hit testing and snapping in the window.
2. On release the window sends the whole contour list back with `glyph.set_outline`: one command, one undo step.
3. The engine changes the project only through `Project.set` and `Project.delete` inside the command, so the undo journal keeps the before and after of exactly the parts it touched, and the change event names those parts.
4. Every window updates its mirror from the change event; nothing is reloaded whole.
5. An agent's call (MCP, the command line, the Assistant) runs the same command through the same catalogue, so it is the person's to see and undo, and it works with the window closed.

The window's menus are built from its own commands and the engine's catalogue: `frontend/src/ui/menubar.ts` sorts engine commands into File, Edit, View, Glyph, Font, Kerning, Features, Icon and Help by the first part of their name.

## The project

A project is a `.fmark` folder: formmark.json (kind, name, axes, masters and icon-set data), a designspace file when there are axes, and one UFO 3 package per master. The open project, with its history, is kept in the data folder between runs. Details are on [[Project-Folder]] and [[Projects]].

## Programs that stay outside

ttfautohint is offered under the FreeType License or the GNU GPL and links LGPL code, so it is never in this repository. nodemode-dev/formai-binaries builds it; FormMark downloads the archive for its computer the first time it needs it, checks every file against the record it ships, and runs it as a separate process. The Android app carries the Android build of it (`setup/android_binaries.py`).

## Android

The Android app runs the same engine through Chaquopy. Compiled packages without an Android build (skia-pathops, cffsubr, afdko, openstep-plist) are guarded: removing overlaps, path booleans, stroke outlining, CFF hinting and `.glyphs` import say so, and font builds keep overlaps. See [[Android]].

## Related

[[Development-Workflow]] · [[Agents-and-MCP]] · [[Android]] · [[Releasing]]
