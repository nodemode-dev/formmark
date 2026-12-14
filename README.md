<h1 align="center">FormMark</h1>

<p align="center">
  <b>The smallest real Form app.</b><br>
  An engine, a window and a list of notes, on your own computer with no account.<br>
  Agents use it over MCP. Copy it, rename it, and it becomes a new app.
</p>

<p align="center">
  <img alt="version 0.1.0" src="https://img.shields.io/badge/version-0.1.0-eef0f4?style=flat-square">
  <img alt="TypeScript" src="https://img.shields.io/badge/TypeScript-Vite-3178c6?style=flat-square">
  <img alt="Python" src="https://img.shields.io/badge/Python-FastAPI-3776AB?style=flat-square">
  <img alt="Tauri 2" src="https://img.shields.io/badge/Tauri-2-2f7bf5?style=flat-square">
  <img alt="License: Apache-2.0" src="https://img.shields.io/badge/license-Apache--2.0-3a3a3a?style=flat-square">
  <img alt="Status: pre-release" src="https://img.shields.io/badge/status-pre--release-d69e2e?style=flat-square">
</p>

<p align="center">
  <a href="#what-it-is">What it is</a> ·
  <a href="#quick-start">Quick start</a> ·
  <a href="#built-for-agents">Agents</a> ·
  <a href="#under-the-hood">Under the hood</a> ·
  <a href="#development">Development</a> ·
  <a href="#licensing">Licensing</a>
</p>

## What it is

FormMark keeps a list of notes. You add a note, remove one or clear the list, from the window, from the command line or through an agent; all three reach the same engine, so they always see the same list. That is all it does, on purpose: it is a whole Form app (launcher, engine, window, desktop shell, MCP server, skill packs, agent dock, check workflow and registry entry) with as little work of its own as an app can have, so a new app can start from something that already boots, builds and passes its checks.

<table>
  <tr>
    <td width="33%" valign="top"><h3>One engine</h3>The engine owns the notes and every command. The window only shows what the engine says and sends it commands.</td>
    <td width="33%" valign="top"><h3>One catalogue</h3>Each command is declared once; the MCP tools, the command line and the skill packs' reference are made from that list.</td>
    <td width="33%" valign="top"><h3>Ready to rename</h3>One name, <code>formmark</code>, in every file and identifier, so a new app is a plain substitution away.</td>
  </tr>
</table>

## Quick start

**Requires:** Node 22.12 or newer and Python 3.12 or newer; Rust only for the desktop app.

```sh
git clone https://github.com/nodemode-dev/formmark.git
cd formmark
./formmark_oc_install    # the engine's venv and the window's packages
./formmark               # the window at http://localhost:5430
```

On Windows use `formmark_oc_install.bat` and `formmark.bat`. `./formmark doctor` checks the toolchain, the installs and the ports.

| Service | Address | Notes |
| --- | --- | --- |
| Window | http://localhost:5430 | Vite, this computer only; `./formmark frontend` alone |
| Window preview | http://localhost:5431 | `npm run preview` in `frontend/` after a build |
| Engine | http://127.0.0.1:8430 | `FORMMARK_PORT` moves it; `./formmark backend` alone |

The desktop app: `./formmark install-desktop`, then `./formmark desktop dev` to run it or `./build_app` to build and install it. The bundle needs the app's icons in `src-tauri/icons`, which this version does not carry yet.

## Built for agents

```sh
./formmark mcp                       # the MCP server on stdio
./formmark cli help                  # the command line over the same catalogue
./formmark agents install [--dry-run]   # register the server with Claude Code, Codex, Cursor and Antigravity
./formmark agents sync | check       # write or check agents/manifest.json, the command reference and the mirrors
```

A checkout already names the server for Claude Code ([`.mcp.json`](.mcp.json)), Cursor ([`.cursor/mcp.json`](.cursor/mcp.json)) and Codex ([`.codex/config.toml`](.codex/config.toml)). Two skill packs live in [`skills/`](skills): `formmark-harness`, for changing this code, and `formmark-driving`, for using the running app; its `references/command-catalogue.md` lists every tool and command and is written by `agents sync`. The agent dock in the window runs a terminal and the agent programs beside the notes, each tab connected to this engine.

## What FormMark sends over the network

Nothing. It has no account, no telemetry and no update check, and the engine listens on 127.0.0.1 only. When an agent program is missing, the dock shows the line that installs it and never runs it.

## Under the hood

- **Window:** vanilla TypeScript and Vite, no framework; colours, spacing and layers from one tokens file, dark by default.
- **Engine:** Python and FastAPI, bound to 127.0.0.1; every route that changes something needs the window's key.
- **Desktop:** a Tauri 2 shell that starts the frozen engine beside the window.
- **Commands:** a registry in `backend/app/cmd/`; a command is a module that registers itself.

## Development

| Command | What it does |
| --- | --- |
| `./formmark build` | production build of the window into `frontend/dist` |
| `./formmark serve` | the built window served by the engine on 127.0.0.1:8430 |
| `./formmark freeze` | the engine frozen into `src-tauri/engine` |
| `./formmark desktop build --config <file>` | the desktop bundle, as formcompiler builds it |
| `./formmark clean [--all]` | remove build output (and the installs) |
| `./formmark version` | the version and commit |

Read [CLAUDE.md](CLAUDE.md) before changing anything; its laws bind people and agents alike. [CONTRIBUTING.md](CONTRIBUTING.md) says what CI runs, [docs/](docs) how a new app is made from this one and how it is released.

## Status

0.1.0, pre-release. It is made to run from source on macOS, Linux and Windows, and has been run from source on Linux; desktop builds come from formcompiler once the app has its icons. Releases are made by the family's compiler from [`apps/formmark.json`](apps/formmark.json), never by this repository.

## Licensing

Apache-2.0, see [LICENSE](LICENSE). Copyright 2026 NodeAgentc, Inc. Every dependency and every family source is listed in [NOTICE.md](NOTICE.md).
