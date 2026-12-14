import hashlib
import hmac
import json
import os
import secrets
import threading
import time
import uuid
from pathlib import Path

from app.core import config
from app.doc import events

WAIT = 90.0
MAX_WAITING = 4
STATE_FILE = "agents.json"
KEY_FILE = "agents.key"
CHOICES = ("ask", "allowed", "blocked")
NAME_MAX = 80


class Refused(PermissionError):
    pass


LINE_MAX = 400
LINES_MAX = 16
NO_ALWAYS = ("execute", "run", "terminal", "shell", "exec")
BLANK = frozenset((0x115F, 0x1160, 0x2800, 0x3164, 0xFFA0))
TOO_LONG = "The arguments of this call are too long to show the person in full, so it was not asked and nothing was changed. Send fewer or shorter arguments."


def plain_command(title: str, name: str) -> str:
    return "run %s (%s)" % (title, name)


def plain_arguments(params: dict) -> tuple:
    if len(params) > LINES_MAX:
        raise Refused(TOO_LONG)
    lines = []
    for key, value in params.items():
        shown = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
        line = "%s: %s" % (key, "".join(c if c.isprintable() and ord(c) not in BLANK else "\\u%04x" % ord(c) for c in str(shown)))
        if len(line) > LINE_MAX:
            raise Refused(TOO_LONG)
        lines.append(line)
    return tuple(lines)


def offers_always(tool: str) -> bool:
    return not any(part in NO_ALWAYS for part in tool.lower().replace("-", "_").split("_"))


class Question:
    def __init__(self, client: str, tool: str, what: str = "", lines: tuple = (), always: bool = True) -> None:
        self.id = uuid.uuid4().hex[:16]
        self.client = client
        self.tool = tool
        self.what = what
        self.lines = list(lines)
        self.always = always and offers_always(tool)
        self.asked = time.time()
        self.event = threading.Event()
        self.allowed = False

    def view(self) -> dict:
        left = max(0, int(self.asked + WAIT - time.time()))
        return {"id": self.id, "tool": self.tool, "what": self.what, "lines": self.lines, "client": self.client, "wait": left, "always": self.always}


_lock = threading.Lock()
_waiting: dict[str, Question] = {}
_state: dict = {"loaded": False, "choice": "ask", "clients": [], "tools": [], "broken": False}


def _private(path: Path, text: str) -> None:
    part = path.with_name(path.name + f".part-{os.getpid()}")
    with os.fdopen(os.open(part, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as fh:
        fh.write(text)
    os.replace(part, path)


def _key() -> bytes:
    path = config.data_dir() / KEY_FILE
    try:
        value = path.read_text(encoding="utf-8").strip()
    except OSError:
        value = ""
    if len(value) < 32:
        value = secrets.token_urlsafe(32)
        _private(path, value)
    return value.encode("utf-8")


def _seal(body: dict) -> str:
    sealed = {"choice": body["choice"], "clients": body["clients"]} | ({"tools": body["tools"]} if body.get("tools") else {})
    text = json.dumps(sealed, sort_keys=True, separators=(",", ":"))
    return hmac.new(_key(), text.encode("utf-8"), hashlib.sha256).hexdigest()


def _load() -> None:
    if _state["loaded"]:
        return
    _state["loaded"] = True
    path = config.data_dir() / STATE_FILE
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return
    except (OSError, ValueError):
        _state["broken"] = True
        return
    choice = data.get("choice") if isinstance(data, dict) else None
    clients = data.get("clients") if isinstance(data, dict) else None
    tools = data.get("tools", []) if isinstance(data, dict) else None
    if choice not in CHOICES or not isinstance(clients, list) or not all(isinstance(c, str) for c in clients) or not isinstance(tools, list) or not all(isinstance(t, str) for t in tools):
        _state["broken"] = True
        return
    body = {"choice": choice, "clients": sorted(set(clients)), "tools": sorted(set(tools))}
    if not hmac.compare_digest(str(data.get("seal", "")), _seal(body)):
        _state["broken"] = True
        _state["choice"] = "blocked" if choice == "blocked" else "ask"
        _state["clients"] = []
        _state["tools"] = []
        return
    _state.update(choice=choice, clients=[], tools=[t for t in body["tools"] if offers_always(t)])


def _save() -> None:
    body = {"choice": _state["choice"], "clients": sorted(set(_state["clients"])), "tools": sorted(set(_state["tools"]))}
    body["seal"] = _seal(body)
    _private(config.data_dir() / STATE_FILE, json.dumps(body, indent=2) + "\n")
    _state["broken"] = False


def state() -> dict:
    with _lock:
        _load()
        return {"choice": _state["choice"], "blocked": _state["choice"] == "blocked", "allowedAgents": list(_state["clients"]),
                "allowedTools": sorted(_state["tools"]), "sealBroken": _state["broken"], "waiting": len(_waiting)}


def allowed_without_asking(tool: str = "") -> bool | None:
    with _lock:
        _load()
        if _state["choice"] == "blocked":
            return False
        if _state["choice"] == "allowed" or (tool and tool in _state["tools"] and offers_always(tool)):
            return True
        return None


def _finish(question: Question, allowed: bool, reason: str) -> None:
    question.allowed = allowed
    question.event.set()
    events.publish({"type": "consent_done", "id": question.id, "allowed": allowed, "reason": reason})


def ask(client: str, tool: str, what: str = "", lines: tuple = (), every_time: bool = False) -> None:
    standing = allowed_without_asking(tool)
    if standing is True and not every_time:
        return
    if standing is False:
        raise Refused("The person has blocked outside agents in FormMark. Nothing was changed.")
    question = Question(client[:NAME_MAX], tool, what, lines, always=not every_time)
    with _lock:
        if len(_waiting) >= MAX_WAITING:
            raise Refused("%d changes are already waiting for the person in the FormMark window, so this one was not asked. Wait for an answer, then try again." % MAX_WAITING)
        _waiting[question.id] = question
    events.publish({"type": "consent", **question.view()})
    answered = question.event.wait(WAIT)
    with _lock:
        _waiting.pop(question.id, None)
    if not answered:
        _finish(question, False, "timeout")
        raise Refused("Nobody answered in the FormMark window within %d seconds, so nothing was changed. Ask the person to look at the window, then try again." % int(WAIT))
    if not question.allowed:
        raise Refused("The person declined this change in the FormMark window. Do not retry it the same way; say what you wanted to do instead.")


def answer(qid: str, allowed: bool, always: bool = False) -> bool:
    with _lock:
        question = _waiting.pop(qid, None)
        if question is None:
            return False
        if allowed and always and question.always:
            _load()
            _state["tools"] = sorted(set(_state["tools"]) | {question.tool})
            _state["clients"] = []
            _save()
    _finish(question, allowed, "answered")
    return True


def questions() -> list[dict]:
    with _lock:
        return [q.view() for q in _waiting.values()]


def set_choice(value: str) -> dict:
    if value not in CHOICES:
        raise ValueError("The choice is ask, allowed or blocked.")
    with _lock:
        _load()
        _state["choice"] = value
        if value == "ask":
            _state["clients"] = []
            _state["tools"] = []
        _save()
        held = list(_waiting.values()) if value != "ask" else []
        for question in held:
            _waiting.pop(question.id, None)
    for question in held:
        _finish(question, value == "allowed", "choice")
    return state()


def withdraw_all() -> None:
    with _lock:
        held = list(_waiting.values())
        _waiting.clear()
    for question in held:
        _finish(question, False, "engine")
