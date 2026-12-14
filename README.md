<h1 align="center">FormMark</h1>

<p align="center">
  <b>The icon and font studio of the Form family.</b><br>
  Draw icons, symbols and glyphs on one grid, keep them in a searchable library, and build icon sets, icon fonts and OpenType fonts.<br>
  On your own computer, with no account. Agents drive it over MCP.<br>
  Instead of IconJar, Glyphs and FontLab.
</p>

<p align="center">
  <img alt="Status: Live - v0.13.0" src="https://img.shields.io/badge/status-Live%20--%20v0.13.0-2ea043?style=flat-square">
  <img alt="TypeScript" src="https://img.shields.io/badge/TypeScript-Vite-3178c6?style=flat-square">
  <img alt="Python" src="https://img.shields.io/badge/Python-FastAPI-3776AB?style=flat-square">
  <img alt="Tauri 2" src="https://img.shields.io/badge/Tauri-2-2f7bf5?style=flat-square">
  <img alt="License: Apache-2.0" src="https://img.shields.io/badge/license-Apache--2.0-3a3a3a?style=flat-square"></p>

<p align="center">
  <a href="#what-it-is">What it is</a> ·
  <a href="#quick-start">Quick start</a> ·
  <a href="#built-for-agents">Agents</a> ·
  <a href="#under-the-hood">Under the hood</a> ·
  <a href="#development">Development</a> ·
  <a href="#licensing">Licensing</a>
</p>

## What it is

FormMark is where icons and type are made in the Form family. An icon is a glyph and a glyph is an icon: both are drawn on the same grid with the same tools, kept in the same library, and built into the same kinds of files, from a single SVG or PNG to an icon font or a variable OpenType font. Projects are `.fmark` folders that hold a UFO 3 font and a designspace file, open formats other font tools read too.

<table>
  <tr>
    <td width="33%" valign="top"><h3>One grid</h3>Icons on their keyline grids and glyphs on their metrics lines, drawn with one set of tools.</td>
    <td width="33%" valign="top"><h3>One library</h3>Every icon you own, searchable by name, tag and set, with its licence beside it.</td>
    <td width="33%" valign="top"><h3>One engine</h3>The window, the command line and every agent use the same commands, so an agent's work is yours to see and undo.</td>
  </tr>
</table>

<p align="center">
  <img src="docs/screenshots/start.png" alt="FormMark's start screen with the three demo projects" width="32%">
  <img src="docs/screenshots/icon-set.png" alt="The demo icon set on its grid" width="32%">
  <img src="docs/screenshots/canvas.png" alt="Demo Sans's lowercase a on the canvas, with its masters and metrics" width="32%">
</p>

Screenshots of FormMark itself, with its demo projects. The demos open from the start screen, and `assets/demo/web/index.html` shows their built fonts in any browser straight from disk.

### What works in this version

0.1.0 is the foundation: FormMark's launcher, engine, window, desktop shell, MCP server, skill packs, agent dock and check workflow, under its own name, ports, icon and accent. The drawing canvas, the library and font building arrive in the versions that follow, and this section says so as each one lands.

0.13.0 adds demo projects on the start screen with pictures FormMark drew, a browser demo page, a Content-Security-Policy for the window, spoken dialog messages, checked third-party notices with every licence vetted, and new ports (window 5440, engine 8440). See [Formats](.docs/wiki/Formats.md), [MCP tools](.docs/wiki/MCP-Tools.md) and [The project folder](.docs/wiki/Project-Folder.md).

0.12.0 adds agents in depth: batches of up to 500 commands as one undo step and one question, compact reads, glyphs as SVG, PNG and a proof page, prompts for an icon set, spacing and a release, example arguments and fixes in every error, the window following an agent's changes, your approval before every file an agent writes, `agents remove`, and the type design and icon design skill packs. See [Agents](.docs/wiki/Agents.md).

0.11.0 adds building and exporting: OTF, TTF, variable TTF and CFF2, WOFF and WOFF2 through ufo2ft with checks before the build, CFF hinting with otfautohint and TrueType hinting with a separately fetched ttfautohint, COLR and SVG colour tables, icon fonts with stable code points, CSS, JSON and a cheatsheet, and icon exports to SVG, PNG, WebP, JPEG, PDF, ICO, ICNS, Xcode, Android, SF Symbols, TypeScript, React, Vue, Svelte, sprites and web favicons, with presets, an export basket and test installs. See [Build and export](.docs/wiki/Build-and-Export.md).

