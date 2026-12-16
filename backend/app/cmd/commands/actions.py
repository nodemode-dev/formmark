import json
import re

from app.cmd.registry import CommandError, Param, command
from app.doc import actions

SET = Param("set", "string", "A saved action set's name.", False, actions.NAME_MAX)
STEPS = Param("steps", "string", "Steps as JSON instead of a saved set: [{\"command\": \"path.remove_overlap\", \"params\": {}}, ...]; a step with \"off\": true is skipped.", False, 200000)
TARGET = Param("target", "string", "selected (the glyphs given in glyphs), current (the one glyph given), all, or selection (a saved selection of glyphs); selected when left out.", False, 10)
GLYPHS = Param("glyphs", "string", "For selected or current: glyph names separated by spaces or commas.", False, 400000)
SELECTION = Param("selection", "string", "For target selection: the saved selection's name.", False, 60)
MASTERS = Param("masters", "string", "current (the master given in master) or all; current when left out.", False, 10)
MASTER = Param("master", "string", "The current master's name; the first master when left out.", False, 63)
RUN_PARAMS = (SET, STEPS, TARGET, GLYPHS, SELECTION, MASTERS, MASTER)


@command("actions.list", "List Action Sets",
         "List the saved action sets, each a named, ordered list of steps taken from the command catalogue, kept in FormMark's data folder for every project, and say whether recording is on and what it has caught.",
         read_only=True, destructive=False, idempotent=True)
def list_sets(doc) -> dict:
    return {"sets": actions.load(), "recording": actions.recorder()}


@command("actions.commands", "Action Step Commands",
         "List the commands that can be steps of an action set, with the parameters a step keeps: the glyph, the glyph list and the master are filled in when the set runs.",
         read_only=True, destructive=False, idempotent=True)
def step_commands(doc) -> dict:
    return {"commands": actions.step_commands()}


@command("actions.save", "Save Action Set",
         "Save a named action set in FormMark's data folder: an ordered list of steps, each a command from the catalogue with its parameters, like remove overlap, correct direction, add extremes, round coordinates, set sidebearings, transform, slant, apply metrics keys, decompose, rename by pattern or the autohint setting. A set of the same name is replaced unless replace is false.",
         params=(Param("name", "string", "The set's name, like Clean outlines.", True, actions.NAME_MAX), Param("steps", "string", "The steps as JSON: [{\"command\": \"path.remove_overlap\", \"params\": {}}, {\"command\": \"glyph.set_metrics\", \"params\": {\"left\": 40, \"right\": 40}}].", True, 200000),
                 Param("note", "string", "A sentence about what the set is for.", False, actions.NOTE_MAX), Param("replace", "boolean", "false refuses to replace a set of the same name; true when left out.", False)),
         session=True, destructive=False, idempotent=True)
def save(doc, name: str, steps: str, note: str = "", replace: bool = True) -> dict:
    try:
        raw = json.loads(steps)
    except ValueError:
        raise CommandError("steps is not valid JSON.") from None
    return actions.save({"name": name, "steps": raw, "note": note}, replace)


@command("actions.delete", "Delete Action Set", "Delete a saved action set from FormMark's data folder.",
         params=(Param("name", "string", "The set's name.", True, actions.NAME_MAX),), session=True, destructive=True, idempotent=True)
def delete(doc, name: str) -> dict:
    return actions.delete(name)


@command("actions.rename", "Rename Action Set", "Give a saved action set a new name.",
         params=(Param("name", "string", "The set's name now.", True, actions.NAME_MAX), Param("new_name", "string", "The new name.", True, actions.NAME_MAX)),
         session=True, destructive=False, idempotent=True)
def rename(doc, name: str, new_name: str) -> dict:
    return actions.rename(name, new_name)


def _prepare(doc, set: str, steps: str, target: str, glyphs: str, selection: str) -> tuple:
    label, work = actions.steps_of(set, steps)
    return label, work, actions.targets(doc, target or "selected", glyphs, selection)


@command("actions.run", "Run Action Set",
         "Run a saved action set, or steps given as JSON, on the selected glyphs, the current glyph, every glyph or a saved selection, in the current master or every master, as one undo step. Glyph steps run for each glyph, list steps once with every glyph, font steps once; a step that cannot apply to a glyph is skipped and reported. Answers how many glyphs changed.",
         params=RUN_PARAMS, destructive=False, idempotent=False)
def run(doc, set: str = "", steps: str = "", target: str = "selected", glyphs: str = "", selection: str = "", masters: str = "current", master: str = "") -> dict:
    label, work, names = _prepare(doc, set, steps, target, glyphs, selection)
    result = actions.run_steps(doc, work, names, masters or "current", master)
    return {"set": label, "targets": len(names), **result, **actions.changes(doc, doc.pending())}


@command("actions.preview", "Preview Action Set",
         "Try a saved action set, or steps given as JSON, as actions.run would, and answer how many glyphs it would change and which steps would fail, without changing anything.",
         params=RUN_PARAMS, read_only=True, destructive=False, idempotent=True)
def preview(doc, set: str = "", steps: str = "", target: str = "selected", glyphs: str = "", selection: str = "", masters: str = "current", master: str = "") -> dict:
    label, work, names = _prepare(doc, set, steps, target, glyphs, selection)
    result, paths = doc.trial(lambda d: actions.run_steps(d, work, names, masters or "current", master))
    return {"set": label, "targets": len(names), "steps": result["steps"], "errors": result["errors"], **actions.changes(doc, paths)}


@command("actions.record", "Record Action",
         "Start or stop recording: while it is on, every command run from the FormMark window that can be a step is caught, without the glyph, glyph list, master or node choices, so the recording can be saved as an action set with actions.save.",
         params=(Param("on", "boolean", "true starts recording (clearing the last recording), false stops it.", True), Param("clear", "boolean", "true empties what has been recorded.", False)),
         session=True, destructive=False, idempotent=True)
def record(doc, on: bool, clear: bool = False) -> dict:
    return actions.record(on, clear)


@command("actions.export", "Export Action Sets",
         "Write saved action sets to a JSON file that another FormMark can import: the named ones, or all of them.",
         params=(Param("path", "string", "The file to write, like ~/Desktop/My actions.json; a folder gets FormMark actions.json inside.", True, 4096),
                 Param("names", "string", "The sets to write, separated by commas; every set when left out.", False, 4000)),
         read_only=True, destructive=False, idempotent=True)
def export(doc, path: str, names: str = "") -> dict:
    return actions.export([n.strip() for n in re.split(r"[,\n]+", names) if n.strip()], path)


@command("actions.import", "Import Action Sets",
         "Read action sets from a JSON file written by actions.export (or one set on its own) into FormMark's data folder. A set whose name is taken gets a number unless replace is true; steps FormMark does not know are reported and their set is left out.",
         params=(Param("path", "string", "The JSON file.", True, 4096), Param("replace", "boolean", "true replaces sets of the same name.", False)),
         session=True, destructive=False, idempotent=False)
def import_sets(doc, path: str, replace: bool = False) -> dict:
    return actions.import_file(path, replace)
