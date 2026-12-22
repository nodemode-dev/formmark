---
name: connect-and-status
description: Connects an agent program to FormMark's MCP server, makes the first calls and explains when a change waits for the person. Use when registering the formmark server, when a call is refused or waits, and to read status, the command list and the document.
---

# Connect and status

## Registering the server

The server is `[checkout]/formmark run mcp` on stdio (`formmark.bat run mcp` on Windows, `formmark-engine run mcp` in an installed app; `mcp` alone works too). `run mcp --check` prints one line with the version and the number of tools, then leaves. The checkout already carries the registration for agent programs started inside it: `.mcp.json`, `.codex/config.toml` and `.cursor/mcp.json` name the server `formmark`. To register it for an agent program everywhere, the person runs `./formmark agents install` (with `--dry-run` first to see what would change); it writes the same entry into each program's own settings.

`./formmark mcp` is a bridge to the running engine when one answers on this computer, so the window shows every change; when none answers it works alone on the same data folder (headless). `--connect HOST:PORT` (or `auto`) insists on a running engine and never falls back; `--headless` never looks for one; `--settings-dir ''` gives a throwaway data folder for a trial. A program started from a tab of the window's agent dock is already connected over HTTP; see `sub-skills/agent-dock/SUB-SKILL.md`.

## The first calls

1. `formmark_status`: `app`, `version`, `revision`, `project` (the open project's name, or null), `glyphs` (the count), `unsaved`, `commands`, `data_folder`, `engine` (`running` when the window's engine answers, `headless` when this server works alone), and `outside_agents`, the person's standing choice: `ask`, `allowed` or `blocked`.
2. `formmark_list_commands`: every command with its name, title, summary, parameters, read-only flag and its `cmd_` tool. This is the catalogue the window's palette shows.
3. `formmark_get_doc`: the project summary with `open`, `kind`, `name`, `dirty`, the masters and every glyph, and `revision`. The revision rises by one with every change, undo and redo included, whoever made it.

## When a change waits

Reading never waits. A change (any command that is not read-only, undo and redo) from an outside agent is gated by the person:

| `outside_agents` | `engine` | What happens to a change |
| --- | --- | --- |
| `ask` | `running` | The window asks the person; the call waits up to two minutes for the answer. |
| `allowed`, or this program allowed before | either | It runs at once. |
| `blocked` | either | Refused: nothing was changed. |
| `ask` | `headless` | Refused: the app is not open, so nobody can allow it. Ask the person to start FormMark, then try again. |

A refusal says which of these it was. When the person declines, do not send the same change again another way; say what you wanted to do and let them choose.

Commands that write files (builds, icon exports, installs, saves, library exports) ask the person every time with every argument shown, from outside agents and from dock tabs alike, even when they would otherwise run at once. `formmark_list_commands` marks them with `writes_files`.

## Results and errors

- A command's result is `{ok, command, result, revision}`; undo and redo answer `{revision, labels, label}` with the titles of the steps taken back or put back.
- A bad call is refused with one plain sentence in `error` and the change to make in `fix`: a missing or mistyped parameter, a glyph that does not exist, a Unicode value another glyph holds, no project open, an unknown tool. Fix the call; do not repeat it unchanged.
- A batch answers `{ok, steps, results, revision}`; a failed batch names the step that failed and changes nothing.
- A tool the server does not list does not exist. Use `formmark_execute` with a name from `formmark_list_commands`, never a guessed tool name.
