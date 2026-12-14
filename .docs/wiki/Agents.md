# Agents

The agent dock in the window runs a terminal and the agent programs, each tab connected to FormMark's engine with its own key. `./formmark mcp` is the MCP server on stdio, `./formmark cli` the command line over the same catalogue, and `./formmark agents install` registers FormMark with the agent programs on this computer. Anything that changes your files waits for you to allow it.

The two skill packs in `skills/` tell an agent how to change FormMark's code (`formmark-harness`) and how to use the running app (`formmark-driving`).
