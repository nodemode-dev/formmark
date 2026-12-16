---
name: agent-dock
description: Explains working from a tab of FormMark's agent dock, where an agent program runs inside the window beside the person. Use when an agent was started from the dock, when its changes should appear in the open window, or when a tab's calls are refused.
---

# The agent dock

The agent dock is a panel of the FormMark window with a terminal tab and one tab per agent program the computer has. A program started there is already connected to this window's engine: FormMark gives the tab an MCP server named `formmark_tab` over HTTP at the engine's `/mcp` address, with a token made for that tab.

## What a tab is

- Live, not headless. Every change lands in the document the window shows, and the person sees it as it lands. There is nothing to register and nothing to start.
- The same tools as any other client: the six `formmark_*` tools and the `cmd_` tools. Start with `formmark_status`, then `formmark_get_doc`.
- Trusted as the person's own tab: a change runs without a question, unless the person has blocked agents, which refuses it and says so.
- The tab's token opens the MCP route and nothing else. Any other route of the engine refuses it; do not try other routes, report the refusal.
- The token ends when the tab closes; a new tab gets a new one.

## Working beside a person

1. Say what you are about to change before a step that deletes glyphs or replaces outlines; the person is looking at the same project.
2. One command per step while the person follows along, so each undo step is one of yours. `formmark_undo` takes back theirs and yours alike: undo only what you made.
3. When the person is editing in the window at the same time, read `formmark_get_doc` again before acting on an id.

## The programs

- Claude Code, Codex, OpenCode, Grok Build, Cursor and Antigravity get the `formmark_tab` server; an OpenCode tab reads it from a private config FormMark writes for that tab. An Ollama tab runs the model chosen in Preferences, Providers and has no MCP server.
- The Assistant tab is not an agent program: it is FormMark's own panel, off until the person turns it on in Preferences, Providers, and it calls the chosen language model provider with FormMark's commands as its tools. It never writes files, opens or closes projects.
- On Android there is no terminal and no desktop program: the dock has the Assistant and a Termux tab, which starts Claude Code, Codex, OpenCode or Grok Build inside Termux on the device when Termux has them. An agent there reaches FormMark through its MCP server like any outside agent.

## When something is missing

- A program that is not installed shows how to install it in its tab. FormMark does not install it; the person does.
- The terminal tab is a shell in the app's checkout when it runs from source, and in the home folder in the desktop app (`FORMMARK_TERMINAL_DIR` moves it). Commands typed there are the person's, not yours to run.
