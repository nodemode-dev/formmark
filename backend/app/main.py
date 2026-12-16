import asyncio
import base64
import hashlib
import importlib
import logging
import re
import mimetypes
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

from app.core import config, guard, runtime
from app.routers.live import hub
from app.services import consent, providers, terminal

mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("text/javascript", ".mjs")
mimetypes.add_type("text/css", ".css")

ROUTERS = [
    ("app.routers.system", "/api"),
    ("app.routers.live", "/api"),
    ("app.routers.commands", "/api/commands"),
    ("app.routers.doc", "/api"),
    ("app.routers.terminal", "/api"),
    ("app.routers.agents", "/api"),
    ("app.routers.chat", "/api/agent/claude"),
    ("app.routers.assistant", "/api"),
    ("app.routers.mcp", ""),
]


@asynccontextmanager
async def lifespan(_: FastAPI):
    data = config.data_dir()
    runtime.start_logging(data)
    guard.write_token(data)
    try:
        providers.start_keys()
    except providers.ProviderError as exc:
        logging.getLogger("formmark").warning("saved provider keys cannot be used: %s", exc)
    loop = asyncio.get_running_loop()
    hub.bind(loop)
    terminal.bind(loop)
    yield
    consent.withdraw_all()
    terminal.close_all()
    runtime.stop_logging()
    runtime.release(data)


def register(app: FastAPI) -> None:
    for path, prefix in ROUTERS:
        try:
            module = importlib.import_module(path)
        except ModuleNotFoundError as err:
            if err.name == path:
                continue
            raise
        app.include_router(module.router, prefix=prefix)


INLINE_SCRIPT = re.compile(r"<script(?![^>]*\bsrc=)[^>]*>(.*?)</script>", re.S)


def policy(html: str) -> str:
    hashes = ["'sha256-%s'" % base64.b64encode(hashlib.sha256(body.encode("utf-8")).digest()).decode("ascii") for body in INLINE_SCRIPT.findall(html)]
    port = config.BACKEND_PORT
    return "; ".join((
        "default-src 'self'",
        "script-src 'self' 'wasm-unsafe-eval' " + " ".join(hashes),
        "style-src-elem 'self' 'unsafe-inline'",
        "style-src-attr 'unsafe-inline'",
        "img-src 'self' data: blob:",
        "font-src 'self' data: blob:",
        "connect-src 'self' ws://127.0.0.1:%d ws://localhost:%d ipc: http://ipc.localhost" % (port, port),
        "worker-src 'self' blob:",
        "object-src 'none'",
        "base-uri 'none'",
        "form-action 'none'",
        "frame-ancestors 'none'",
    ))


class Frontend(StaticFiles):
    async def get_response(self, path, scope):
        response = await super().get_response(path, scope)
        target = getattr(response, "path", None)
        if target and os.path.basename(str(target)) == "index.html":
            html = Path(target).read_text(encoding="utf-8")
            return HTMLResponse(html, headers={"Cache-Control": "no-store", "Content-Security-Policy": policy(html)})
        return response


def create_app() -> FastAPI:
    open_docs = os.environ.get("FORMMARK_API_DOCS") == "1"
    app = FastAPI(
        title=config.APP_NAME,
        version=config.VERSION,
        lifespan=lifespan,
        docs_url="/docs" if open_docs else None,
        redoc_url=None,
        openapi_url="/openapi.json" if open_docs else None,
    )
    app.add_middleware(importlib.import_module("app.services.agent_feed").AgentFeed)
    app.add_middleware(CORSMiddleware, allow_origins=config.cors_origins(), allow_methods=["*"], allow_headers=["*"])
    app.add_middleware(guard.Guard, origins=config.allowed_origins())
    register(app)
    dist = config.dist_dir()
    if dist is not None:
        app.mount("/", Frontend(directory=str(dist), html=True), name="frontend")
    return app


app = create_app()
