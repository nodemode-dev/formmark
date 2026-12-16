import builtins
import ctypes
import hashlib
import json
import linecache
import re
import shlex
import sys
import threading
import time
import traceback
import uuid
from pathlib import Path

from app.build import jobs
from app.cmd.registry import CommandError
from app.core import config
from app.doc import events
from app.doc.model import ModelError
from app.doc.project import project as document
from app.scripting import api
from app.scripting.sandbox import Sandbox

CODE_MAX = 1_000_000
OUTPUT_MAX = 400_000
ANSWER_TAIL = 20_000
FLUSH_EVERY = 0.12
SCRIPTS = "scripts"
SAVED_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 _.\-]{0,58}\.py$")
_who = threading.local()
_lock = threading.Lock()
_runs: dict = {"current": None, "last": None}
sys.modules.setdefault("formmark", api)


class Cancelled(BaseException):
    pass


class _Router:
    def __init__(self, original) -> None:
        self.original = original
        self.routes: dict = {}

    def write(self, text) -> int:
        route = self.routes.get(threading.get_ident())
        if route is not None:
            route(str(text))
            return len(text)
        if self.original is None:
            return len(text)
        return self.original.write(text)

    def flush(self) -> None:
        if threading.get_ident() not in self.routes and self.original is not None:
            self.original.flush()

    def isatty(self) -> bool:
        return False if threading.get_ident() in self.routes or self.original is None else self.original.isatty()

    def __getattr__(self, name):
        return getattr(self.original, name)


def _router(stream: str) -> _Router:
    current = getattr(sys, stream)
    if not isinstance(current, _Router):
        current = _Router(current)
        setattr(sys, stream, current)
    return current


def set_client(client: str) -> None:
    _who.client = client


def client() -> str:
    return getattr(_who, "client", "") or ""


def window_state() -> dict:
    from app.cmd.commands import agent

    with agent._lock:
        w = dict(agent._window)
    return {"glyph": w.get("glyph"), "selection": list(w.get("selection") or []), "master": w.get("master")} if w.get("at") else {}


def parse_args(text: str) -> tuple[dict, list]:
    text = (text or "").strip()
    if not text:
        return {}, []
    if text.startswith("{"):
        try:
            value = json.loads(text)
        except ValueError as exc:
            raise CommandError("args is a JSON object or words like size=10 name=A: %s." % exc) from None
        if not isinstance(value, dict):
            raise CommandError("args is a JSON object or words like size=10 name=A.")
        return value, []
    try:
        words = shlex.split(text)
    except ValueError as exc:
        raise CommandError("args could not be read: %s." % exc) from None
    found, rest = {}, []
    for w in words:
        key, eq, raw = w.partition("=")
        if eq and re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", key):
            try:
                found[key] = json.loads(raw)
            except ValueError:
                found[key] = raw
        else:
            rest.append(w)
    return found, rest


