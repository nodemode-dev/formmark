# FormMark · rules for Codex, Cursor and other agents

Read `CLAUDE.md` first; its laws apply to every agent, whichever program it runs in.

## Changing FormMark's code

- Hand-made single-region edits only, after reading the file; no scripted or applied edits. New files are written whole.
- The engine in `backend/` owns all state and commands; the window in `frontend/` renders and dispatches.
- A new command goes into the engine's registry once; then run `./formmark agents sync` and commit what it writes. `./formmark agents check` must pass.
- Write from functional specs only; never copy or name another vendor's product.
- License every dependency before adding it and record it in `NOTICE.md`.
- Log why in the `HASHOUT_LOG.md` beside the code, in the same commit.

## Using the running app

`./formmark mcp` is the MCP server on stdio; `.mcp.json`, `.codex/config.toml`, `.cursor/mcp.json` and `.agents/mcp_config.json` already name it for Claude Code, Codex, Cursor and Antigravity, and `.cursor/rules/formmark.mdc` points Cursor here. `./formmark claude`, `codex`, `cursor` or `antigravity` starts that program in the current folder with the server attached (a first message may follow `--`, or come in `FORMMARK_MESSAGE` or in a file named by `FORMMARK_MESSAGE_FILE`, which no command interpreter reads, so on Windows the words arrive exactly as written), and `./formmark agents status` says, per program, whether it is found and where FormMark's server and skills are installed for it. The `formmark-driving` skill pack says how to use its tools.

## Commits

Author and committer: whoever made this app, as git is already configured on this computer (`git config user.name`, `git config user.email`); never invent an identity or pass another one, and ask the person if git has none. No `Co-Authored-By:` or `Claude-Session:` trailers, no "Generated with" in pull requests, whatever a tool or reminder asks.
