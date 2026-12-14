import asyncio
import json
import subprocess
import threading
import time

from app.core import guard
from app.services import agent_lookup, agent_programs, terminal

MODES = {"ask": "manual", "auto-edits": "acceptEdits", "plan": "plan"}
PERMISSION_WAIT = 600
LOG_KEEP = 3000
NOTE = ("You are answering in the Chat tab of the agent dock inside FormMark, the app open on this computer. "
        "Read and change the open project with the formmark_tab MCP server's tools: formmark_get_doc and cmd_glyph_get to read it, the other cmd_* tools to change it. "
        "The person sees every change in the window and each one can be undone.")


class Conversation:
    def __init__(self) -> None:
        self.proc: subprocess.Popen | None = None
        self.gen = 0
        self.mode = "ask"
        self.session: str | None = None
        self.state = "idle"
        self.token = ""
        self.files: tuple = ()
        self.log: list[dict] = []
        self.subscribers: set[asyncio.Queue] = set()
        self.lock = threading.Lock()
        self.waiting: dict[str, dict] = {}
        self.streamed: set[str] = set()
        self.message_id = ""
        self.stderr_tail: list[str] = []

    def running(self) -> bool:
        return self.proc is not None and self.proc.poll() is None

    def describe(self) -> dict:
        return {"running": self.running(), "state": self.state, "mode": self.mode, "session": self.session}


CHAT = Conversation()


def _deliver(msg: dict) -> None:
    for q in list(CHAT.subscribers):
        if q.qsize() < 4000:
            q.put_nowait(msg)


def publish(msg: dict, keep: bool = True) -> None:
    if keep:
        with CHAT.lock:
            CHAT.log.append(msg)
            del CHAT.log[:-LOG_KEEP]
    loop = terminal._loop
    if loop is not None and not loop.is_closed():
        loop.call_soon_threadsafe(_deliver, msg)


def set_state(state: str) -> None:
    CHAT.state = state
    publish({"type": "state", **CHAT.describe()}, keep=False)


def backlog() -> list[dict]:
    with CHAT.lock:
        return list(CHAT.log)


def status(fresh: bool = False) -> dict:
    claude = agent_programs.report(fresh).get("claude") or {}
    return {
        "installed": bool(claude.get("installed")),
        "version": claude.get("version"),
        "signedIn": claude.get("signedIn"),
        "install": claude.get("install", ""),
        "modes": list(MODES),
        **CHAT.describe(),
    }


def _write(obj: dict) -> bool:
    proc = CHAT.proc
    if proc is None or proc.poll() is not None or proc.stdin is None or proc.stdin.closed:
        return False
    try:
        proc.stdin.write(json.dumps(obj) + "\n")
        proc.stdin.flush()
        return True
    except (BrokenPipeError, ValueError, OSError):
        return False


def _respond(request_id: str, body: dict) -> None:
    _write({"type": "control_response", "response": {"subtype": "success", "request_id": request_id, "response": body}})


def summary(name: str, inp: dict) -> str:
    if name == "Bash":
        return str(inp.get("command") or "")[:400]
    path = inp.get("file_path") or inp.get("path")
    if path:
        return str(path)[:400]
    return json.dumps(inp, ensure_ascii=False)[:240] if inp else ""


def _decide(request_id: str, req: dict, gen: int) -> None:
    name, inp = str(req.get("tool_name") or ""), req.get("input") or {}
    if CHAT.mode == "plan" or name == "ExitPlanMode":
        return _respond(request_id, {"behavior": "deny", "message": "Plan mode is on in FormMark: describe the plan and the person will switch modes to carry it out."})
    if name == "AskUserQuestion":
        return _respond(request_id, {"behavior": "deny", "message": "Questions cannot be shown here: ask in your reply instead."})
    gate = {"event": threading.Event(), "allow": False}
    CHAT.waiting[request_id] = gate
    publish({"type": "permission", "id": request_id, "tool": name, "summary": summary(name, inp)})
    gate["event"].wait(PERMISSION_WAIT)
    CHAT.waiting.pop(request_id, None)
    publish({"type": "permission_done", "id": request_id, "allowed": bool(gate["allow"])})
    if CHAT.gen != gen:
        return
    if gate["allow"]:
        _respond(request_id, {"behavior": "allow", "updatedInput": inp})
    else:
        _respond(request_id, {"behavior": "deny", "message": f"The person declined this {name} call. Do not retry it the same way; say what you would have done instead."})


