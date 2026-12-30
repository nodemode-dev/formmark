<p align="center">
  <img src="assets/app-icon/formmark-256.png" width="128" height="128" alt="FormMark icon: a gold ribbon mark with the Form mark">
</p>

<h1 align="center">FormMark</h1>

<p align="center">
  <b>FormMark - instead of IconJar, Glyphs & FontLab: the local first icon and font studio from the FormAI family of apps. Draw icons and glyphs on one grid, keep them in a searchable library, and build icon sets, icon fonts and OpenType fonts. Built and released for macOS, Windows and Linux. Runs on your own computer, no account. Free & open-source under Apache-2.0.<br>
</p>

<p align="center">
  <img alt="version 0.24.1" src="https://img.shields.io/badge/version-0.24.1-eef0f4?style=flat-square">
  <img alt="Python and FastAPI" src="https://img.shields.io/badge/engine-Python%20%2B%20FastAPI-3776AB?style=flat-square&logo=python&logoColor=white">
  <img alt="TypeScript and Vite" src="https://img.shields.io/badge/TypeScript-Vite-3178c6?style=flat-square">
  <img alt="macOS, Windows, Linux, Android" src="https://img.shields.io/badge/macOS%20%C2%B7%20Windows%20%C2%B7%20Linux%20%C2%B7%20Android-native-2f7bf5?style=flat-square">
  <img alt="License: Apache-2.0" src="https://img.shields.io/badge/license-Apache--2.0-3a3a3a?style=flat-square">
  <img alt="Status: Live - v0.24.1" src="https://img.shields.io/badge/status-Live%20--%20v0.24.1-2ea043?style=flat-square">
</p>

<p align="center">
  <a href="https://formmark.formai.tools/"><b>Download FormMark on formai.tools</b></a> ·
  <a href="#run-it-from-source">Run it from source</a>
</p>

<br>

<p align="center">
  <img src="docs/images/formmark-hero.jpg" alt="The bell icon of the demo icon set on FormMark's canvas: a live stroke drawn as gold centre lines on the keyline grid, the tool rail at the left and the icon's width, ligature word and stroke settings in the inspector at the right" width="100%">
  <br>
  <sub>The demo set's bell on the canvas: a live stroke edited as its centre lines, on the icon grid with its keylines.</sub>
</p>

<p align="center">
  <a href="#features">Features</a> ·
  <a href="#everything-in-the-box">In the box</a> ·
  <a href="#built-for-agents">Agents</a> ·
  <a href="#under-the-hood">Under the hood</a> ·
  <a href="#download">Download</a> ·
  <a href="#run-it-from-source">Run from source</a>
</p>

<br>

<table>
  <tr>
    <td width="25%" valign="top"><h3>One grid</h3>An icon is a glyph and a glyph is an icon: icons on their keyline grids and glyphs on their metrics lines, drawn with one set of tools.</td>
    <td width="25%" valign="top"><h3>One library</h3>Every icon you own, searchable by name, tag and set, with its licence beside it: 38,971 open icons built in, and your own folders, fonts and sprites.</td>
    <td width="25%" valign="top"><h3>Real fonts</h3>OTF, TTF, variable fonts, WOFF2 and icon fonts, built from UFO 3 masters and a designspace that other font tools read too.</td>
    <td width="25%" valign="top"><h3>Agents drive it</h3>The window, the command line, the Assistant and Claude Code, Codex, OpenCode, Grok Build, Cursor or Antigravity in the agent dock use the same commands, so an agent's work is yours to see and undo.</td>
  </tr>
</table>

<br>

## Features

FormMark opens on Home, with the pages in the sidebar: the Icon Library, Commands, and the open project's own views.

