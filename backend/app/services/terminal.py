import asyncio
import os
import shutil
import sys
import threading
import time
import uuid
from collections import deque
from pathlib import Path

from app.core import config

try:
    if os.name == "nt":
        from winpty import PtyProcess
    else:
        from ptyprocess import PtyProcessUnicode as PtyProcess
except ImportError:
    PtyProcess = None

SCROLLBACK = 256 * 1024
MIN_COLS, MIN_ROWS = 10, 4
MAX_SESSIONS = 16
RESTARTABLE = ("shell", "claude", "codex", "cursor", "antigravity", "grok", "opencode", "ollama")
ENGINE_SECRETS = ("FORMMARK_TOKEN", "FORMMARK_WINDOW_KEY_STDOUT", "FORMMARK_WINDOW_CLAIM", "FORMMARK_TAB_TOKEN", "FORMMARK_MCP_URL")


class Session:
    def __init__(self, sid: str, title: str, cwd: str, proc, kind: str = "shell", argv: list[str] | None = None, env: dict | None = None) -> None:
        self.id = sid
        self.title = title
        self.cwd = cwd
        self.proc = proc
        self.chunks: deque[str] = deque()
        self.size = 0
        self.alive = proc is not None
        self.subscribers: set[asyncio.Queue] = set()
        self.lock = threading.Lock()
        self.gen = 0
        self.cols = 100
        self.rows = 30
        self.kind = kind
        self.argv = argv
        self.env = env
        self.on_close: list = []
        self.renew = None
        self.status = ""

    def describe(self) -> dict:
        out = {"id": self.id, "title": self.title, "alive": self.alive, "kind": self.kind, "tip": self.cwd}
        return out | {"status": self.status} if self.status else out

    def keep(self, text: str) -> None:
        with self.lock:
            self.chunks.append(text)
            self.size += len(text)
            while self.size > SCROLLBACK and len(self.chunks) > 1:
                self.size -= len(self.chunks.popleft())

    def scrollback(self) -> str:
        with self.lock:
            return "".join(self.chunks)


SESSIONS: dict[str, Session] = {}
_loop: asyncio.AbstractEventLoop | None = None
_port = {"value": config.BACKEND_PORT}
_feed_lock = threading.Lock()


def available() -> bool:
    return PtyProcess is not None and not config.on_android()


def bind(loop: asyncio.AbstractEventLoop) -> None:
    global _loop
    _loop = loop


def note_port(port: int | None) -> int:
    if port:
        _port["value"] = int(port)
    return _port["value"]


def login_shell() -> list[str]:
    if os.name == "nt":
        comspec = os.environ.get("COMSPEC", "")
        if os.path.isfile(comspec):
            return [comspec]
        powershell = shutil.which("powershell.exe")
        return [powershell, "-NoLogo"] if powershell else ["cmd.exe"]
    shell = os.environ.get("SHELL") or shutil.which("bash") or "/bin/sh"
    return [shell, "-l"]


def _env_file_keys() -> set[str]:
    path = config.BACKEND_DIR / ".env"
    try:
        lines = path.read_text(encoding="utf-8").splitlines() if path.is_file() else []
    except OSError:
        return set()
    return {line.partition("=")[0].strip() for line in lines if "=" in line and not line.strip().startswith("#")}


def base_env() -> dict:
    env = {k: v for k, v in os.environ.items() if k not in ENGINE_SECRETS}
    for key in _env_file_keys():
        env.pop(key, None)
    env["TERM"] = "xterm-256color"
    env["COLORTERM"] = "truecolor"
    env["FORMMARK_TERMINAL"] = "1"
    env["FORMMARK_ENGINE_URL"] = f"http://127.0.0.1:{_port['value']}"
    return env


def workdir() -> str:
    raw = os.environ.get("FORMMARK_TERMINAL_DIR", "").strip()
    if raw and os.path.isdir(os.path.expanduser(raw)):
        return os.path.expanduser(raw)
    if not getattr(sys, "frozen", False) and (config.REPO_DIR / "backend" / "app").is_dir():
        return str(config.REPO_DIR)
    return str(Path.home())


def _deliver(session: Session, text: str | None) -> None:
    for q in list(session.subscribers):
        if q.qsize() < 4000:
            q.put_nowait(text)


def _send(session: Session, text: str | None) -> None:
    if _loop is not None and not _loop.is_closed():
        _loop.call_soon_threadsafe(_deliver, session, text)


def _pump(session: Session, proc, gen: int) -> None:
    while True:
        try:
            text = proc.read(65536)
        except (EOFError, OSError):
            break
        if not text:
            continue
        if session.gen != gen:
            return
        session.keep(text)
        _send(session, text)
    if session.gen != gen:
        return
    session.alive = False
    _send(session, None)


