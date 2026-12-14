---
name: add-command
description: Adds or changes a command in FormMark's one catalogue, so the window, the command line, the MCP server and the skill references all gain it at once. Use when adding a command, changing its parameters or title, or marking it read-only.
---

# Add a command

Load `sub-skills/laws-and-logs/SUB-SKILL.md` first. A command is the only way anything changes the document: the window, `./formmark cli`, the MCP server and the agent dock all reach the engine through the same catalogue, so a command added here appears everywhere at once. Adding one is one change in one place, followed by `./formmark agents sync`.

## Where commands live

- `backend/app/cmd/registry.py`: the `@command` decorator, `Param`, `CommandError`, and the catalogue every surface reads. Do not edit it to add a command.
- `backend/app/cmd/commands/`: one module per area. `registry.load_modules()` imports every module in this package, so a new module needs no list edited anywhere. `notes.py` holds `note.add`, `note.remove` and `note.clear`.
- `backend/app/cmd/runner.py`: runs a command by name. A command that changes something runs inside `doc.change(title, ...)`, which takes the undo snapshot, bumps the revision, saves and tells the window; if the command raises, the notes are put back. A read-only command runs under the document's lock and changes nothing.

## Steps

1. Pick an id in the form `area.verb` (`note.add`), a title in title case (`Add Note`) and one sentence that says what it does. Every command needs all three (clause 5.2 of the Form App Contract).
2. Write the function in the area's module, or a new module under `backend/app/cmd/commands/`:

   ```python
   @command(
       "note.rename",
       "Rename Note",
       "Give the note with the given id new text.",
       params=(Param("id", "string", "The id of the note.", True, 40), Param("text", "string", "The new text.", True, TEXT_MAX)),
   )
   def rename(doc, id: str, text: str) -> dict:
       ...
       return {"note": note}
   ```

   The function takes the document and the parameters by name and returns a small dict. It refuses bad input with `CommandError("A plain sentence.")`, which every surface shows as it is. Parameter types are `string`, `integer`, `number` and `boolean`; give strings a maximum length. Pass `read_only=True` for a command that only reads; the window's palette shows what it returns. Pass `window_only=True` for a command only the person may start from the window (one that fetches from the network or asks for a file, say): the command line and every agent are refused it at once, before any question is asked, with a sentence that says to ask the person to run it there.
3. Change only `doc.notes` (or the state your app adds to the document) inside the function; never write files, start processes or keep state of your own there. Anything the window must show comes from the document, never from the command's return value alone.
4. Run `./formmark agents sync`. It rewrites `agents/manifest.json` and the generated tool reference in the formmark-driving pack, and mirrors the skills. The MCP server gains one tool for the command; read its name from `tools/list`, never guess it.
5. Verify: the selfcheck (its `commands` count goes up by one), `./formmark cli commands <id>` to see the entry, `./formmark cli run <id> key=value --settings-dir ''` once on a throwaway folder, `./formmark agents sync --check`, then `scripts/mcp_smoke.py`. Log the decision in `backend/HASHOUT_LOG.md` in the same commit.

## Changing a command

An id is permanent once released: agents and saved scripts call it. Add a parameter as optional, never retype or remove one; give a replacement command a new id and keep the old one until the owner says otherwise. Run `agents sync` after any change to a title, a sentence or a parameter.
