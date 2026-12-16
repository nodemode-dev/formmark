# Architecture

How FormMark is put together, and where each part of the studio will live as it lands. The laws every part keeps are in `CLAUDE.md`.

## Three processes, one owner of state

| Part | Where | Owns |
| --- | --- | --- |
| Engine | `backend/`, Python and FastAPI on 127.0.0.1:8440 | every project, every command, undo and redo, geometry, font builds, the library index |
| Window | `frontend/`, vanilla TypeScript and Vite on 5440 | what the person sees and the tool math of the moment (dragging a point, snapping, hit testing); it sends commands and renders what the engine says |
| Desktop shell | `src-tauri/`, Tauri 2 | the window frame, the frozen engine's lifetime, the system's menus and file associations |

The MCP server, the command line and the window all reach the same command catalogue (`backend/app/cmd/`), so an agent's change is the person's to see and undo, and an agent can work with the window closed.

## The project

A FormMark project is a `.fmark` folder:

```
MyIcons.fmark/
  formmark.json         kind, name, axes, each master's file and location, and the icon-set data
  project.designspace   axes, masters and their locations (designspace 5), written when there are axes
  masters/
    Regular.ufo/        one UFO 3 package per master: glyphs, metrics, kerning, groups, features
```

Icons and glyphs are the same thing in the model: a glyph with contours, components and anchors, and, for an icon, its tags, grid and export sizes in `formmark.json`. Everything FormMark exports is a single file: SVG, PNG, PDF, ICO and ICNS per icon, and OTF, TTF and WOFF2 per font.

In the engine (`backend/app/doc/`) the open project is plain data (`model.py`), changed only through `Project.set` and `Project.delete` inside a command, so the undo journal keeps the before and after of exactly the parts a command touched and each change event names those parts (`project.py`). The open project, with its history, is kept in the data folder between runs, so the command line and a crash lose nothing. `fmark.py` saves and opens `.fmark` folders through ufoLib2 and imports UFO, designspace, `.glyphs` and `.glyphspackage` (glyphsLib), VFJ (`backend/app/export/sourcefiles.py`, which also writes UFO, `.glyphs` and VFJ exports) and OTF, TTF, WOFF and WOFF2 (fontTools); `outline.py` draws outlines through fontTools pens. The window keeps a copy of the project's summary and refetches only the glyphs a change names (`frontend/src/ui/project-store.ts`).

The canvas (`frontend/src/ui/canvas/`) edits the engine's own point lists. A tool previews a gesture locally and, on release, sends the whole contour list back with `glyph.set_outline`, so each gesture is one undo step in the engine's journal and an agent's change and the person's share one history. Geometry the canvas needs while dragging (hits, splits, shapes, transforms, G2 and tension) runs in the window on those point lists; geometry that must be exact and shared (decomposing components, reading SVG, from 0.5.0 the path operations) runs in the engine.

## Where each part of the studio lives

| Part | Engine | Window |
| --- | --- | --- |
| Project model, load and save | `backend/app/doc/` and `backend/app/io/` | a mirror kept by change events, never reloaded whole |
| Drawing | commands that set outlines | `frontend/src/canvas/` and `frontend/src/tools/` |
| Path operations | skia-pathops and fontTools pens, the one authority | previews only |
| Library | an index with full-text search | the grid, its filters and drag out |
| Spacing, kerning, features | the model and fontTools' feature compiler | the views and the text preview (HarfBuzz) |
| Building | ufo2ft and fontmake in process; otfautohint for CFF; ttfautohint, downloaded from formai-binaries, for TrueType | progress and results |

The folders named above that do not exist yet are created by the version that brings them.

## Third-party programs that stay outside

ttfautohint is offered under the FreeType License or the GNU GPL and links LGPL code, so it is never in this repository or its build. `nodemode-dev/formai-binaries` builds and publishes it (`formmark/`, tag `ttfautohint-<release>`); FormMark downloads the archive for its computer when it first needs it, checks every file against the record it ships, and runs the program as a separate process.
