from pathlib import Path

from app.cmd.registry import CommandError, Param, command
from app.scripting import engine

WAIT_MAX = 3600
NAME = Param("name", "string", "A saved script's name, like rename-alternates.py.", True, 63)


def _source() -> str:
    return engine.client() or "window"


@command("script.run", "Run Script",
         "Run a Python script on the open project with FormMark's scripting API (the formmark module: font, glyphs, contours, points, components, anchors, guides, kerning, groups, features, selection). Every change the script makes lands as one undo step when it ends without an error; an error or Cancel changes nothing. Answers the script's printed output, the traceback of an error and the glyphs it changed.",
         params=(Param("code", "string", "The script's Python source.", False, engine.CODE_MAX),
                 Param("path", "string", "Instead of code: a .py file to run, or the name of a script saved in FormMark.", False, 1000),
                 Param("args", "string", "Arguments for the script: a JSON object, or words like size=10 name=A (formmark.args holds the key=value words, formmark.argv the rest).", False, 20000),
                 Param("name", "string", "A name for the run, shown in the window and as the undo step; the file's name or script when left out.", False, 63),
                 Param("apply", "boolean", "false runs the script and reports what it would change without changing the project.", False),
                 Param("wait", "boolean", "false starts the script and answers at once; script.status follows it. true when left out.", False),
                 Param("timeout", "integer", "With wait, answer after this many seconds even if the script still runs (it keeps running); 600 when left out.", False)),
         destructive=True, idempotent=False, unlocked=True)
def run(doc, code: str = "", path: str = "", args: str = "", name: str = "", apply: bool = True, wait: bool = True, timeout: int = 600) -> dict:
    if bool(code) == bool(path):
        raise CommandError("Give the script as code or as a path, one of the two.")
    label = name.strip()
    if path:
        code, file_name = engine.read_file(path)
        label = label or file_name
    found, rest = engine.parse_args(args)
    item = engine.start(code, label or "script", found, rest, _source(), apply)
    if not wait:
        return {"id": item.id, "name": item.name, "state": item.state}
    item.done.wait(max(1, min(WAIT_MAX, int(timeout))))
    return item.view()


@command("script.cancel", "Cancel Script",
         "Stop the script that is running; nothing it changed is applied. A script busy inside one long call stops when that call returns.",
         params=(Param("id", "string", "The run to stop; the running one when left out.", False, 20),),
         destructive=False, idempotent=True, unlocked=True)
def cancel(doc, id: str = "") -> dict:
    item = engine.current()
    if item is None or (id and item.id != id):
        return {"cancelled": False, "note": "No script is running."}
    item.stop()
    return {"cancelled": True, "id": item.id, "name": item.name}


@command("script.status", "Script Status",
         "Answer the running script's state, or the last one's: its printed output, progress, error and traceback, and the glyphs it changed.",
         params=(Param("id", "string", "One run's id; the running or last run when left out.", False, 20),),
         read_only=True, destructive=False, idempotent=True, unlocked=True)
def status(doc, id: str = "") -> dict:
    item = engine.find(id)
    if item is None:
        return {"state": "none", "note": "No script has run since FormMark started."}
    return item.view()


@command("script.list", "Saved Scripts",
         "List the scripts saved in FormMark's data folder, with their size and when they changed, and the folder's path.",
         read_only=True, destructive=False, idempotent=True, unlocked=True)
def listing(doc) -> dict:
    running = engine.current()
    return {"folder": str(engine.folder()), "scripts": engine.saved(), "running": running.view(0) if running else None}


@command("script.read", "Read Saved Script", "Answer the source of a script saved in FormMark.",
         params=(NAME,), read_only=True, destructive=False, idempotent=True, unlocked=True)
def read(doc, name: str) -> dict:
    return {"name": engine.saved_name(name), "code": engine.read_saved(name)}


@command("script.save", "Save Script",
         "Save a script in FormMark's data folder under a name, or as a .py file at a path; a script of the same name is replaced.",
         params=(Param("name", "string", "The script's name, like rename-alternates.py; taken from path when one is given.", False, 63),
                 Param("source", "string", "The script's Python source, like print(len(font)).", True, engine.CODE_MAX),
                 Param("path", "string", "Instead: an absolute path for a .py file anywhere on the computer.", False, 1000)),
         destructive=False, idempotent=True, unlocked=True)
def save(doc, source: str, name: str = "", path: str = "") -> dict:
    code = source
    if path:
        target = Path(path).expanduser()
        if not target.is_absolute() or target.suffix.lower() != ".py":
            raise CommandError("path is an absolute path to a .py file.")
        if not target.parent.is_dir():
            raise CommandError("The folder %s does not exist." % target.parent)
    else:
        target = engine.folder() / engine.saved_name(name)
    try:
        target.write_text(code, encoding="utf-8")
    except OSError as exc:
        raise CommandError("%s could not be written: %s." % (target, exc.strerror or exc)) from None
    return {"name": target.name, "path": str(target), "size": len(code.encode("utf-8"))}


@command("script.delete", "Delete Saved Script", "Delete a script saved in FormMark's data folder.",
         params=(NAME,), destructive=True, idempotent=True, unlocked=True)
def delete(doc, name: str) -> dict:
    target = engine.folder() / engine.saved_name(name)
    if not target.is_file():
        raise CommandError("There is no saved script %s." % target.name)
    target.unlink()
    return {"deleted": target.name}
