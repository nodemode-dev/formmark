from app.cmd import registry
from app.cmd.registry import CommandError
from app.doc.model import ModelError
from app.doc.project import project as document


def run(name: str, params=None) -> dict:
    entry = registry.resolve(name)
    if entry is None:
        raise LookupError("There is no command %s. The catalogue lists every command." % name)
    clean = entry.clean(params)
    doc = document()
    try:
        return _run(entry, clean, doc)
    except ModelError as exc:
        raise CommandError(str(exc)) from None


def _run(entry, clean: dict, doc) -> dict:
    if entry.read_only or entry.session:
        with doc.lock:
            result = entry.run(doc, **clean)
    else:
        result = doc.change(entry.title, lambda d: entry.run(d, **clean))
    return {"ok": True, "command": entry.name, "result": result, "revision": doc.revision}


def undo(steps: int = 1) -> dict:
    return document().undo(steps)


def redo(steps: int = 1) -> dict:
    return document().redo(steps)


__all__ = ["CommandError", "redo", "run", "undo"]
