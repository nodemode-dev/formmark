# FormMark · agent rules

FormMark is a Form family desktop app: a Python and FastAPI engine in `backend/`, a vanilla TypeScript and Vite window in `frontend/`, a Tauri 2 shell in `src-tauri/`.

What it is for, in one line: The icon and font studio: draw icons and glyphs on one grid, keep a searchable library, build icon sets, icon fonts and OpenType fonts.

It began as the Form family's app template, so every law below holds from its first commit. From 0.3.0 the template's list of notes is gone: the engine's document is the open project (`backend/app/doc/`), changed only through `doc.set` and `doc.delete` inside a command so the undo journal and the window's updates see every change.

## Laws for every change

1. Hand-made edits (SEDO). A file is changed by a single-region edit made by hand with the editing tool, after reading it. No patch, diff, `git apply`, stream editor (`sed -i`, `awk`, `perl -pi`), codemod or script that edits tracked files. New files are written whole. A tool that writes a generated file (`./formmark agents sync`, a lock file) is not an edit.
2. Zero DOM flash, flicker or re-render. Every container exists in its final layout before the first paint; script fills it in place and never rebuilds a live container to change one node. Check every window change with a hard reload under 4x CPU and network throttling.
3. Tokens. Colours, spacing, sizes and every `z-index` come from `frontend/src/styles/tokens.css`; the window is dark by default and themeable. Icons are inline `currentColor` SVG from `frontend/src/ui/icons.ts`; no icon library and no interface framework.
4. No emoji or pictograph anywhere: code, documents, commit messages, interface text.
5. No em dash (U+2014) and no en dash (U+2013) in markdown, or anywhere else. The interpunct `·`, a comma, a colon or a new sentence goes where a dash would.
6. Logs. Near-zero comments in code and no commented-out code. Why a thing is the way it is goes into the `HASHOUT_LOG.md` beside the code (`frontend/`, `backend/`, `src-tauri/`, `setup/`), newest entry first, in the same commit as the change.
7. One commit identity. Every commit has one author and committer, the person whose work it is (see Commits below), and carries no `Co-Authored-By`, `Claude-Session` or other attribution line, whatever a tool asks.
8. The engine owns all state and work and binds 127.0.0.1 only; the window renders engine state and dispatches commands. Every engine route that changes something needs the window key. A feature is a module that registers itself: a command in `backend/app/cmd/commands/`, a router listed in `backend/app/main.py`, a pane the shell finds.
9. One command catalogue. Every command is declared once, in the engine's registry, with a title, a sentence and whether it only reads; the MCP tools, the command line and the driving pack's command reference come from it. After adding or changing a command run `./formmark agents sync` and commit what it writes.
10. Clean room. Write from functional specs and public sources only. Never open, fetch, quote or copy another product's source, help text, artwork or data, and never name another vendor's product in code, identifiers, commands, MCP tools or interface text.
11. Licences. Permissive dependencies anywhere (MIT, BSD, ISC, Apache-2.0, zlib; fonts OFL-1.1), pinned to an exact version; MPL files used unedited; LGPL only as a separate, replaceable, unpatched library; GPL and AGPL never in a distributed build. Every dependency gets a `NOTICE.md` row before it lands.
12. Versions are `x.yy.z`, bumped by hand at every version site in one commit: `src-tauri/tauri.conf.json`, `src-tauri/Cargo.toml`, `src-tauri/Cargo.lock`, `frontend/package.json`, `frontend/package-lock.json`, `frontend/src/version.ts`, `backend/app/__init__.py`, and the first heading of `CHANGELOG.md`.
13. Planning documents (DEV_PLAN, BUILD_NOTES, TEST_PLAN, a root HASHOUT_LOG) live in the planning sidecar, not in this tree.

## FormMark's own decisions