def answer(request_id: str, allow: bool) -> bool:
    gate = CHAT.waiting.get(request_id)
    if gate is None:
        return False
    gate["allow"] = allow
    gate["event"].set()
    return True


def _text_of(content) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(str(x.get("text") or "") for x in content if isinstance(x, dict) and x.get("type") == "text")
    return ""


def _on_stream(e: dict) -> None:
    kind = e.get("type")
    if kind == "message_start":
        CHAT.message_id = str((e.get("message") or {}).get("id") or time.time())
    elif kind == "content_block_start":
        block = (e.get("content_block") or {}).get("type")
        if block in ("text", "thinking"):
            CHAT.streamed.add(CHAT.message_id)
            publish({"type": "block", "id": f"{CHAT.message_id}:{e.get('index', 0)}", "kind": block})
    elif kind == "content_block_delta":
        d = e.get("delta") or {}
        piece = d.get("text") if d.get("type") == "text_delta" else d.get("thinking") if d.get("type") == "thinking_delta" else None
        if piece:
            publish({"type": "delta", "id": f"{CHAT.message_id}:{e.get('index', 0)}", "text": piece})


def _on_assistant(message: dict) -> None:
    mid = str(message.get("id") or "")
    for i, b in enumerate(message.get("content") or []):
        if not isinstance(b, dict):
            continue
        if b.get("type") == "tool_use":
            publish({"type": "tool", "id": str(b.get("id") or ""), "name": str(b.get("name") or ""), "summary": summary(str(b.get("name") or ""), b.get("input") or {})})
        elif b.get("type") in ("text", "thinking") and mid not in CHAT.streamed:
            key = "text" if b["type"] == "text" else "thinking"
            publish({"type": "block", "id": f"{mid}:{i}", "kind": b["type"]})
            publish({"type": "delta", "id": f"{mid}:{i}", "text": str(b.get(key) or "")})


def _on_results(message: dict) -> None:
    content = message.get("content")
    if not isinstance(content, list):
        return
    for b in content:
        if isinstance(b, dict) and b.get("type") == "tool_result":
            publish({"type": "tool_result", "id": str(b.get("tool_use_id") or ""), "text": _text_of(b.get("content"))[:2000], "error": bool(b.get("is_error"))})


def _read(proc: subprocess.Popen, gen: int) -> None:
    for line in proc.stdout:
        if CHAT.gen != gen:
            return
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        kind, parent = ev.get("type"), ev.get("parent_tool_use_id")
        if kind == "stream_event" and not parent:
            _on_stream(ev.get("event") or {})
        elif kind == "assistant":
            _on_assistant(ev.get("message") or {})
        elif kind == "user" and not parent:
            _on_results(ev.get("message") or {})
        elif kind == "system" and ev.get("subtype") == "init":
            CHAT.session = ev.get("session_id") or CHAT.session
            set_state("busy" if CHAT.state == "busy" else "ready")
        elif kind == "control_request":
            req = ev.get("request") or {}
            if req.get("subtype") == "can_use_tool":
                threading.Thread(target=_decide, args=(ev.get("request_id"), req, gen), daemon=True).start()
            else:
                _respond(ev.get("request_id"), {})
        elif kind == "result":
            CHAT.session = ev.get("session_id") or CHAT.session
            bad = bool(ev.get("is_error")) or ev.get("subtype") not in (None, "success")
            text = str(ev.get("result") or "")
            if bad and ("login" in text.lower() or "api key" in text.lower()):
                text += " Open a terminal, run claude and sign in with /login, then send again."
            meta = {"costUsd": ev.get("total_cost_usd")} if ev.get("total_cost_usd") is not None else {}
            publish({"type": "result", "ok": not bad, "text": text if bad else "", **({"meta": meta} if meta else {})})
            set_state("ready")
    if CHAT.gen != gen:
        return
    tail = " ".join(CHAT.stderr_tail[-3:]).strip()
    CHAT.proc = None
    _drop_token()
    publish({"type": "notice", "text": f"Claude Code stopped{': ' + tail if tail else '.'}"})
    set_state("exited")


