---
name: install-and-boot
description: Installs, boots and diagnoses a FormMark checkout through the ./formmark dispatcher and setup scripts. Use for a fresh clone, install, doctor, boot, ports, environment variables, the data folder and the window key.
---

# Install and boot

## Prerequisites

`./formmark doctor` is the authority; its rules live in `setup/doctor` and `setup/lib.sh`. Today: Node 22.12 or newer with npm, Python 3.12 or newer, and for desktop builds Rust (`https://rustup.rs`) plus `libwebkit2gtk-4.1-dev` on Linux. When the README and the doctor disagree, follow the doctor.

## Install order

| Command | Effect |
| --- | --- |
| `chmod +x formmark formmark_oc_install build_app` | One time, on macOS and Linux, if the checkout lost the bits. |
| `./formmark install` | Same as `./formmark_oc_install`: the engine venv in `backend/venv` from `backend/requirements.txt`, then the window's packages with `npm ci`. Asks nothing; stops at the first error. |
| `./formmark install --lite` | Accepted for formcompiler's sake and installs the same: FormMark has no optional heavy part. |
| `./formmark install-desktop` | Installs PyInstaller into the engine venv and checks the Rust and Tauri toolchain. |

Windows uses the `.bat` twins: `formmark_oc_install.bat`, `formmark.bat`, `build_app.bat`.

## Boot

| Command | Starts |
| --- | --- |
| `./formmark` (also `boot`, `dev`) | The engine on 127.0.0.1:8430 and the window's Vite server on localhost:5430; Ctrl-C stops both. The engine reloads on a change under `backend/app` only with `FORMMARK_RELOAD=1`, since a reload drops what it holds and writes a new window key. |
| `./formmark backend` | The engine only; `./formmark backend --reload` watches `backend/app`. |
| `./formmark frontend` | The window only; it proxies `/api` to the engine's port. |
| `./formmark build` then `./formmark serve` | The window built into `frontend/dist`, served by the engine on 8430. |
| `./formmark desktop dev` | The Tauri shell with the frozen engine beside it (freezes once if there is none). |
| `./formmark mcp` | The MCP server on stdio (the formmark-driving pack). |
| `./formmark cli <command> [args]` | One catalogue command from the shell. |

After booting, `python3 skills/formmark-harness/scripts/health_probe.py --wait 30` waits for `GET /api/health`. A busy port stops the boot with a sentence. Move the engine with `FORMMARK_PORT` (the window's proxy follows it) instead of stopping a process you did not start; other agents may boot from the same tree.

## Data folder and the window key

The engine keeps its state in `FORMMARK_DATA_DIR`, else beside the app with `FORMMARK_PORTABLE=1`, else the platform's app data folder under `FormMark`. For a throwaway run set `FORMMARK_DATA_DIR` to a temporary folder; never point a trial at the owner's real data folder.

Every route that changes something needs the window key, sent as a header; only `/api/health` is open. The window gets the key from the engine once per engine run (the desktop shell over standard output; in a browser, the page opened from the address `./formmark` or `./formmark serve` prints, whose `#claim=` code the page sends to `POST /api/window/key`, which answers nobody else); it lives only in memory. An outside agent never holds it: the stdio bridge and `cli` send the key in `agent.token`, which only `/mcp` accepts. A probe that gets 401 or 403 on a write route is the guard working, not a bug. `references/ports-and-env.md` lists every variable and file.

## Common failures

- `engine venv missing, run ./formmark install`: the scripts source `backend/venv`; run the install.
- The doctor says Node is too old: install Node 22.12 or newer; do not lower the floor in `setup/lib.sh`.
- The window loads but every action fails: the engine is not on the port the proxy uses (`FORMMARK_PORT`).
- `desktop dev` or `desktop build` fails on Linux at WebKitGTK: install `libwebkit2gtk-4.1-dev`; the doctor names it.