class Run:
    def __init__(self, code: str, name: str, args: dict, argv: list, source: str, apply: bool = True) -> None:
        self.id = uuid.uuid4().hex[:12]
        self.code = code
        self.name = name
        self.filename = name if name.endswith(".py") else name + ".py"
        self.args = args
        self.argv = argv
        self.source = source
        self.apply = apply
        self.state = "running"
        self.output: list[str] = []
        self.size = 0
        self.clipped = False
        self.pending: list[str] = []
        self.flushed = 0.0
        self.done_part = None
        self.progress_view: dict | None = None
        self.started = time.time()
        self.finished = None
        self.error = ""
        self.trace = ""
        self.changed: list = []
        self.paths = 0
        self.revision = None
        self.cancel = threading.Event()
        self.done = threading.Event()
        self.guard = threading.Lock()
        self.tid = None
        self.in_user = False
        self.committing = False
        self.sandbox = None
        self.font = None
        self.window: dict = {}
        self.select = None
        self.open = None

    def raise_cancel(self) -> None:
        raise Cancelled()

    def write(self, text: str) -> None:
        if self.size >= OUTPUT_MAX:
            if not self.clipped:
                self.clipped = True
                self.pending.append("\n[FormMark kept the first %d characters of output.]\n" % OUTPUT_MAX)
            return
        text = text[: OUTPUT_MAX - self.size]
        self.output.append(text)
        self.size += len(text)
        self.pending.append(text)
        if time.time() - self.flushed >= FLUSH_EVERY:
            self.flush()

    def progress(self, done: float, total, text: str) -> None:
        fraction = done / total if total else done
        self.progress_view = {"done": done, "total": total, "fraction": max(0.0, min(1.0, fraction)) if fraction == fraction else 0.0, "text": text}
        if time.time() - self.flushed >= FLUSH_EVERY:
            self.flush()

    def flush(self) -> None:
        self.flushed = time.time()
        chunk = "".join(self.pending)
        self.pending.clear()
        events.publish({"type": "script", "id": self.id, "name": self.name, "state": self.state, "out": chunk,
                        "progress": self.progress_view, "source": self.source})

    def text(self) -> str:
        return "".join(self.output)

    def view(self, tail: int = ANSWER_TAIL) -> dict:
        out = self.text()
        return {
            "id": self.id, "name": self.name, "state": self.state, "source": self.source, "applied": self.apply,
            "output": out[-tail:] if tail else "", "outputClipped": len(out) > tail if tail else False,
            "error": self.error, "traceback": self.trace, "changedGlyphs": self.changed[:500], "changes": self.paths,
            "revision": self.revision, "seconds": round((self.finished or time.time()) - self.started, 2),
            "progress": self.progress_view,
        }

    def stop(self) -> None:
        self.cancel.set()
        with self.guard:
            if self.in_user and self.tid is not None:
                ctypes.pythonapi.PyThreadState_SetAsyncExc(ctypes.c_ulong(self.tid), ctypes.py_object(Cancelled))


def _trace(run: Run, exc: BaseException) -> str:
    tb = traceback.TracebackException.from_exception(exc)
    tb.stack = traceback.StackSummary.from_list([f for f in tb.stack if f.filename == run.filename])
    tb.__cause__ = None
    tb.__context__ = None
    return "".join(tb.format())


def _sentence(text: str) -> str:
    text = text.strip()
    return text if text.endswith((".", "!", "?")) else text + "."


def _changed_glyphs(paths: list, data: dict) -> list:
    names = []
    for p in paths:
        if len(p) >= 4 and p[0] == "masters" and p[2] == "glyphs" and p[3] not in names:
            names.append(p[3])
        elif len(p) <= 2 and p[0] == "masters":
            return list(data.get("glyphOrder") or [])
    return names


def _commit(run: Run) -> None:
    sb = run.sandbox
    if sb is None:
        return
    paths = sb.paths()
    run.paths = len(paths)
    run.changed = _changed_glyphs(paths, sb.data)
    if not paths:
        return
    sb.check()
    if not run.apply:
        return
    live = document()

    def work(d):
        if d.data is not sb.origin:
            raise CommandError("Another project was opened while the script ran, so nothing from the script was applied.")
        from app.scripting.sandbox import value_at

        moved = [p for p in paths if d.get(p) != value_at(sb.base, p)]
        if moved:
            what = sorted({p[3] if len(p) >= 4 and p[2] == "glyphs" else "/".join(str(x) for x in p) for p in moved})
            raise CommandError("While the script ran, %s changed in the project, so nothing from the script was applied. Run it again." % ", ".join(what[:8]))
        for p in paths:
            value = sb.get(p)
            if isinstance(value, dict) and value.get("$missing"):
                d.delete(p)
            else:
                d.set(p, value)

    live.change("Script: %s" % run.name, work)
    run.revision = live.revision