<table>
  <tr>
    <td width="50%" valign="top">
      <img src="docs/images/formmark-home.png" alt="Home in FormMark with the greeting, a card to start an icon set or a font or open a file, and the three demo projects below: the demo icon set, Demo Sans and Demo Duo" width="100%">
      <br><sub>Home: start an icon set or a font, open or import a file, or open one of three demos.</sub>
      <h3>Start in one place</h3>
      New icon sets and fonts, .fmark projects, and imports from UFO, designspace, Glyphs files and OTF, TTF, WOFF and WOFF2 fonts.
    </td>
    <td width="50%" valign="top">
      <img src="docs/images/formmark-library.png" alt="The Icon Library searching for arrow across ten open icon sets, with 4,595 results in a grid, the sets and smart sets at the left and the selected icon's tags, licence and actions at the right" width="100%">
      <br><sub>4,595 arrows across the built-in sets, found as you type.</sub>
      <h3>A library you can search</h3>
      Ten open sets built in, beside your own folders, icon fonts, sprites and projects, with tags, stars, smart sets and the licence of every icon.
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <img src="docs/images/formmark-icon-set.png" alt="The demo icon set with twenty icons on a 24 grid, from arrows to a heart, home, mail and a star, each with its name and code point" width="100%">
      <br><sub>The demo icon set: twenty icons on a shared 24 grid.</sub>
      <h3>Icon sets on a shared grid</h3>
      Padding, stroke style and guides for the whole set, previews at 12 to 64 pixels, SVG import, bitmap tracing and a consistency check.
    </td>
    <td width="50%" valign="top">
      <img src="docs/images/formmark-icon-canvas.png" alt="The bell icon open on the canvas with its live stroke, the keyline grid, and its width, ligature word, stroke, colour and sizes in the inspector" width="100%">
      <br><sub>A live stroke icon: edit the centre lines, set the width, caps and joins.</sub>
      <h3>One canvas for both</h3>
      Pen, curvature and shape tools, smooth and G2 points, snapping, a knife, path operations with curves kept, and components that follow their parts.
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <img src="docs/images/formmark-font.png" alt="Demo Sans in the font view: twelve glyphs from .notdef and space to H, O, F, M and lowercase letters, with filters by name, category, script and master" width="100%">
      <br><sub>Demo Sans, a two-master font on a weight axis, in the font view.</sub>
      <h3>Fonts with masters and axes</h3>
      Font Info, character sets that add the missing glyphs, spacing with metrics keys, masters you switch between and variable fonts with named instances.
    </td>
    <td width="50%" valign="top">
      <img src="docs/images/formmark-kerning.png" alt="Kerning with the words HOOF Moon Fork mark set large in Demo Sans, ready to click between two glyphs and kern them" width="100%">
      <br><sub>Kerning in real words: click between two glyphs, then type, drag or use the keys.</sub>
      <h3>Kerning and features</h3>
      Kerning groups, exceptions and locks, a pairs table for tens of thousands of pairs, and feature code that colours, completes and compiles as you type.
    </td>
  </tr>
</table>

## Everything in the box

| | |
| --- | --- |
| **Projects** | `.fmark` folders that hold UFO 3 masters and a designspace. Imports from UFO, designspace, Glyphs files and OTF, TTF, WOFF and WOFF2 fonts, and a glyph grid that adds glyphs by name or Unicode value. [Projects](.docs/wiki/Projects.md), [The project folder](.docs/wiki/Project-Folder.md) |
| **Drawing** | Pen, curvature, pencil, brush, rectangle, ellipse, polygon and star tools, and a pencil that redraws part of an outline; smooth, tangent and G2 points, handles pulled out of any point, points that slide along their outline, and Tunni Lines that move two handles together; guides that carry the points on them; an outline check that rings problems as you draw and repairs them, for a glyph or the whole font; snap suggestions while dragging (grid, nodes, handles, extremes, stems, metrics, guides, other masters and related glyphs) that Tab cycles through; quick measurements on the canvas and the Measure tool; quick transformations that flip the selection with one key and turn, scale or slant it while a key is held; tracing over an image, and copy and paste as SVG. [Drawing](.docs/wiki/Drawing.md) |
| **Paths and components** | Remove overlap, union, subtract, intersect and exclude with curves kept, offset, outline stroke, rounded corners, ink traps, slant and a knife, with live previews; accented glyphs built from components and anchors. [Paths and components](.docs/wiki/Paths-and-Components.md) |
| **Icon studio** | Icon sets with a shared grid, padding and stroke style, live stroke icons, Apple, Material and Play guide overlays, pixel previews, bitmap tracing in colour layers, palettes, linked variants and a consistency check. [Icon studio](.docs/wiki/Icon-Studio.md) |
| **Library** | 38,971 open icons from ten sets, your own folders, icon fonts, sprites and projects beside them, instant search, smart sets, tags and stars, licences and credits, similar and duplicate finding, drag out as SVG, JSX or PNG, and daily backups. [Library](.docs/wiki/Library.md) |
| **Fonts** | A font view with filters and a metrics table, Font Info with OS/2 and hhea metrics in step, character set reports, spacing with control strings and metrics keys, and a text preview shaped by HarfBuzz, right to left included, with a waterfall and a PDF proof. [Font basics](.docs/wiki/Font-Basics.md) |
| **Kerning and features** | Groups on a drag-and-drop shelf, kerning in real words in twelve languages, a pairs table with bulk edits, proposals by rule, and a feature code editor with kern, mark, liga, small caps, figures, fractions and stylistic sets generated for you. [Kerning and features](.docs/wiki/Kerning-and-Features.md) |
| **Variable fonts** | Axes with avar curves, masters from a style name, another font file or extrapolation, width and weight changed with the stems kept, masters matched point for point, named instances from the stops on the axes with STAT names, a map of the design space, interpolation that plays along the axes while you edit, and weight and optical size axes for stroke icons. [Variable fonts](.docs/wiki/Variable-Fonts.md) |
| **Build and export** | OTF, TTF, variable TTF and CFF2, WOFF and WOFF2 through ufo2ft with checks first, hinting, COLR and SVG colour, icon fonts with stable code points and a cheatsheet, and icons to SVG, PNG, PDF, ICO, ICNS, Xcode, Android, web components and sprites. [Build and export](.docs/wiki/Build-and-Export.md) |

