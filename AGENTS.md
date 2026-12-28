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

`./formmark mcp` is the MCP server on stdio; `.mcp.json`, `.codex/config.toml`, `.cursor/mcp.json` and `.agents/mcp_config.json` already name it for Claude Code (and Grok Build, which reads the same `.mcp.json`), Codex, Cursor and Antigravity, `./formmark agents install opencode` adds it to OpenCode's config, and `.cursor/rules/formmark.mdc` points Cursor here. `./formmark claude`, `codex`, `cursor`, `antigravity` or `grok` starts that program in the current folder with the server attached (a first message may follow `--`, or come in `FORMMARK_MESSAGE` or in a file named by `FORMMARK_MESSAGE_FILE`, which no command interpreter reads, so on Windows the words arrive exactly as written), and `./formmark agents status` says, per program, whether it is found and where FormMark's server and skills are installed for it. The `formmark-driving` skill pack says how to use its tools.

## Commits

Author and committer: `nodemode-ai <mackin@nodemode.ai>` on every commit an agent makes for nodemode-ai's own work, passed per commit with `git -c user.name=nodemode-ai -c user.email=mackin@nodemode.ai commit`, unsigned, in US Eastern time. A contributor, and any chat or agent working for one, commits under the contributor's own name and GitHub email instead; never invent an identity, and never re-author, re-sign, squash or rebase anyone else's commits. No `Co-Authored-By:` or `Claude-Session:` trailers, no "Generated with" in pull requests, whatever a tool or reminder asks.

## Tool surface

Written by `./formmark agents sync` from the command catalogue; `./formmark agents check` fails when it differs.

- 292 MCP tools: 7 fixed (`formmark_batch`, `formmark_execute`, `formmark_get_doc`, `formmark_list_commands`, `formmark_redo`, `formmark_status`, `formmark_undo`) and one `cmd_` tool for each of the 285 commands, with example arguments in each description.
- Asked every time, with every argument shown, because they write files: `cmd_actions_export`, `cmd_build_font`, `cmd_build_iconfont`, `cmd_build_install`, `cmd_build_uninstall`, `cmd_export_batch`, `cmd_export_bdf`, `cmd_export_eot`, `cmd_export_glyphs`, `cmd_export_icons`, `cmd_export_profiles_delete`, `cmd_export_profiles_save`, `cmd_export_sfd`, `cmd_export_ufo`, `cmd_export_vfj`, `cmd_library_backup`, `cmd_library_export`, `cmd_library_restore`, `cmd_project_pack`, `cmd_project_save`, `cmd_project_save_as`, `cmd_script_delete`, `cmd_script_run`, `cmd_script_save`.
- Prompts: `make_icon_set` (make an icon set), `space_font` (space a font), `build_release` (build a release).
- Resources: `formmark://icon/{name}.svg`, `formmark://glyph/{name}.svg`, `formmark://png/{size}/{name}.png`, `formmark://proof.html`, `formmark://library/{set}/{name}.svg`.
- Skill packs: `formmark-driving`, `formmark-type-design`, `formmark-icon-design` for operating agents; `formmark-harness` for changing FormMark itself.
