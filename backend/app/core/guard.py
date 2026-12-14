import contextvars
import hmac
import json
import os
import secrets
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

LOOPBACK = {"127.0.0.1", "localhost", "::1"}
HEADER = "x-formmark-token"
AGENT_FILE = "agent.token"
OLD_FILE = "session.token"
CLAIM_PATH = "/api/window/key"
CLAIM_ENV = "FORMMARK_WINDOW_CLAIM"
CLAIM_HEADER = "x-formmark-claim"
CLAIM_SECRET = os.environ.pop(CLAIM_ENV, "")
OPEN_PATHS = {"/api/health"}
WINDOW_KEY = secrets.token_urlsafe(32)
AGENT_KEY = secrets.token_urlsafe(32)
AGENT_SCOPE = ("/mcp",)
AGENT_CALLER = "agent"
KEY_ENV = "FORMMARK_WINDOW_KEY_STDOUT"
KEY_LINE = "formmark-window-key: "
PAGE = {"given": False, "withheld": 0}
RUN_TOKENS: dict[str, tuple[tuple[str, ...], str]] = {}
CALLER = contextvars.ContextVar("formmark_caller", default="")
SCOPED = "This key is an agent's and is good only for /mcp; the window's routes answer the FormMark window alone"


def stdout_mode() -> bool:
    return os.environ.get(KEY_ENV) == "1"


def page_token() -> str | None:
    if stdout_mode() or PAGE["given"]:
        PAGE["withheld"] += 1
        return None
    PAGE["given"] = True
    return WINDOW_KEY


def write_token(data: Path) -> Path:
    path = data / AGENT_FILE
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(AGENT_KEY)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
    try:
        (data / OLD_FILE).unlink()
    except OSError:
        pass
    return path


def needs_token(path: str) -> bool:
    if path in OPEN_PATHS:
        return False
    return path == "/api" or path.startswith("/api/") or path == "/mcp" or path.startswith("/mcp/")


def _host_of(value: str) -> str:
    value = value.strip().lower()
    if value.startswith("["):
        return value[1:].split("]", 1)[0]
    return value.rsplit(":", 1)[0] if value.count(":") == 1 else value


def _origin_key(value: str) -> tuple[str, str, int | None] | None:
    try:
        parts = urlsplit(value.strip())
        port = parts.port
    except ValueError:
        return None
    if not parts.scheme or not parts.hostname:
        return None
    if port is None:
        port = {"http": 80, "https": 443}.get(parts.scheme)
    return parts.scheme.lower(), parts.hostname.lower(), port


def _same(given: str | None, key: str | None = None) -> bool:
    return bool(given) and hmac.compare_digest(given.encode("utf-8"), (key or WINDOW_KEY).encode("utf-8"))


def _within(path: str, prefixes: tuple[str, ...]) -> bool:
    return any(path == p or path.startswith(p + "/") for p in prefixes)


def issue_run_token(prefixes: tuple[str, ...], label: str = "") -> str:
    token = secrets.token_urlsafe(24)
    RUN_TOKENS[token] = (prefixes, label)
    return token


def revoke_run_token(token: str) -> None:
    RUN_TOKENS.pop(token, None)


def _run_entry(given: str | None) -> tuple[tuple[str, ...], str] | None:
    if not given:
        return None
    for token, entry in list(RUN_TOKENS.items()):
        if hmac.compare_digest(given.encode("utf-8"), token.encode("utf-8")):
            return entry
    return None


def is_run_token(given: str | None) -> bool:
    return _run_entry(given) is not None


class Guard:
    def __init__(self, app, origins: list[str]) -> None:
        self.app = app
        self.allowed = {key for key in (_origin_key(o) for o in origins) if key is not None}

    def origin_ok(self, headers: dict[str, str]) -> bool:
        host = headers.get("host", "")
        if _host_of(host) not in LOOPBACK:
            return False
        origin = headers.get("origin")
        if origin is None:
            return headers.get("sec-fetch-site", "").strip().lower() != "cross-site"
        key = _origin_key(origin)
        if key is None:
            return False
        if key in self.allowed:
            return True
        own = _origin_key(f"{key[0]}://{host}")
        return key[0] == "http" and own is not None and own == key

    def token_ok(self, scope, headers: dict[str, str]) -> bool:
        if scope["type"] == "http" and scope.get("method") == "OPTIONS":
            return True
        path = scope.get("path", "")
        if path == CLAIM_PATH:
            return scope["type"] == "http" and not headers.get(HEADER) and bool(CLAIM_SECRET) and _same(headers.get(CLAIM_HEADER), CLAIM_SECRET)
        if _same(headers.get(HEADER)):
            return True
        if scope["type"] == "http" and _same(headers.get(HEADER), AGENT_KEY):
            if _within(path, AGENT_SCOPE):
                scope["formmark_caller"] = AGENT_CALLER
                return True
            return False
        entry = _run_entry(headers.get(HEADER)) if scope["type"] == "http" else None
        if entry is not None:
            if _within(path, entry[0]):
                scope["formmark_caller"] = "tab:" + entry[1]
                return True
            return False
        if scope["type"] == "websocket":
            query = parse_qs(scope.get("query_string", b"").decode("latin-1"))
            return _same((query.get("token") or [None])[0])
        return False

    async def deny(self, scope, send, status: int, code: int, detail: str) -> None:
        if scope["type"] == "websocket":
            await send({"type": "websocket.close", "code": code})
            return
        body = json.dumps({"detail": detail}).encode("utf-8")
        await send({"type": "http.response.start", "status": status, "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]})
        await send({"type": "http.response.body", "body": body})

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] not in ("http", "websocket"):
            await self.app(scope, receive, send)
            return
        headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope.get("headers", [])}
        if not self.origin_ok(headers):
            await self.deny(scope, send, 403, 4403, "FormMark answers this computer's own window and agents only")
            return
        if needs_token(scope.get("path", "")) and not self.token_ok(scope, headers):
            if is_run_token(headers.get(HEADER)):
                await self.deny(scope, send, 403, 4403, "This token is an agent tab's and is good only for its own routes")
                return
            if _same(headers.get(HEADER), AGENT_KEY):
                await self.deny(scope, send, 403, 4403, SCOPED)
                return
            await self.deny(scope, send, 401, 4401, "A valid X-FormMark-Token is required")
            return
        mark = CALLER.set(scope.get("formmark_caller", ""))
        try:
            await self.app(scope, receive, send)
        finally:
            CALLER.reset(mark)