Three demo projects open from Home as unsaved copies, and `assets/demo/web/index.html` shows their built fonts in any browser straight from disk. How every part works, and what a change to it must keep true, is in the wiki (source in [.docs/wiki](.docs/wiki/Home.md)); the file formats are in [Formats](.docs/wiki/Formats.md).

<table>
  <tr>
    <td width="50%" valign="top">
      <img src="docs/images/formmark-glyph.png" alt="Demo Sans's lowercase a on the canvas between its metrics lines, with the Light master chosen, the weight slider, and its width and sidebearings in the inspector" width="100%">
      <br><sub>Demo Sans's a on its metrics lines, with the masters and the glyph's metrics beside it.</sub>
    </td>
    <td width="50%" valign="top">
      <img src="docs/images/formmark-font-light.png" alt="Demo Sans in the font view in a light theme, with the gold accent on the selected glyph a" width="100%">
      <br><sub>One of the 26 family themes, in light, with FormMark's gold accent.</sub>
    </td>
  </tr>
</table>

## Built for agents

The window, the command line and the MCP server call the same command catalogue, so what you can click an agent can run.

```sh
./formmark run mcp                   # the MCP server on stdio (mcp alone works too)
./formmark run mcp --check           # one line: the version and how many tools it offers
./formmark cli help                  # the command line over the same catalogue
./formmark cli batch steps.json      # many commands as one undo step
./formmark agents install [--dry-run]   # register the server with Claude Code, Codex, Cursor, Antigravity, Grok Build and OpenCode
./formmark agents remove [--dry-run]    # take it back out, keeping a .bak of every file changed
./formmark claude | codex | cursor | antigravity | grok   # start that program here with FormMark attached
./formmark agents sync | check       # write or check agents/manifest.json, the command reference and the mirrors
```

A checkout already names the server for Claude Code ([`.mcp.json`](.mcp.json)), Cursor ([`.cursor/mcp.json`](.cursor/mcp.json)), Codex ([`.codex/config.toml`](.codex/config.toml)) and Antigravity ([`.agents/mcp_config.json`](.agents/mcp_config.json)); Grok Build reads the same `.mcp.json` as Claude Code, and `agents install opencode` adds it to OpenCode's own config. Four skill packs live in [`skills/`](skills): `formmark-harness`, for changing this code; `formmark-driving`, for using the running app, whose `references/command-catalogue.md` lists every tool and command and is written by `agents sync`; and `formmark-type-design` and `formmark-icon-design`, the design judgement for fonts and icon sets.

