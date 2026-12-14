# Changelog

Every release of FormMark, newest first. Each section is the release notes formcompiler publishes: what changed for the person using the app, then what changed for developers.

## 0.2.0

FormMark takes on the parts every Form app shares, so it looks, starts and works with agents the way the rest of the family does.

For the person using it:

- A menu bar: File, Edit, View, Glyph, Font, Icon, Window and Help. A long menu never covers the bar, is at most three quarters of the window tall, and shows a small fade and pill at its bottom while more rows are below. Glyph, Font and Icon say what will fill them; they fill as the canvas, the font view and the library arrive.
- Settings (File, Settings, or Ctrl and comma; Command and comma on a Mac): interface size from 50 to 200 percent, the 26 family themes with FORM-DARK as the start, and the accent colour, with Default green to go back. The interface size is kept for the next start and the smallest window grows with it.
- View, Zoom In, Zoom Out and Actual Size change the size of the whole interface. They have no keys, because the canvas will use those keys for its own zoom.
- Grok joins Claude Code, Codex, Cursor and Antigravity in the agent dock. Grok needs a SuperGrok or X Premium+ plan to sign in; FormMark works the same without it.
- Window, Install an agent program runs a missing program's own installer in a dock tab, where you see every line, and opens the program when it ends.
- Claude Code tabs start with FormMark connected even when the note it is given is long, and a tab that restarts gets a new key.
- On Linux, the AppImage adds FormMark to your applications menu, tells you once, and lets you remove it then or later in Settings. FormMark's own Wayland libraries are set aside when they would stop the window from opening.
- On Windows, the installer ends a running engine before it replaces it, and a second engine never fights the first for the port.
- Help, About FormMark shows the version and the licence. The side panel starts with the FormMark name and mark.

For developers:

- The agent dock module is 2.3.1 and the shared finder `agent_lookup.py` is 1.2.0, both byte for byte; `agents check` holds both to their hashes.
- `./formmark agents install` registers the server with five programs, Grok through `~/.grok/config.toml`; `POST /api/agents/install` runs a program's installer in a dock tab.
- The engine lock records the shell's process and both start times, so a leftover engine is ended and a busy one is refused.
- `src-tauri/windows/hooks.nsh`, `system_wayland.rs`, `desktop_entry.rs` and `ui_scale.rs` come from the family as they ship there.
- `menubar.ts` follows FORM-MENU-OVERLAP-FIX 1.2.0: `openUnder`, `menuCap`, `barFloor` and the more-below hint.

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
