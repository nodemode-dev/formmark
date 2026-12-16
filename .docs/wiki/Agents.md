# Agents

The agent dock in the window runs a terminal and the agent programs, each tab connected to FormMark's engine with its own key. `./formmark mcp` is the MCP server on stdio, `./formmark cli` the command line over the same catalogue, and `./formmark agents install` registers FormMark with the agent programs on this computer. Anything that changes your files waits for you to allow it.

The dock's programs are Claude Code, Codex, OpenCode, Grok Build, Cursor and Antigravity, each connected over MCP, and Ollama, which runs a local model. The Assistant tab is FormMark's own: turn it on in Preferences, Providers, choose a language model provider there (OpenCode, OpenCode Go, Anthropic, OpenAI, xAI, Google, OpenRouter, Ollama, LM Studio or your own OpenAI-compatible address) and ask it in words; it runs FormMark's commands on the open project and never writes files. On Android the dock has the Assistant and a Termux tab, which starts Claude Code, Codex, OpenCode or Grok Build inside Termux when Termux has them, and reaches Ollama by its address.

The two skill packs in `skills/` tell an agent how to change FormMark's code (`formmark-harness`) and how to use the running app (`formmark-driving`).

The driving pack has a chapter for each part of the app: connecting and the first call, projects and glyphs, paths and composites, icon sets, the icon library, font basics, kerning and features, variable fonts, build and export, and working from a tab of the agent dock. Every command in the catalogue is also an MCP tool named `cmd_` and the command with dots as underscores, such as `cmd_interp_check`, and its description ends with example arguments.

Two more packs carry design judgement rather than tool names: `formmark-type-design` (metrics, stems, overshoot, the control glyphs, components, spacing, kerning by groups, variable families, the release check) and `formmark-icon-design` (the grid and keylines, one stroke, corners, metaphors and names, drawing a set in batches, delivery). `./formmark agents install` copies all three operating packs; `./formmark agents remove` takes FormMark's server and packs back out of each program, leaving a `.bak` copy of every file it changes and any other server alone.

## What an agent can do

- **Batches.** `formmark_batch` runs up to 500 commands as one change: one undo step, one question to you listing each kind of change and the glyphs it touches. If a step fails, nothing changes and the error names the step. From the command line, `./formmark cli batch steps.json`.
- **Compact reads.** `agent.glyphs` answers one line per glyph (width, sidebearings, and the rounded path when asked); `agent.kerning` and `agent.metrics` do the same for kerning and metrics. `agent.window` says which glyph you have open and what is selected.
- **Looking.** Resources give any glyph as SVG (`formmark://glyph/NAME.svg`), a glyph or icon as PNG at 16 to 512 pixels (`formmark://png/SIZE/NAME.png`) and a proof page of the whole project (`formmark://proof.html`).
- **Prompts.** `make_icon_set`, `space_font` and `build_release` give an agent a tested plan for each job; `./formmark cli prompt` prints them.
- **Errors that help.** A failed call answers what went wrong and `fix`, the change to make: the tool that reads what was missing, or an example call.

## What you are asked

A change from an agent outside the window waits for you, unless you have allowed outside agents. Anything that writes files (a build, an icon export, installing a test font, saving, exporting or restoring the library) asks you every time, with every argument shown, from outside agents and from dock tabs alike, even when you have allowed agents; it never offers "always". With FormMark closed, nobody can answer, so those are refused.

## Following an agent

When an agent changes a glyph and you have not touched the window for a couple of seconds, the window shows it: the grid scrolls to the glyph and rings it briefly, or the canvas opens it. Answering an agent's question does not count as touching. View, Follow Agents turns this off.
