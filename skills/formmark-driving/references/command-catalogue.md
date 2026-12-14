# FormMark command catalogue

Written by `./formmark agents sync` from the engine's command catalogue; never edit it by hand. `./formmark agents check` fails when it differs from the catalogue.

## Contents

- MCP tools: the 9 tools an agent sees, each with whether it only reads.
- Commands: the 3 catalogue commands with their titles, parameters and summaries, in name order.

## MCP tools

| Tool | Reads only | What it does |
| --- | --- | --- |
| `formmark_execute` | no | Run any command by name with a JSON object of its parameters, for example {command: 'note.add', params: {text: 'Buy milk'}}. formmark_list_commands gives the names and parameters. Returns {ok, command, result, revision}. Prefer the command's own cmd_* tool, whose hints say what it changes. |
| `formmark_get_doc` | yes | Read the document: {notes: [{id, text}], revision}. The revision rises by one with every change, undo and redo included. |
| `formmark_list_commands` | yes | List the command catalogue: each command's name, title, one-sentence summary, typed parameters, whether it only reads, and the cmd_* tool that runs it. An optional filter keeps the commands whose name, title or summary contains the word. |
| `formmark_redo` | no | Redo changes that formmark_undo took back, one step each. A new change after an undo empties what can be redone. Returns {revision, labels, label}. |
| `formmark_status` | yes | Read what this FormMark is: its version, the document's revision and note count, how many commands there are, its data folder, whether the window's engine is running, and the person's standing choice for outside agents (ask, allowed or blocked). Call it first. |
| `formmark_undo` | no | Undo the last changes, one step per command. Returns {revision, labels, label}: the new revision and the titles of the commands taken back, newest first. Nothing to undo answers an empty labels list. |
| `cmd_note_add` | no | Add a note with the given text to the end of the list. Changes the notes; one undo step. An outside agent waits for the person to allow it in the window. |
| `cmd_note_clear` | no | Remove every note from the list. Changes the notes; one undo step. An outside agent waits for the person to allow it in the window. |
| `cmd_note_remove` | no | Remove the note with the given id from the list. Changes the notes; one undo step. An outside agent waits for the person to allow it in the window. |

## Commands

| Command | Title | Reads only | Parameters | What it does |
| --- | --- | --- | --- | --- |
| `note.add` | Add Note | no | `text` (string) | Add a note with the given text to the end of the list. |
| `note.clear` | Clear Notes | no | none | Remove every note from the list. |
| `note.remove` | Remove Note | no | `id` (string) | Remove the note with the given id from the list. |
