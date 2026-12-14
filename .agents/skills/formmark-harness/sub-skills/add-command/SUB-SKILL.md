---
name: add-command
description: Adds or changes a command in FormMark's one catalogue, so the window, the command line, the MCP server and the skill references all gain it at once. Use when adding a command, changing its parameters or title, or marking it read-only.
---

# Add a command

Load `sub-skills/laws-and-logs/SUB-SKILL.md` first. A command is the only way anything changes the document: the window, `./formmark cli`, the MCP server and the agent dock all reach the engine through the same catalogue, so a command added here appears everywhere at once. Adding one is one change in one place, followed by `./formmark agents sync`.

## Where commands live

- `backend/app/cmd/registry.py`: the `@command` decorator, `Param`, `CommandError`, and the catalogue every surface reads. Do not edit it to add a command.
- `backend/app/cmd/commands/`: one module per area. `registry.load_modules()` imports every module in this package, so a new module needs no list edited anywhere. `project.py` holds the `project.*` commands, `glyph.py` the `glyph.*` ones and `font.py` `font.set_info`.
- `backend/app/cmd/runner.py`: runs a command by name. A command that changes something runs inside `doc.change(title, ...)`, which keeps the before of every path the command touched, makes one undo step of what changed, bumps the revision and tells the window which paths changed; if the command raises, every touched path is put back. A read-only command runs under the project's lock and changes nothing. A `session=True` command (new, open, save, close) replaces or saves the whole project and is not an undo step.

## Steps

1. Pick an id in the form `area.verb` (`glyph.add`), a title in title case (`Add Glyph`) and one sentence that says what it does. Every command needs all three (clause 5.2 of the Form App Contract).
2. Write the function in the area's module, or a new module under `backend/app/cmd/commands/`:

   ```python
   @command(
       "glyph.set_note",
       "Set Glyph Note",
       "Give a glyph a note, in every master.",
       params=(Param("name", "string", "The glyph's name.", True, 63), Param("text", "string", "The note.", True, 2000)),
   )
   def set_note(doc, name: str, text: str) -> dict:
       for i in range(len(doc.data["masters"])):
           glyph = copy.deepcopy(doc.data["masters"][i]["glyphs"][name])
           glyph["note"] = text
           doc.set(("masters", i, "glyphs", name), glyph)
       return {"name": name}
   ```

   The function takes the document and the parameters by name and returns a small dict. It refuses bad input with `CommandError("A plain sentence.")`, which every surface shows as it is. Parameter types are `string`, `integer`, `number` and `boolean`; give strings a maximum length. Pass `read_only=True` for a command that only reads; the window's palette shows what it returns. Pass `window_only=True` for a command only the person may start from the window (one that fetches from the network or asks for a file, say): the command line and every agent are refused it at once, before any question is asked, with a sentence that says to ask the person to run it there.
3. Change the project only with `doc.set(path, value)` and `doc.delete(path)`, replacing a glyph or a field as a whole copy; never change `doc.data` in place, which the journal would not see, and never write files, start processes or keep state of your own there. Anything the window must show comes from the document, never from the command's return value alone.
   A command that writes files (a build, an export, an install, a save) adds its id or prefix to `DISK` in `backend/app/automation/forms.py`, so every agent asks the person first with every argument shown, even from a dock tab, and the tool says so. Its example arguments come from `SAMPLES` there or from a "like X" in a parameter's sentence; give a new required string parameter one of the two.
4. Run `./formmark agents sync`. It rewrites `agents/manifest.json` and the generated tool reference in the formmark-driving pack, and mirrors the skills. The MCP server gains one tool for the command; read its name from `tools/list`, never guess it.
5. Verify: the selfcheck (its `commands` count goes up by one), `./formmark cli commands [id]` to see the entry, `./formmark cli run [id] key=value --settings-dir ''` once on a throwaway folder, `./formmark agents sync --check`, then `scripts/mcp_smoke.py`. Log the decision in `backend/HASHOUT_LOG.md` in the same commit.

## Changing a command

An id is permanent once released: agents and saved scripts call it. Add a parameter as optional, never retype or remove one; give a replacement command a new id and keep the old one until the owner says otherwise. Run `agents sync` after any change to a title, a sentence or a parameter.