Agents batch up to 500 commands into one undo step, read the project compactly, look at glyphs as SVG, PNG or a proof page, and start from three prompts (make an icon set, space a font, build a release). Anything that writes files asks you every time with every argument shown, and the window follows an agent to the glyph it changes while you are not working in it. The agent dock runs a terminal, Chat for Claude Code and a tab for each of Claude Code, Codex, OpenCode, Grok Build, Cursor and Antigravity beside your work, each tab connected to this engine with a token of its own, an Ollama tab for a local model, and the Assistant; a missing program gets an Install button. See [`AGENTS.md`](AGENTS.md) and [MCP tools](.docs/wiki/MCP-Tools.md).

## Providers and the Assistant

Preferences, Providers holds a language model provider: OpenCode (at `https://opencode.ai/inference/openai/v1`, the endpoint chosen per model), OpenCode Go, Anthropic, OpenAI, xAI, Google, OpenRouter, Ollama and LM Studio are ready, and your own is any OpenAI-compatible address with a key and a model typed or picked from its list. Keys go to the system keychain; where there is none, to a file encrypted with AES-GCM and readable only by you, its key kept apart from it (on Android, held by the Android Keystore). A key is sent only to its own provider's address.

The Assistant is a tab of the agent dock, off until you turn it on there. You ask it in words and it runs FormMark's own commands on the open project with the provider you chose, where you see each change and can undo it; saving, building, exporting and opening or closing a project stay yours.

## Menus and the titlebar

One command list feeds the menus, the shortcuts, Search Commands and the Assistant. On Linux and Windows FormMark draws its own titlebar with the menus in it, minimise, maximise and close at the right, and resize edges on every side; on Linux, Preferences, General can use the desktop's titlebar instead, with the menus in a row of their own under it. On macOS the menus are only in the menu bar at the top of the screen.

## Android

FormMark for Android (Android 14 and newer, arm64) is the same window and engine in an Android app: the engine runs inside the app on 127.0.0.1 and a WebView shows the window, with the desktop layout on a wide window with a mouse and a touch-sized one on tablets and phones, the whole menu row scrolling sideways when it does not fit. Projects, builds and every export are saved through Android's own save sheet or folder picker, with no storage permission; a project is one `.fmark` file that FormMark on a computer opens too. Projects, fonts and SVG icons open from other apps (Share or Open with). The dock has the Assistant, Claude Code, Codex, OpenCode and Grok Build started in Termux when Termux has them, and Ollama by its address.

Some of FormMark's engine is compiled code that is not built for Android yet: removing overlaps, path booleans, offset and turning strokes into outlines (so stroked SVGs and stroked library icons stay out), PostScript hinting and `.glyphs` import say so in the app, and font builds keep overlaps. TrueType hinting works when the APK carries ttfautohint from formai-binaries. Build it with `setup/build_android`; [`android/README.md`](android/README.md) has the details.

## Under the hood

- **Window:** vanilla TypeScript and Vite, no framework; colours, spacing and layers from one tokens file; 26 themes with FORM-DARK by default, an accent colour, and an interface size from 50% to 200%.
- **Engine:** Python and FastAPI, bound to 127.0.0.1; every route that changes something needs the window's key. Fonts are built with ufo2ft and fontTools and shaped with HarfBuzz.
- **Desktop:** a Tauri 2 shell that starts the frozen engine beside the window and ends it with the window. The Linux AppImage adds itself to the applications menu, which you can turn off in Preferences.
- **Commands:** a registry in `backend/app/cmd/`; a command is a module that registers itself. 285 commands and 292 MCP tools.

## What FormMark sends over the network

Nothing on its own. It has no account, no telemetry and no update check, and the engine listens on 127.0.0.1 only. The one exception is TrueType hinting: ttfautohint is downloaded only when you build with it and ask for the download, and every file is checked against a fingerprint FormMark carries before it is used. When an agent program is missing, the dock shows its maker's install line and runs it in a visible tab only when you press Install. The Assistant, off until you turn it on, sends what you ask it, the names of FormMark's commands and their results to the provider you chose, and nowhere else.

<!-- formbench:start -->
## FormBench

<p>
  <a href="https://formai.tools/benchmarks/formmark/">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="https://formai.tools/benchmarks/formmark/score-dark.svg">
      <img src="https://formai.tools/benchmarks/formmark/score.svg" alt="FormMark's current FormBench scores: Parity and Beyond" width="720">
    </picture>
  </a>
</p>

