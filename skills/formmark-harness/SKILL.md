---
name: formmark-harness
description: "Use when asked to install, boot, verify, debug or extend the FormMark repository (the formmark launcher, formmark_engine.py, the project engine). Works on the checkout itself as a developer agent: the ./formmark dispatcher and setup scripts, ports 5440, 5441 and 8440, the engine selfcheck, the health probe and MCP smoke scripts, the CLAUDE.md laws (hand-made single-region edits, zero DOM flash, tokens only, no emoji, HASHOUT logs, one commit identity), and the three places a feature is added: a command, a router and a pane; also the Android build, the language model providers and their keys, the Assistant, the agent dock's programs and the titlebar and menus. Not for drawing glyphs or editing projects in a running FormMark through MCP; that is the formmark-driving skill."
license: Apache-2.0
metadata:
  product: FormMark
  pack-version: "0.2.0"
  audience: developer agent
---

# FormMark harness

FormMark is the Form family's icon and font studio: a vanilla TypeScript and Vite window in `frontend/`, a Python and FastAPI engine in `backend/` that owns the document, its command catalogue, undo and redo, and a Tauri 2 shell in `src-tauri/`. The document is the open project (`backend/app/doc/`: the model, the undo journal of touched paths, the `.fmark` format and the importers); `CLAUDE.md` names FormMark's own decisions (icons are glyphs, `.fmark` projects, geometry in the engine). This pack is the operating manual for an agent that works on the checkout: the order of operations, the checks that prove a change, and the rules every change keeps.

The pack never repeats what the code can tell you. Command names come from the catalogue (`backend/app/cmd/commands/`), routes from `backend/app/routers/`, tool names from the MCP server. When this pack and the tree disagree, the tree wins and the pack needs a fix.

## Route first, then load one sub-skill

| The task is about | Load |
| --- | --- |
| A fresh clone, installing, booting, ports, environment variables, the data folder, the window key | `sub-skills/install-and-boot/SUB-SKILL.md` |
| Proving a change: doctor, selfcheck, typecheck, health probe, MCP smoke, agents sync check, the contract check | `sub-skills/verify/SUB-SKILL.md` |
| Before editing anything: the laws, hand-made edits, HASHOUT logs, version sites, commits, licences, clean room | `sub-skills/laws-and-logs/SUB-SKILL.md` |
| Adding or changing a command of the catalogue, and the MCP tool and references made from it | `sub-skills/add-command/SUB-SKILL.md` |
| Adding an engine route under `/api`, its guard and where it is mounted | `sub-skills/add-router/SUB-SKILL.md` |
| Adding a pane or another part of the window without a flash | `sub-skills/add-pane/SUB-SKILL.md` |
| FormMark for Android, the language model providers and their keys, the Assistant, the agent dock's programs, the titlebar and menus | `sub-skills/android-providers-menus/SUB-SKILL.md` |

For any task that edits files, load `laws-and-logs` as well as the specialist. It is short and its rules are not negotiable.

## The first five minutes in a checkout

Run these from the repository root, in this order, and stop at the first failure.

1. `./formmark doctor` prints ok, warn or FAIL for Node 22, npm, Python 3.12, the engine venv, Rust, and ports 5440 and 8440. Exit 0 means no FAIL line.
2. `./formmark version` prints the version from `frontend/src/version.ts`.
3. `backend/venv/bin/python backend/formmark_engine.py --selfcheck` prints one JSON object and exits 0 when the engine imports and its routers mount. On Windows the interpreter is `backend\venv\Scripts\python.exe`.
4. `./formmark` boots the engine on 127.0.0.1:8440 and the window on localhost:5440. `python3 skills/formmark-harness/scripts/health_probe.py --wait 30` confirms the engine answers `GET /api/health`.
5. `python3 skills/formmark-harness/scripts/mcp_smoke.py --root .` starts the MCP server on stdio, adds a note, undoes it and exits 0.

## Hard stops

These come from `CLAUDE.md` and the owner checks them on every change. `sub-skills/laws-and-logs/SUB-SKILL.md` gives the reasons.

- SEDO: edit tracked files only with hand-made single-region edits made with the editing tool. Never `sed -i`, `awk`, `patch`, `git apply`, codemods or edit scripts on tracked files. New files are written whole.
- Zero DOM flash: every container exists in its final layout before the first paint; script patches nodes in place.
- Colours, spacing and every `z-index` come from the tokens in `frontend/src/styles/tokens.css`; icons are inline `currentColor` SVG from `frontend/src/ui/icons.ts`.
- No emoji anywhere and no em dash (U+2014) in markdown. Near-zero comments; reasons go into the `HASHOUT_LOG.md` beside the code.
- The engine owns all state; the window renders and dispatches. Every write route needs the window key.
- No new dependency without a `NOTICE.md` row first. GPL and AGPL never enter a distributed build.
- Commits of nodemode-ai's own work carry the one identity `CLAUDE.md` names; working for a contributor, commit under the contributor's own name and GitHub email, and never re-author, re-sign, squash or rebase anyone else's commits. No `Co-Authored-By` or other attribution line.
- Write no tests unless the owner asks; verification is the checks in `sub-skills/verify/SUB-SKILL.md`.

## Scripts in this pack

Run them, do not read them into context. Both use the Python standard library only.

| Script | Purpose |
| --- | --- |
| `scripts/health_probe.py` | Polls the engine and window ports; exit 0 when `/api/health` answers, 1 with a hint when it does not. |
| `scripts/mcp_smoke.py` | Starts `./formmark mcp`, lists the tools, adds a note, undoes it and checks the document; exit 0 on success, 1 when a step fails, 2 when the launcher is not found. |

## Reference

`references/ports-and-env.md` holds the port table, every `FORMMARK_*` variable with who reads it, and what the engine keeps in its data folder. Load it when you need an exact variable or path.