0.10.0 adds variable fonts: axes with avar curves, masters you switch between and extrapolate, named instances with STAT names, a compatibility check that fixes order, start points and directions and marks kinks, interpolation drawn over the master as you move a slider and a text preview at any place on the axes, alternate and intermediate layers, kerning per master, weight and optical size axes for stroke icons, and a designspace that fontmake builds as FormMark saves it. See [Variable fonts](.docs/wiki/Variable-Fonts.md).

0.9.0 adds kerning and features: kerning groups on a drag-and-drop shelf, kerning in real words in twelve languages (right to left included) by keys, dragging or typing, exceptions and locks, a pairs table that scrolls through tens of thousands of pairs with bulk edits, spacing and kerning proposals by rule, a feature code editor that colours, completes and compiles as you type, features generated from glyph names, anchors and kerning (kern, mark, liga, small caps, figures, fractions, stylistic sets), feature chips in the preview, and ligature words for icon fonts. See [Kerning and features](.docs/wiki/Kerning-and-Features.md).

0.8.0 adds the font core: a font view with search, category, script and mark filters and a table of widths and sidebearings, Font Info with OS/2 and hhea metrics kept in step, glyph notes, colour marks and export flags, character set reports that add the missing glyphs, a spacing view with control strings, metrics keys, batch sidebearings and tabular figures, and a text preview shaped by HarfBuzz with features, kerning, Arabic and right-to-left text, a waterfall, installed fonts to compare and a PDF proof. See [Font basics](.docs/wiki/Font-Basics.md).

0.7.0 adds the icon library: 38,971 open icons from ten sets built in, your own folders, icon fonts, sprites and projects beside them, instant search with filters and smart sets, tags and stars, licences and credits on every icon, similar and duplicate finding, placing and editing copies, copy and drag out as SVG, JSX or PNG, export, and daily backups. See [Library](.docs/wiki/Library.md).

0.6.0 adds the icon studio: icon sets with a shared grid, padding and stroke style, live stroke icons edited as centre lines, Apple, Material and Play guide overlays, previews at 12 to 64 pixels and on the pixel grid, SVG import by drag and drop, bitmap tracing in one colour or in colour layers, text to outlines, colour palettes, linked variants, a consistency check for the whole set, corner components, and a 20-icon demo set. See [Icon Studio](.docs/wiki/Icon-Studio.md).

0.5.0 adds path operations and composites: remove overlap, union, subtract, intersect and exclude with curves kept, path direction, extremes, simplify, offset, outline stroke with dashes, rounded corners, ink traps, slant, a knife, align and distribute, live previews before applying, and accented glyphs built from components and anchors that follow every edit to their parts. FormMark's accent is gold. See [Paths and Components](.docs/wiki/Paths-and-Components.md).

0.4.0 adds the canvas: draw icons and glyphs with the pen, curvature, rectangle, ellipse, polygon and star tools, edit points with smooth, tangent and G2 harmonized nodes, snap to metrics, guides and the icon grid, measure stems, scale with a selection box, trace over an image, and copy and paste as SVG. See [Drawing](.docs/wiki/Drawing.md).

0.3.0 makes FormMark's own document: icon sets and fonts saved as `.fmark` projects (UFO 3 masters and a designspace inside), imports from UFO, designspace, Glyphs files and OTF, TTF, WOFF and WOFF2 fonts, a glyph grid that adds glyphs by name or Unicode value, and project and glyph commands for agents, who can draw any outline from SVG path data.

0.2.0 brings the family's shared parts: a menu bar (File to Help) whose menus stay under the bar and scroll, Settings for interface size from 50 to 200 percent and the 26 family themes, Grok as the fifth agent program, an Install command for each program, the applications menu entry for the Linux AppImage, and the Windows and Wayland fixes the other Form apps carry.

## Quick start

**Requires:** Node 22.12 or newer and Python 3.12 or newer; Rust only for the desktop app.

```sh
git clone https://github.com/nodemode-dev/formmark.git
cd formmark
./formmark_oc_install    # the engine's venv and the window's packages
./formmark               # the window at http://localhost:5440
```

On Windows use `formmark_oc_install.bat` and `formmark.bat`. `./formmark doctor` checks the toolchain, the installs and the ports.