def _spawn(cwd: str, cols: int, rows: int, argv: list[str] | None = None, env: dict | None = None):
    if config.on_android():
        raise OSError(config.not_on_android("A terminal tab", "Agents run in Termux; the dock's Termux tab starts them there."))
    if PtyProcess is None:
        raise OSError("the terminal needs ptyprocess (pywinpty on Windows); run ./formmark install")
    return PtyProcess.spawn(argv or login_shell(), cwd=cwd, env=env or base_env(), dimensions=(max(MIN_ROWS, rows), max(MIN_COLS, cols)))


def open_session(cwd: str | None = None, cols: int = 100, rows: int = 30, title: str | None = None,
                 argv: list[str] | None = None, env: dict | None = None, kind: str = "shell") -> Session:
    if len(SESSIONS) >= MAX_SESSIONS:
        raise ValueError(f"FormMark keeps at most {MAX_SESSIONS} terminal tabs. Close one first.")
    where = cwd or workdir()
    if not os.path.isdir(where):
        raise FileNotFoundError(f"There is no folder {where}.")
    proc = _spawn(where, cols, rows, argv, env)
    sid = uuid.uuid4().hex[:12]
    shells = sum(1 for s in SESSIONS.values() if s.kind == "shell")
    session = Session(sid, title or f"Terminal {shells + 1}", where, proc, kind, argv, env)
    session.cols, session.rows = max(MIN_COLS, cols), max(MIN_ROWS, rows)
    SESSIONS[sid] = session
    threading.Thread(target=_pump, args=(session, proc, 0), name=f"pty-{sid}", daemon=True).start()
    return session


def restart(sid: str) -> Session:
    session = get(sid)
    if session.kind not in RESTARTABLE:
        raise ValueError("This tab has no program to restart.")
    old = session.proc
    session.gen += 1
    gen = session.gen
    try:
        old.terminate(force=True)
    except Exception:
        pass
    where = session.cwd if os.path.isdir(session.cwd) else workdir()
    if session.renew is not None:
        session.renew()
    proc = _spawn(where, session.cols, session.rows, session.argv, session.env)
    with session.lock:
        session.chunks.clear()
        session.size = 0
    session.proc = proc
    session.alive = True
    _send(session, "\x1bc")
    threading.Thread(target=_pump, args=(session, proc, gen), name=f"pty-{sid}-{gen}", daemon=True).start()
    return session


def announce(session: Session, text: str) -> None:
    session.keep(text)
    _send(session, text)


def type_when_ready(session: Session, text: str, settle: float = 1.5, limit: float = 30.0) -> None:
    def wait() -> None:
        start = time.monotonic()
        while session.alive and session.size == 0 and time.monotonic() - start < limit:
            time.sleep(0.1)
        time.sleep(settle)
        if session.alive:
            body = text.replace("\r\n", "\n").replace("\r", "\n")
            session.proc.write("\x1b[200~" + body + "\x1b[201~\r")
    threading.Thread(target=wait, name=f"type-{session.id}", daemon=True).start()


def write(sid: str, data: str) -> None:
    session = get(sid)
    if session.proc is not None and session.alive:
        session.proc.write(data)


def resize(sid: str, cols: int, rows: int) -> None:
    session = get(sid)
    session.cols, session.rows = max(MIN_COLS, min(500, cols)), max(MIN_ROWS, min(200, rows))
    if session.alive and session.proc is not None:
        session.proc.setwinsize(session.rows, session.cols)


def close(sid: str) -> None:
    session = SESSIONS.pop(sid, None)
    if session is None:
        return
    session.gen += 1
    if session.proc is not None:
        try:
            session.proc.terminate(force=True)
        except Exception:
            pass
    for done in session.on_close:
        try:
            done()
        except Exception:
            pass
    _send(session, None)


def get(sid: str) -> Session:
    session = SESSIONS.get(sid)
    if session is None:
        raise KeyError(sid)
    return session


def live(kind: str) -> Session | None:
    return next((s for s in SESSIONS.values() if s.kind == kind and s.alive), None)


def listing() -> list[dict]:
    return [s.describe() for s in SESSIONS.values()]


def close_all() -> None:
    for sid in list(SESSIONS):
        close(sid)


def feed(title: str = "Outside agents") -> tuple[Session, bool]:
    with _feed_lock:
        session = next((s for s in SESSIONS.values() if s.kind == "agent"), None)
        if session is not None:
            return session, False
        session = Session(uuid.uuid4().hex[:12], title, "", None, "agent")
        session.alive = True
        SESSIONS[session.id] = session
        return session, True


def set_status(session: Session, text: str) -> None:
    if session.status == text:
        return
    session.status = text
    _send(session, {"status": text})


def feed_write(session: Session, text: str) -> None:
    text = text.replace("\r\n", "\n").replace("\n", "\r\n")
    session.keep(text)
    _send(session, text)
