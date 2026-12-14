import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

TOKEN_FILE = "agent.token"
PORT_FILE = "engine.port"
TIMEOUT = 300.0
PROBE = 1.5
LOOPBACK = ("127.0.0.1", "localhost", "::1")


class _Stay(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}), _Stay())


def _emit(out, text: str) -> None:
    out.write(text + "\n")
    out.flush()


def serve_headless() -> int:
    from app.automation.mcp import HEADLESS, Server

    out = sys.stdout
    sys.stdout = sys.stderr
    server = Server(HEADLESS)
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        reply = server.handle_text(line)
        if reply is not None:
            _emit(out, reply)
    return 0


class OtherFolder(RuntimeError):
    pass


def health(url: str) -> dict | None:
    try:
        with urllib.request.urlopen(url + "/api/health", timeout=PROBE) as res:
            found = json.loads(res.read().decode("utf-8"))
    except (OSError, ValueError):
        return None
    return found if isinstance(found, dict) and found.get("app") == "formmark" else None


def _answers(url: str) -> bool:
    return health(url) is not None


def same_folder(url: str) -> dict | None:
    from app.core import config

    found = health(url)
    if found is not None and found.get("data") and found["data"] != config.data_mark():
        raise OtherFolder("The FormMark engine at %s serves another data folder, not %s: stop that engine, or start one for this folder on a port of its own with FORMMARK_PORT, then try again." % (url, config.data_dir()))
    return found


RESTART = "The running FormMark engine started before its code last changed, so it still runs the old code: restart it (stop the app and start it again) to use the new code."


def engine_url(connect: str = "") -> str:
    from app.core import config

    if connect and connect != "auto":
        url = connect if "://" in connect else "http://" + connect
    elif os.environ.get("FORMMARK_URL"):
        url = os.environ["FORMMARK_URL"]
    else:
        try:
            port = int(json.loads((config.data_dir() / PORT_FILE).read_text(encoding="utf-8"))["port"])
        except (OSError, ValueError, KeyError, TypeError):
            port = int(os.environ.get("FORMMARK_PORT", "") or config.BACKEND_PORT)
        url = "http://127.0.0.1:%d" % port
    if (urllib.parse.urlsplit(url).hostname or "").lower() not in LOOPBACK:
        raise RuntimeError("The engine address must be 127.0.0.1 or localhost; the agent key is never sent elsewhere.")
    return url.rstrip("/")


def running_engine() -> str | None:
    try:
        url = engine_url()
    except RuntimeError:
        return None
    return url if _answers(url) else None


def agent_key() -> str:
    from app.core import config

    token = os.environ.get("FORMMARK_TOKEN", "")
    if token:
        return token
    try:
        return (config.data_dir() / TOKEN_FILE).read_text(encoding="utf-8").strip()
    except OSError:
        raise RuntimeError("Cannot read the agent key file in %s." % config.data_dir())


def _error(rid, code: int, message: str) -> str:
    return json.dumps({"jsonrpc": "2.0", "id": rid, "error": {"code": code, "message": message}})


def forward(url: str, token: str, text: str, version: str = "", agent: str = "") -> tuple[str | None, bool]:
    req = urllib.request.Request(url + "/mcp", data=text.encode("utf-8"), method="POST")
    req.add_header("Content-Type", "application/json")
    req.add_header("Accept", "application/json")
    req.add_header("X-FormMark-Token", token)
    if agent:
        req.add_header("X-FormMark-Agent", agent)
    if version:
        req.add_header("MCP-Protocol-Version", version)
    try:
        with _OPENER.open(req, timeout=TIMEOUT) as res:
            body = res.read().decode("utf-8")
            return (body or None), True
    except urllib.error.HTTPError as err:
        detail = err.read().decode("utf-8", "replace")
        return "HTTP %d: %s" % (err.code, detail[:300]), False
    except urllib.error.URLError as err:
        reason = getattr(err, "reason", err)
        refused = isinstance(reason, ConnectionRefusedError)
        return ("refused" if refused else "lost: %s" % reason), False
    except OSError as err:
        return "lost: %s" % err, False


def serve_bridge(connect: str = "") -> int:
    out = sys.stdout
    sys.stdout = sys.stderr
    version = ""
    agent = ""
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except ValueError:
            _emit(out, _error(None, -32700, "Parse error."))
            continue
        rid = msg.get("id") if isinstance(msg, dict) else None
        method = msg.get("method") if isinstance(msg, dict) else None
        try:
            url, token = engine_url(connect), agent_key()
        except RuntimeError as err:
            if rid is not None:
                _emit(out, _error(rid, -32603, "%s Start FormMark, then retry." % err))
            continue
        if method == "initialize" and isinstance(msg.get("params"), dict):
            params = msg["params"]
            version = str(params.get("protocolVersion", ""))
            info = params.get("clientInfo")
            if isinstance(info, dict) and isinstance(info.get("name"), str):
                agent = "".join(ch for ch in info["name"] if ch.isprintable())[:80]
        body, ok = forward(url, token, line, version, agent)
        if rid is None:
            continue
        if ok:
            if body:
                _emit(out, body)
            continue
        if body == "refused":
            _emit(out, _error(rid, -32603, "FormMark is not accepting connections at %s. Start the app, then retry; this call did not run." % url))
        elif body and body.startswith("lost"):
            note = "The reply was lost, so this call may have run. Read the project before sending it again." if method == "tools/call" else "The reply was lost."
            _emit(out, _error(rid, -32603, "%s (%s)" % (note, body)))
        else:
            _emit(out, _error(rid, -32603, body or "FormMark refused the call."))
    return 0