def _execute(run: Run) -> None:
    stdout, stderr = _router("stdout"), _router("stderr")
    me = threading.get_ident()
    run.tid = me
    stdout.routes[me] = run.write
    stderr.routes[me] = run.write
    api._state["run"] = run
    api.args = run.args
    api.argv = run.argv
    ok, message = False, ""
    try:
        live = document()
        run.window = window_state()
        if live.data is not None:
            run.sandbox = Sandbox(live)
        linecache.cache[run.filename] = (len(run.code), None, run.code.splitlines(True), run.filename)
        code = compile(run.code, run.filename, "exec")
        scope = {"__name__": "__main__", "__file__": run.filename, "__builtins__": builtins, "formmark": api,
                 "font": api.CurrentFont(), "CurrentFont": api.CurrentFont, "CurrentGlyph": api.CurrentGlyph,
                 "AllFonts": api.AllFonts, "args": run.args, "argv": run.argv}
        try:
            with run.guard:
                run.in_user = True
            if run.cancel.is_set():
                raise Cancelled()
            exec(code, scope)
        except SystemExit as exc:
            if exc.code not in (None, 0):
                raise
        finally:
            with run.guard:
                run.in_user = False
                ctypes.pythonapi.PyThreadState_SetAsyncExc(ctypes.c_ulong(me), None)
        if run.cancel.is_set():
            raise Cancelled()
        run.committing = True
        _commit(run)
        run.state = "done" if run.apply else "checked"
        ok = True
    except Cancelled:
        run.state = "cancelled"
        run.error = "The script was cancelled; nothing from it was applied."
        message = run.error
    except (CommandError, ModelError) as exc:
        run.state = "error"
        if not run.committing:
            run.trace = _trace(run, exc)
        run.error = _sentence(str(exc)) if "nothing from the script" in str(exc).lower() else _sentence(str(exc)) + " Nothing from the script was applied."
        message = run.error
    except BaseException as exc:
        run.state = "error"
        run.trace = _trace(run, exc)
        kind = "FormMarkError" if isinstance(exc, api.FormMarkError) else type(exc).__name__
        run.error = _sentence("%s: %s" % (kind, exc) if str(exc) else kind) + " Nothing from the script was applied."
        message = run.error
    finally:
        stdout.routes.pop(me, None)
        stderr.routes.pop(me, None)
        api._state["run"] = None
        run.sandbox = None
        run.font = None
        run.finished = time.time()
        linecache.cache.pop(run.filename, None)
        with _lock:
            _runs["current"] = None
            _runs["last"] = run
        jobs.release("script", ok, message)
        run.flush()
        events.publish({"type": "script", "id": run.id, "name": run.name, "state": run.state, "done": True, "error": run.error,
                        "traceback": run.trace, "changed": len(run.changed), "seconds": round(run.finished - run.started, 2), "source": run.source})
        if ok and run.apply and run.state == "done":
            if run.select is not None:
                events.publish({"type": "script_select", "glyphs": run.select[:2000]})
            if run.open:
                events.publish({"type": "script_open", "glyph": run.open})
        run.done.set()


def start(code: str, name: str, args: dict, argv: list, source: str, apply: bool = True) -> Run:
    if len(code) > CODE_MAX:
        raise CommandError("A script is at most %d characters." % CODE_MAX)
    run = Run(code, name, args, argv, source, apply)
    try:
        jobs.claim("script", run.stop)
    except jobs.Busy as exc:
        raise CommandError(str(exc)) from None
    with _lock:
        _runs["current"] = run
    events.publish({"type": "script", "id": run.id, "name": run.name, "state": "running", "out": "", "progress": None, "source": source, "started": True})
    threading.Thread(target=_execute, args=(run,), name="formmark-script", daemon=True).start()
    return run


def current() -> Run | None:
    with _lock:
        return _runs["current"]


def last() -> Run | None:
    with _lock:
        return _runs["current"] or _runs["last"]


def find(run_id: str = "") -> Run | None:
    with _lock:
        for r in (_runs["current"], _runs["last"]):
            if r is not None and (not run_id or r.id == run_id):
                return r
    return None


def folder() -> Path:
    out = Path(config.data_dir()) / SCRIPTS
    out.mkdir(parents=True, exist_ok=True)
    return out


