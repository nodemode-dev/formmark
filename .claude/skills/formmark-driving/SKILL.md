---
name: formmark-driving
description: "Operates a running FormMark through its MCP server (./formmark mcp, or the engine's /mcp route from a dock tab) to read, add, remove and clear notes, undo and redo, and run any command of the catalogue by name. Use when asked to add a note, list or tidy the notes, run a FormMark command, register the formmark MCP server with an agent program, or work from a tab of FormMark's agent dock. Covers the first call (formmark_status), the six fixed tools and the cmd_ tool made for each command, the person's approval of changes, results and refusals. Not for changing FormMark's source code, installing or building it (formmark-harness)."
license: Apache-2.0
metadata:
  product: FormMark
  pack-version: "0.1.0"
  audience: operating agent
---

# Driving FormMark

FormMark keeps one document, a list of notes, in its engine. The window, the command line and every agent change it through the same command catalogue, so what an agent does through MCP the person sees in the window at once, and either can undo it. This pack gives the order of operations and the traps; tool names and arguments come from the live server.

## Route first

| Task | Load |
| --- | --- |
| Registering the server, the first call, the person's approval, results and refusals | `sub-skills/connect-and-status/SUB-SKILL.md` |
| Adding, removing and clearing notes, running a command by name, undo and redo | `sub-skills/notes-and-commands/SUB-SKILL.md` |
| Working from a tab of the agent dock, beside a person in the open window | `sub-skills/agent-dock/SUB-SKILL.md` |

## Core loop

0. `formmark_status` first: the version, the document's revision and note count, whether the window's engine is running, and the person's standing choice for outside agents (ask, allowed or blocked). Plan only what it allows.
1. Discover: `formmark_list_commands` (with an optional `filter`), or `scripts/list_tools.py` for every tool with its arguments. Never invent a tool or an argument; `references/command-catalogue.md` is the catalogue as `agents sync` last wrote it, and the live list wins.
2. Read: `formmark_get_doc` gives `{notes: [{id, text}], revision}`.
3. Act with the command's own tool (`cmd_note_add`, `cmd_note_remove`, `cmd_note_clear`: the id with `.` and `-` turned into `_`), or with `formmark_execute` and `{command, params}` for any command.
4. Check every result: a refusal comes back as an error with one sentence. Read it before the next step; a declined change is not retried.
5. Verify by reading the document again; take back a mistake with `formmark_undo`.

## The tools

| Tool | What it does |
| --- | --- |
| `formmark_status` | What this FormMark is and the state it is in. Read only; call it first. |
| `formmark_list_commands` | The command catalogue: name, title, summary, typed parameters, read-only flag and the `cmd_` tool. Read only. |
| `formmark_get_doc` | The notes and the revision. Read only. |
| `formmark_execute` | Runs any command by name: `{command: "note.add", params: {text: "..."}}`. |
| `formmark_undo`, `formmark_redo` | Take back or put back changes, one step per command; optional `steps`. |
| `cmd_note_add`, `cmd_note_remove`, `cmd_note_clear` | One tool per command, its parameters as the schema: `{text}`, `{id}`, nothing. |

## Traps

- A change from outside the window waits until the person allows it there. Reading never waits.
- Ids are the engine's (`n1`, `n2`): read them from `formmark_get_doc`, never count positions.
- `note.clear` removes every note in one step; say so before you send it. One `formmark_undo` brings them all back.
- Undo is shared: it takes back the person's last change as readily as yours.

## Scripts and reference

`scripts/list_tools.py` starts the server and prints each tool with a read or write tag and its arguments (exit 2 when the launcher is not found). `references/command-catalogue.md` is written from the catalogue by `./formmark agents sync`; never edit it by hand.