How FormMark compares with what it replaces and with its open rivals, check by check: [formai.tools/benchmarks/formmark](https://formai.tools/benchmarks/formmark/). The picture always shows the newest scores.
<!-- formbench:end -->

## Download

| Platform | Download | Release |
|---|---|---|
| macOS | [Download FormMark for macOS](https://formai.tools/get/formmark/macos) | [FormMark releases on FormCompiler](https://github.com/nodemode-dev/formcompiler/releases?q=formmark-v&expanded=true) |
| Windows | [Download FormMark for Windows](https://formai.tools/get/formmark/windows) | [FormMark releases on FormCompiler](https://github.com/nodemode-dev/formcompiler/releases?q=formmark-v&expanded=true) |
| Linux | [Download FormMark for Linux](https://formai.tools/get/formmark/linux) | [FormMark releases on FormCompiler](https://github.com/nodemode-dev/formcompiler/releases?q=formmark-v&expanded=true) |

All FormMark builds are compiled and released from [FormCompiler](https://github.com/nodemode-dev/formcompiler) from [`apps/formmark.json`](apps/formmark.json), never by this repository; this repo holds the source.

## Run it from source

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

Ports are FormMark's own and no other Form app uses them; [docs/PORTS.md](docs/PORTS.md) records the check.

| Command | What it does |
| --- | --- |
| `./formmark build` | production build of the window into `frontend/dist` |
| `./formmark serve` | the built window served by the engine on 127.0.0.1:8440 |
| `./formmark freeze` | the engine frozen into `src-tauri/engine` |
| `./formmark install-desktop` | PyInstaller and a check of Rust and the Tauri toolchain |
| `./formmark desktop build --config <file>` | the desktop bundle, as formcompiler builds it |
| `./formmark clean [--all]` | remove build output (and the installs) |
| `./formmark version` | the version and commit |

The desktop app: `./formmark install-desktop`, then `./formmark desktop dev` to run it or `./build_app` to build and install it.

> [!IMPORTANT]
> **Status:** Live, in the version the badge above names. Built and released for macOS, Windows and Linux, and it runs from source on all three; the Android app is built by `setup/build_android`. See [`CHANGELOG.md`](CHANGELOG.md).

**Contributing:** read [CLAUDE.md](CLAUDE.md) before changing anything; its laws bind people and agents alike. [CONTRIBUTING.md](CONTRIBUTING.md) says what CI runs, [docs/](docs) how a new app is made from this one and how it is released.

## Repository

| Path | What it is |
|---|---|
| `backend/` | FastAPI engine: `app/main.py`, the command registry in `app/cmd/`, the project, drawing, library, font, kerning, build and export services, tests |
| `frontend/` | Vanilla TypeScript and Vite window: the shell, the canvas, the library, the font views, the agent dock in `src/dock/` |
| `src-tauri/` | Tauri 2 desktop shell |
| `android/` | the Android app: FormPDF's Kotlin and Chaquopy shell around the same window and engine, built by `setup/build_android` |
| `setup/` | the launcher's install, boot, build, freeze, notice and agent scripts |
| `skills/` | the four skill packs, mirrored into `.claude/skills` and `.agents/skills` |
| `assets/` | the app icon, the demo projects and their browser page |
| `docs/` | architecture, ports, releasing, making a new app from this one, and README images |
| `apps/` | `formmark.json` and `products-row.json`, the formcompiler entry and FormPortal row |

Docs: [`CHANGELOG.md`](CHANGELOG.md) · Agents: [`CLAUDE.md`](CLAUDE.md), [`AGENTS.md`](AGENTS.md) · Notices: [`NOTICE.md`](NOTICE.md), [`THIRD-PARTY-NOTICES.txt`](THIRD-PARTY-NOTICES.txt)

<br>

---

## Maintainers

| Maintainer | Role |
|---|---|
| [@nodemode-ai](https://github.com/nodemode-ai) | Owner |
| [@gbarnai](https://github.com/gbarnai) | Co-owner |

## License

FormMark is licensed under the Apache License 2.0 ([`LICENSE`](LICENSE), SPDX `Apache-2.0`). Copyright 2026 NodeAgentc, Inc. Every dependency and every family source is listed in [NOTICE.md](NOTICE.md).

<sub>IconJar, Glyphs and FontLab are trademarks of their respective owners. FormMark is an independent project and is not affiliated with or endorsed by any of them; the names say what FormMark is used instead of.</sub>
