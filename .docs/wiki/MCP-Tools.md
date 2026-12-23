# MCP tools

FormMark's MCP server is `./formmark run mcp` on standard input and output, or the engine's `/mcp` route from a tab of the agent dock. It offers 275 tools, three prompts and five kinds of resource. The full list, with every parameter, is the command reference in the driving skill pack (`skills/formmark-driving/references/command-catalogue.md`), written by `./formmark agents sync` from the catalogue, so it is never out of date.

## The fixed tools

| Tool | What it does |
| --- | --- |
| `formmark_status` | What this FormMark is, the open project, unsaved changes, and your standing choice for outside agents. Call it first. |
| `formmark_list_commands` | Every command with its parameters, an example call and whether it writes files. |
| `formmark_get_doc` | The open project's summary and revision. |
| `formmark_execute` | Runs any command by name. |
| `formmark_batch` | Runs up to 500 commands as one change: one undo step and one question to you. |
| `formmark_undo`, `formmark_redo` | Take back or put back changes. |

## A tool for every command

Every command in the catalogue is also a tool named `cmd_` and the command with dots as underscores: `glyph.set_outline` is `cmd_glyph_set_outline`. Each tool's description says what it changes and ends with example arguments.

Reads that suit agents: `cmd_agent_glyphs` (one line per glyph), `cmd_agent_kerning`, `cmd_agent_metrics`, and `cmd_agent_window` for what you have open.

`cmd_script_run` runs a Python script on the project (see [[Scripting]]). It runs with your rights, so you are asked every time, with the script open in the Scripting page to read first.

## Prompts

`make_icon_set`, `space_font` and `build_release` give an agent a plan for each job, written against the real commands.

## Resources

| Address | What it is |
| --- | --- |
| formmark://glyph/NAME.svg | Any glyph as SVG |
| formmark://icon/NAME.svg | An icon of the open set as SVG, colour layers included |
| formmark://png/SIZE/NAME.png | A glyph or icon as PNG, 16 to 512 pixels |
| formmark://proof.html | A proof page of the whole project |
| formmark://library/SET/NAME.svg | A library icon as SVG |

## What you are asked

A change from an agent outside the window waits for you unless you allowed outside agents. Anything that writes files asks every time, with every argument shown, from any agent. See [[Agents-and-MCP]].
