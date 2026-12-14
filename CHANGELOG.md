# Changelog

Every release of FormMark, newest first. Each section is the release notes formcompiler publishes: what changed for the person using the app, then what changed for developers.

## 0.1.0

The first version of FormMark: its foundation, under its own name. The drawing canvas, the icon library and font building come in the versions that follow.

For the person using it:

- FormMark's own window, icon and splash, in its accent green, with dark text on green buttons and a darker green in the light theme so every label stays readable.
- The engine on your computer and the window on your screen, on FormMark's own ports (window 5430, engine 8430), which no other Form app uses.
- An agent dock in the window, and an MCP server, so an agent program can work in the same engine you do. For now the document it keeps is the family template's list of notes: add a note, remove one, clear the list.
- Nothing is sent over the network.

For developers:

- `./formmark` boots the engine on 127.0.0.1:8430 and the window on http://localhost:5430; `install`, `install-desktop`, `desktop dev`, `desktop build`, `doctor`, `mcp`, `cli`, `agents`, `build`, `serve`, `freeze`, `clean` and `version` work on macOS, Linux and Windows (`formmark.bat`).
- One command catalogue in the engine feeds the MCP tools, the command line and the driving skill pack's reference; `./formmark agents sync` writes `agents/manifest.json` and the mirrors, and `agents check` fails on drift.
- `ci.yml` type-checks and builds the window, compiles, self-checks and probes the engine, checks the scripts and runs `agents check`.
- `apps/formmark.json` and `apps/products-row.json` propose the registry entry and the portal row.
- One layer scale in `tokens.css` for the canvas, panels, menus, dialogs, drags and toasts, and `setup/check_layers.py` in CI so no `z-index` leaves it.
- `docs/ARCHITECTURE.md`, `docs/PORTS.md`, `PROVENANCE.md` and the wiki in `.docs/wiki`.