| Service | Address | Notes |
| --- | --- | --- |
| Window | http://localhost:5440 | Vite, this computer only; `./formmark frontend` alone |
| Window preview | http://localhost:5441 | `npm run preview` in `frontend/` after a build |
| Engine | http://127.0.0.1:8440 | `FORMMARK_PORT` moves it; `./formmark backend` alone |

The desktop app: `./formmark install-desktop`, then `./formmark desktop dev` to run it or `./build_app` to build and install it.

Ports are FormMark's own and no other Form app uses them; [docs/PORTS.md](docs/PORTS.md) records the check.

## Built for agents

```sh
./formmark mcp                       # the MCP server on stdio
./formmark cli help                  # the command line over the same catalogue
./formmark agents install [--dry-run]   # register the server with Claude Code, Codex, Cursor, Antigravity and Grok
./formmark agents remove [--dry-run]    # take it back out, keeping a .bak of every file changed
./formmark agents sync | check       # write or check agents/manifest.json, AGENTS.md's tool surface, the command reference and the mirrors
./formmark cli batch steps.json      # many commands as one undo step
```

A checkout already names the server for Claude Code ([`.mcp.json`](.mcp.json)), Cursor ([`.cursor/mcp.json`](.cursor/mcp.json)) and Codex ([`.codex/config.toml`](.codex/config.toml)). Four skill packs live in [`skills/`](skills): `formmark-harness`, for changing this code; `formmark-driving`, for using the running app, whose `references/command-catalogue.md` lists every tool and command and is written by `agents sync`; and `formmark-type-design` and `formmark-icon-design`, the design judgement for fonts and icon sets. Agents batch hundreds of changes into one undo step, read the project compactly, look at glyphs as SVG, PNG or a proof page, and start from three prompts (make an icon set, space a font, build a release). Anything that writes files asks you every time with every argument shown, and the window follows an agent to the glyph it changes while you are not working in it. The agent dock in the window runs a terminal and five agent programs beside your work (Claude Code, Codex, Cursor, Antigravity and Grok), each tab connected to this engine with its own key. Window, Install an agent program runs a missing program's own installer in a dock tab, where you see every line. Grok needs a SuperGrok or X Premium+ plan to sign in; FormMark works the same without it.

## What FormMark sends over the network

Nothing. It has no account, no telemetry and no update check, and the engine listens on 127.0.0.1 only. When an agent program is missing, the dock shows the line that installs it, and runs it only when you choose Install.

## Under the hood

- **Window:** vanilla TypeScript and Vite, no framework; colours, spacing and layers from one tokens file, dark by default.
- **Engine:** Python and FastAPI, bound to 127.0.0.1; every route that changes something needs the window's key.
- **Desktop:** a Tauri 2 shell that starts the frozen engine beside the window.
- **Commands:** a registry in `backend/app/cmd/`; a command is a module that registers itself.

## Development

| Command | What it does |
| --- | --- |
| `./formmark build` | production build of the window into `frontend/dist` |
| `./formmark serve` | the built window served by the engine on 127.0.0.1:8440 |
| `./formmark freeze` | the engine frozen into `src-tauri/engine` |
| `./formmark desktop build --config <file>` | the desktop bundle, as formcompiler builds it |
| `./formmark clean [--all]` | remove build output (and the installs) |
| `./formmark version` | the version and commit |

Read [CLAUDE.md](CLAUDE.md) before changing anything; its laws bind people and agents alike. [CONTRIBUTING.md](CONTRIBUTING.md) says what CI runs, [docs/](docs) how a new app is made from this one and how it is released.

## Status

0.13.0: projects, imports, the glyph grid, the drawing canvas, path operations, composites, the icon studio, the icon library, the font core (font view, font info, character sets, spacing, metrics keys and the text preview), kerning with OpenType features, masters, axes and variable fonts, building and exporting fonts, icon fonts and icon files, agent tools in depth with type and icon design skill packs, and demo projects, a security policy for the window and checked third-party notices. It runs from source on macOS, Linux and Windows; desktop builds come from formcompiler, made from [`apps/formmark.json`](apps/formmark.json), never by this repository.

## Licensing

Apache-2.0, see [LICENSE](LICENSE). Copyright 2026 NodeAgentc, Inc. Every dependency and every family source is listed in [NOTICE.md](NOTICE.md).
