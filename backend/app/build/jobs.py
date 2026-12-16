import threading
import time

from app.doc import events

_lock = threading.Lock()
_state = {"running": None, "last": None}


class Busy(RuntimeError):
    pass


def run(kind: str, work):
    if not _lock.acquire(blocking=False):
        raise Busy("A %s is running; FormMark builds one thing at a time." % (_state["running"] or "build"))
    _state["running"] = kind
    started = time.time()
    steps = []

    def progress(text: str) -> None:
        steps.append(text)
        events.publish({"type": "build", "kind": kind, "stage": text, "step": len(steps), "done": False})

    try:
        progress("Starting %s" % kind)
        result = work(progress)
        result["seconds"] = round(time.time() - started, 2)
        events.publish({"type": "build", "kind": kind, "stage": "Done", "done": True, "ok": True, "files": len(result.get("files", []))})
        _state["last"] = {"kind": kind, "ok": True, "seconds": result["seconds"]}
        return result
    except Exception as exc:
        events.publish({"type": "build", "kind": kind, "stage": str(exc)[:300], "done": True, "ok": False})
        _state["last"] = {"kind": kind, "ok": False, "error": str(exc)[:300]}
        raise
    finally:
        _state["running"] = None
        _lock.release()


_script_lock = threading.Lock()
_script = {"running": None, "cancel": None, "last": None}


def claim(kind: str, cancel) -> None:
    if not _script_lock.acquire(blocking=False):
        raise Busy("A %s is running; FormMark runs one script at a time. Cancel it or wait for it to finish." % (_script["running"] or "script"))
    _script.update(running=kind, cancel=cancel)


def release(kind: str, ok: bool, error: str = "") -> None:
    _script.update(running=None, cancel=None, last={"kind": kind, "ok": ok, **({"error": error[:300]} if error else {})})
    _script_lock.release()


def cancel() -> bool:
    stop = _script["cancel"]
    if stop is None:
        return False
    stop()
    return True


def state() -> dict:
    return {"running": _state["running"], "last": _state["last"], "script": {"running": _script["running"], "last": _script["last"]}}
