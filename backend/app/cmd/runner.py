import logging
import os

from app.cmd import registry
from app.cmd.registry import CommandError
from app.doc import outline
from app.doc.model import ModelError
from app.doc.project import project as document

log = logging.getLogger("formmark")


def _said(title: str, exc: OSError) -> str:
    reason = exc.strerror or str(exc) or type(exc).__name__
    if isinstance(exc.filename, (str, os.PathLike)) and str(exc.filename):
        return "%s could not be read or written: %s." % (exc.filename, reason)
    return "%s did not finish: %s." % (title, reason)


def run(name: str, params=None) -> dict:
    entry = registry.resolve(name)
    if entry is None:
        raise registry.Unknown("There is no command %s. The catalogue lists every command." % name)
    clean = entry.clean(params)
    doc = document()
    try:
        return _run(entry, clean, doc)
    except ModelError as exc:
        raise CommandError(str(exc)) from None
    except OSError as exc:
        log.warning("%s: %s", name, exc)
        raise CommandError(_said(entry.title, exc)) from None


def _run(entry, clean: dict, doc) -> dict:
    token = outline.FONT.set(doc.data)
    try:
        if entry.unlocked:
            result = entry.run(doc, **clean)
        elif entry.read_only or entry.session:
            with doc.lock:
                result = entry.run(doc, **clean)
        else:
            result = doc.change(entry.title, lambda d: entry.run(d, **clean))
    finally:
        outline.FONT.reset(token)
    return {"ok": True, "command": entry.name, "result": result, "revision": doc.revision}


def run_batch(steps: list, label: str = "") -> dict:
    entries = []
    for i, step in enumerate(steps):
        entry = registry.resolve(step.get("command", ""))
        if entry is None:
            raise registry.Unknown("Step %d: there is no command %s." % (i + 1, step.get("command")))
        if entry.session or entry.window_only or entry.unlocked:
            raise CommandError("Step %d: %s cannot run in a batch; run it on its own." % (i + 1, entry.name))
        entries.append((entry, entry.clean(step.get("params") or {})))
    doc = document()
    results = []
    token = outline.FONT.set(doc.data)

    def work(d):
        for i, (entry, clean) in enumerate(entries):
            try:
                results.append({"command": entry.name, "result": entry.run(d, **clean)})
            except (CommandError, ModelError) as exc:
                raise CommandError("Step %d (%s): %s Nothing in the batch was changed." % (i + 1, entry.name, exc)) from None
            except OSError as exc:
                log.warning("%s: %s", entry.name, exc)
                raise CommandError("Step %d (%s): %s Nothing in the batch was changed." % (i + 1, entry.name, _said(entry.title, exc))) from None
        return results

    try:
        if all(e.read_only for e, _ in entries):
            with doc.lock:
                work(doc)
        else:
            doc.change(label or "Batch of %d commands" % len(entries), work)
    except ModelError as exc:
        raise CommandError(str(exc)) from None
    finally:
        outline.FONT.reset(token)
    return {"ok": True, "steps": len(results), "results": results, "revision": doc.revision}


def undo(steps: int = 1) -> dict:
    return document().undo(steps)


def redo(steps: int = 1) -> dict:
    return document().redo(steps)


__all__ = ["CommandError", "redo", "run", "undo"]
