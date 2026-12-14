import json
import threading
import time

from app.core import guard
from app.doc import events
from app.services import terminal

PATH = "/mcp"
AGENT_HEADER = b"x-formmark-agent"
MAX_BODY = 1024 * 1024
ARGS_SHOWN = 160
_lock = threading.Lock()
_pending = {"n": 0}
DIM, BOLD, CYAN, GREEN, RED, YELLOW, RESET = "\x1b[2m", "\x1b[1m", "\x1b[36m", "\x1b[32m", "\x1b[31m", "\x1b[33m", "\x1b[0m"


def _calls(body: bytes) -> tuple[list[dict], str]:
    try:
        msg = json.loads(body.decode("utf-8", "replace"))
    except ValueError:
        return [], ""
    msgs = msg if isinstance(msg, list) else [msg]
    calls, client = [], ""
    for m in msgs:
        if not isinstance(m, dict):
            continue
        params = m.get("params") if isinstance(m.get("params"), dict) else {}
        info = params.get("clientInfo")
        if m.get("method") == "initialize" and isinstance(info, dict) and isinstance(info.get("name"), str):
            client = info["name"]
        if m.get("method") == "tools/call" and isinstance(params.get("name"), str):
            calls.append({"id": m.get("id"), "name": params["name"], "arguments": params.get("arguments") or {}})
    return calls, client


def _outcomes(body: bytes) -> dict:
    try:
        msg = json.loads(body.decode("utf-8", "replace")) if body else None
    except ValueError:
        return {}
    out = {}
    for m in msg if isinstance(msg, list) else [msg]:
        if not isinstance(m, dict):
            continue
        if "error" in m:
            out[json.dumps(m.get("id"))] = ("error", str((m["error"] or {}).get("message", "")))
            continue
        result = m.get("result") or {}
        text = " ".join(c.get("text", "") for c in result.get("content") or [] if isinstance(c, dict))
        try:
            data = json.loads(text)
        except ValueError:
            data = None
        said = data.get("error", "") if isinstance(data, dict) else ""
        if isinstance(data, dict) and data.get("refused"):
            out[json.dumps(m.get("id"))] = ("refused", said)
        elif result.get("isError"):
            out[json.dumps(m.get("id"))] = ("error", said or text[:200])
        else:
            out[json.dumps(m.get("id"))] = ("ok", "")
    return out


def _clean(text: str) -> str:
    return "".join(ch if ch.isprintable() else " " for ch in text)


def _short(arguments) -> str:
    text = json.dumps(arguments, separators=(",", ":"), ensure_ascii=False) if arguments else ""
    text = _clean(text)
    return text if len(text) <= ARGS_SHOWN else text[: ARGS_SHOWN - 3] + "..."


def _session():
    session, made = terminal.feed()
    if made:
        terminal.feed_write(session, f"{DIM}What agents outside this window ask FormMark to do, as they ask it. Read only: nothing typed here is sent.{RESET}\n")
        events.publish({"type": "terminals", "added": session.id})
    return session


def _running(session, change: int) -> None:
    with _lock:
        _pending["n"] = max(0, _pending["n"] + change)
        n = _pending["n"]
    terminal.set_status(session, "" if n == 0 else "1 call running" if n == 1 else f"{n} calls running")


def asked(client: str, calls: list[dict]) -> None:
    if not calls:
        return
    session = _session()
    _running(session, len(calls))
    stamp = time.strftime("%H:%M:%S")
    who = _clean(client)[:80] or "an agent"
    for c in calls:
        line = f"{DIM}{stamp}{RESET} {BOLD}{CYAN}{who}{RESET} {_clean(c['name'])} {DIM}{_short(c['arguments'])}{RESET}"
        terminal.feed_write(session, line.rstrip() + "\n")


def answered(calls: list[dict], body: bytes) -> None:
    if not calls:
        return
    outcomes = _outcomes(body)
    session = _session()
    _running(session, -len(calls))
    for c in calls:
        state, said = outcomes.get(json.dumps(c["id"]), ("error", "no answer"))
        if state == "ok":
            terminal.feed_write(session, f"  {GREEN}done{RESET} {DIM}{_clean(c['name'])}{RESET}\n")
        elif state == "refused":
            terminal.feed_write(session, f"  {YELLOW}refused{RESET} {_clean(said)[:300]}\n")
        else:
            terminal.feed_write(session, f"  {RED}failed{RESET} {_clean(said)[:300]}\n")


class AgentFeed:
    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http" or scope.get("path") != PATH or scope.get("method") != "POST":
            await self.app(scope, receive, send)
            return
        if (scope.get("formmark_caller") or guard.CALLER.get()).startswith("tab:"):
            await self.app(scope, receive, send)
            return
        named = dict(scope.get("headers") or []).get(AGENT_HEADER, b"").decode("latin-1")
        held = {"body": b"", "calls": [], "told": False, "reply": b""}

        async def taking():
            message = await receive()
            if message["type"] == "http.request" and not held["told"]:
                if len(held["body"]) < MAX_BODY:
                    held["body"] += message.get("body", b"")
                if not message.get("more_body"):
                    held["told"] = True
                    calls, client = _calls(held["body"])
                    held["calls"] = calls
                    asked(named or client, calls)
            return message

        async def giving(message) -> None:
            if message["type"] == "http.response.body" and held["calls"]:
                if len(held["reply"]) < MAX_BODY:
                    held["reply"] += message.get("body", b"")
                if not message.get("more_body"):
                    answered(held["calls"], held["reply"])
                    held["calls"] = []
            await send(message)

        try:
            await self.app(scope, taking, giving)
        finally:
            if held["calls"]:
                answered(held["calls"], b"")