def saved_name(name: str) -> str:
    text = (name or "").strip()
    if text and not text.endswith(".py"):
        text += ".py"
    if not SAVED_NAME.match(text):
        raise CommandError("A saved script's name is letters, digits, spaces, periods, hyphens or underscores, up to 60 characters, ending in .py.")
    return text


def saved() -> list:
    rows = []
    for p in sorted(folder().glob("*.py"), key=lambda p: p.name.lower()):
        if SAVED_NAME.match(p.name):
            st = p.stat()
            rows.append({"name": p.name, "size": st.st_size, "modified": round(st.st_mtime)})
    return rows


def read_saved(name: str) -> str:
    path = folder() / saved_name(name)
    if not path.is_file():
        raise CommandError("There is no saved script %s." % path.name)
    return path.read_text(encoding="utf-8")


def read_file(path: str) -> tuple[str, str]:
    p = Path(path).expanduser()
    if not p.is_absolute() and SAVED_NAME.match(p.name) and (folder() / p.name).is_file() and str(p) == p.name:
        p = folder() / p.name
    if p.suffix.lower() != ".py":
        raise CommandError("A script file ends in .py.")
    if not p.is_file():
        raise CommandError("There is no script file %s." % p)
    if p.stat().st_size > CODE_MAX:
        raise CommandError("A script is at most %d characters." % CODE_MAX)
    try:
        return p.read_text(encoding="utf-8"), p.name
    except (OSError, UnicodeDecodeError) as exc:
        raise CommandError("%s could not be read: %s." % (p, exc)) from None


def fingerprint(code: str) -> str:
    return hashlib.sha256(code.encode("utf-8")).hexdigest()[:12]


def _shown(text: str, limit: int) -> str:
    from app.services import consent

    plain = "".join(c if c.isprintable() and ord(c) not in consent.BLANK else "\\u%04x" % ord(c) for c in text.expandtabs(4))
    return plain if len(plain) <= limit else plain[: limit - 3] + "..."


def review(params: dict, client: str) -> tuple[dict, str, tuple]:
    from app.services import consent

    code, path = params.get("code") or "", params.get("path") or ""
    if bool(code) == bool(path):
        raise CommandError("Give the script as code or as a path, one of the two.")
    name = (params.get("name") or "").strip()
    if path:
        code, file_name = read_file(path)
        name = name or file_name
    name = name or "script"
    if len(code) > CODE_MAX:
        raise CommandError("A script is at most %d characters." % CODE_MAX)
    parse_args(params.get("args") or "")
    lines_of = code.splitlines() or [""]
    mark = fingerprint(code)
    events.publish({"type": "script_review", "name": name, "code": code, "client": client, "fingerprint": mark,
                    "path": path, "args": params.get("args") or "", "apply": params.get("apply", True) is not False})
    room = consent.LINE_MAX - 8
    shown = ["script: %s, %d line%s, fingerprint %s%s" % (_shown(name, 80), len(lines_of), "" if len(lines_of) == 1 else "s", mark, ", from %s" % _shown(path, 200) if path else "")]
    if params.get("args"):
        shown.append("args: %s" % _shown(params["args"], room))
    shown.append("changes: %s" % ("applied as one undo step" if params.get("apply", True) is not False else "checked only, nothing applied"))
    shown.append("The whole script is open in the window's Scripting panel; read it there before allowing it.")
    left = consent.LINES_MAX - len(shown)
    body = [l for l in lines_of]
    if len(body) > left:
        body = body[: left - 1]
        tail = "... %d more lines in the Scripting panel" % (len(lines_of) - len(body))
    else:
        tail = ""
    shown += ["%4d  %s" % (k + 1, _shown(l, room)) for k, l in enumerate(body)]
    if tail:
        shown.append(tail)
    clean = {k: v for k, v in params.items() if k != "path"}
    clean.update(code=code, name=name)
    return clean, "run the Python script %s on the open project, with your rights" % _shown(name, 80), tuple(shown)