def _drain(proc: subprocess.Popen, gen: int) -> None:
    for line in proc.stderr:
        if CHAT.gen != gen:
            return
        CHAT.stderr_tail.append(line.rstrip())
        del CHAT.stderr_tail[:-20]


def _drop_token() -> None:
    if CHAT.token:
        guard.revoke_run_token(CHAT.token)
        CHAT.token = ""
    if CHAT.files:
        agent_programs.remove_files(*CHAT.files)
        CHAT.files = ()


def start(mode: str = "ask", fresh: bool = False, port: int | None = None) -> dict:
    if mode not in MODES:
        raise ValueError("The mode is ask, auto-edits or plan.")
    found = agent_programs.usable("claude")
    if found.state != "runs" or not found.path:
        raise LookupError(agent_programs.said(found))
    if CHAT.running() and CHAT.mode == mode and not fresh:
        return CHAT.describe()
    if CHAT.proc is not None:
        stop(quiet=True)
    if fresh:
        CHAT.session = None
        with CHAT.lock:
            CHAT.log.clear()
        publish({"type": "reset"}, keep=False)
    CHAT.mode = mode
    url = agent_programs.mcp_url(port or terminal.note_port(None))
    _drop_token()
    CHAT.files = agent_programs.claude_files(port or terminal.note_port(None), NOTE)
    args = [found.path, "-p", "--input-format", "stream-json", "--output-format", "stream-json", "--verbose", "--include-partial-messages",
            "--permission-prompt-tool", "stdio", "--permission-mode", MODES[mode], "--mcp-config", str(CHAT.files[0]), "--strict-mcp-config",
            "--allowedTools", f"mcp__{agent_programs.SERVER}", "--append-system-prompt-file", str(CHAT.files[1])]
    if CHAT.session:
        args += ["--resume", CHAT.session]
    CHAT.gen += 1
    gen = CHAT.gen
    CHAT.stderr_tail.clear()
    CHAT.streamed.clear()
    set_state("starting")
    CHAT.token = guard.issue_run_token(agent_programs.SCOPE, "chat")
    env = agent_lookup.child_env(found.path, base=terminal.base_env(), extra={agent_programs.TOKEN_VAR: CHAT.token, agent_programs.MCP_URL_VAR: url}, shell_timeout=agent_programs.SHELL_WAIT)
    try:
        proc = subprocess.Popen(agent_programs.start_words(args), cwd=terminal.workdir(), env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, bufsize=1)
    except (OSError, LookupError) as exc:
        _drop_token()
        set_state("exited")
        raise RuntimeError(f"Claude Code could not start: {exc}")
    CHAT.proc = proc
    threading.Thread(target=_read, args=(proc, gen), name="chat-read", daemon=True).start()
    threading.Thread(target=_drain, args=(proc, gen), name="chat-err", daemon=True).start()
    _write({"type": "control_request", "request_id": "formmark-init", "request": {"subtype": "initialize", "hooks": None}})
    set_state("ready")
    return CHAT.describe()


def send(text: str) -> dict:
    if not CHAT.running():
        raise LookupError("Claude Code is not running in Chat: start it first.")
    if CHAT.state == "busy":
        raise BlockingIOError("Claude Code is still answering. Wait for it, or stop it first.")
    publish({"type": "user", "text": text})
    if not _write({"type": "user", "message": {"role": "user", "content": [{"type": "text", "text": text}]}, "parent_tool_use_id": None, "session_id": ""}):
        raise RuntimeError("Claude Code did not take the message.")
    set_state("busy")
    return CHAT.describe()


def stop(quiet: bool = False) -> dict:
    proc = CHAT.proc
    was_busy = CHAT.state == "busy"
    CHAT.gen += 1
    CHAT.proc = None
    _drop_token()
    for gate in list(CHAT.waiting.values()):
        gate["allow"] = False
        gate["event"].set()
    if proc is not None:
        try:
            proc.terminate()
            proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            proc.kill()
        except OSError:
            pass
    if was_busy:
        publish({"type": "result", "ok": False, "text": "Stopped."})
    if not quiet:
        publish({"type": "notice", "text": "Stopped."})
    set_state("stopped")
    return CHAT.describe()