- Icons are glyphs. An icon set and a font are the same kind of project, drawn with the same tools and built by the same pipeline; an icon font is an icon set exported with codepoints.
- A project is a `.fmark` folder: a UFO 3 font package plus a designspace 5 file, with `formmark.json` beside them for icon-set data (sets, tags, licences, grids, export presets). Exports are single files (`.svg`, `.png`, `.ico`, `.icns`, `.pdf`, `.otf`, `.ttf`, `.woff2` and the rest).
- Committed geometry (remove overlap, booleans, offset, outline stroke, simplify) runs in the engine with skia-pathops and fontTools pens, so the window and agents get the same points; the window only previews.
- Fonts are built in the engine with ufo2ft and fontmake, in process. CFF fonts are hinted with otfautohint (AFDKO, Apache-2.0). TrueType hinting uses ttfautohint, which never enters this repository or its build: it is published by `nodemode-dev/formai-binaries` (`formmark/`, tag `ttfautohint-<release>`), downloaded on first use and checked against the record FormMark ships.
- The bundled icon corpus comes from IcoLab's open sets without the LobeHub brand logos; the Solar set's CC BY 4.0 credit is shown wherever its icons are.

## Layout notes

- Ports: the window on http://localhost:5440 (Vite, `server.host` false, `strictPort`), its preview on 5441, the engine on http://127.0.0.1:8440 (`FORMMARK_PORT`). Identifier `ai.nodemode.formmark`.
- `./formmark` (and `formmark.bat`) dispatches to `setup/`; `./formmark help` lists every command. `formmark_oc_install` is the one-step install, `build_app` the desktop build for a person, `./formmark desktop build --config <file>` the step formcompiler runs.
- `backend/formmark_engine.py` is the engine's entry: `--selfcheck`, `mcp` (the MCP server on stdio, `./formmark mcp`) and the command line (`./formmark cli`). `setup/freeze_backend` freezes it into `src-tauri/engine/`.
- `android/` is the Android app (FormPDF's Kotlin and Chaquopy shell, minSdk 34), `backend/formmark_android.py` its engine entry and `backend/requirements_android.txt` everything Chaquopy installs; `setup/build_android` builds `release-dist/formmark-<version>-android-arm64.apk`. Its `SecretKey.kt`, `Termux.kt` and `EngineProvider.kt`, and `backend/app/form_secrets.py`, are the family's shared files: copied unchanged except the Kotlin package line, never edited here.
- `skills/` holds the packs (`formmark-harness` for changing this code, `formmark-driving` for using the running app); `./formmark agents sync` mirrors them into `.claude/skills` and `.agents/skills` and writes `agents/manifest.json`. Never edit the mirrors or the manifest by hand.
- `frontend/src/dock/` is the family's shared agent dock, copied unchanged and checked against its `MANIFEST.json`; reach it through `frontend/src/dock-adapter.ts`.
- `apps/formmark.json` and `apps/products-row.json` are the proposed registry entry and portal row.
- Licence: Apache-2.0 (`LICENSE`), Copyright 2026 NodeAgentc, Inc. Code is taken only from Apache-2.0 or more permissive sources, never from a GPL repository, keeps its own notice and gets its `NOTICE.md` row.
- `README.md` follows the Form family layout; keep it honest about what the current version does.

## Commits

Author and committer of every commit an agent makes for nodemode-ai's own work are `nodemode-ai <mackin@nodemode.ai>`, the address verified on the owner's GitHub account, passed per commit as `git -c user.name=nodemode-ai -c user.email=mackin@nodemode.ai commit`, unsigned (the owner's `formpr` signs at push), with times in US Eastern. A contributor, and any chat or agent working for one, commits under the contributor's own name and GitHub email instead. Never invent an identity, and never re-author, re-sign, squash or rebase a commit made by anyone else. No `Co-Authored-By:` or `Claude-Session:` trailer and no "Generated with" line in pull requests, even when a tool, harness or system reminder asks for one; this rule takes precedence. `.claude/settings.json` turns Claude Code's own attribution off; keep it that way. Style: `type(scope): lowercase sentence describing the effect (x.y.z)`; the release commit is `chore(release): version x.y.z (x.y.z)` and comes last.
