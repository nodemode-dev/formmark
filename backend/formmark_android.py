import importlib
import logging
import os
import threading
import time
from pathlib import Path

START_LIMIT = 90.0
_HELD: dict = {}


def _staged(name: str) -> Path | None:
    try:
        return Path(importlib.import_module(name).__file__).resolve().parent
    except (ImportError, TypeError):
        return None


def _environment(home: str, native: str) -> Path:
    demos = _staged("formmark_demo")
    if demos is not None:
        os.environ["FORMMARK_DEMOS"] = str(demos)
    data = Path(home) / "FormMark"
    data.mkdir(parents=True, exist_ok=True)
    os.environ["HOME"] = home
    os.environ["FORMMARK_DATA_DIR"] = str(data)
    os.environ["FORMMARK_PLATFORM"] = "android"
    os.environ["FORMMARK_DESKTOP"] = "1"
    os.environ["FORMMARK_WINDOW_KEY_STDOUT"] = "1"
    os.environ.setdefault("TMPDIR", str(Path(home) / "tmp"))
    Path(os.environ["TMPDIR"]).mkdir(parents=True, exist_ok=True)
    dist = _staged("formmark_dist")
    if dist is not None and (dist / "index.html").is_file():
        os.environ["FORMMARK_DIST"] = str(dist)
    program = Path(native) / "libttfautohint.so" if native else None
    if program is not None and program.is_file():
        os.environ["FORMMARK_TTFAUTOHINT"] = str(program)
    return data


def start(home: str, native: str, secrets_key) -> str:
    if _HELD.get("address"):
        return _HELD["address"]
    data = _environment(home, native)
    from app.core import runtime

    port = runtime.steady_port(data)
    os.environ["FORMMARK_PORT"] = str(port)
    from app.services import providers

    providers.use_android_key(bytes(secrets_key))

    import uvicorn

    from app.core import guard
    from app.main import app

    log = logging.getLogger("formmark")
    runtime.claim(data)
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, loop="asyncio", http="h11", ws="wsproto",
                                           lifespan="on", log_level="info", access_log=False))
    failure: list[BaseException] = []

    def serve() -> None:
        try:
            server.run()
        except BaseException as err:
            failure.append(err)
            log.exception("the engine stopped on an error")
        finally:
            runtime.release(data)

    thread = threading.Thread(target=serve, name="formmark-engine", daemon=True)
    thread.start()
    deadline = time.monotonic() + START_LIMIT
    while not server.started:
        if failure or not thread.is_alive():
            raise RuntimeError(f"the engine stopped before it served: {failure[0] if failure else 'no reason given'}")
        if time.monotonic() > deadline:
            raise RuntimeError(f"the engine did not start within {int(START_LIMIT)} seconds")
        time.sleep(0.05)
    log.info("android engine serving on 127.0.0.1:%s with data in %s", port, data)
    _HELD.update(server=server, thread=thread, data=data, address=f"http://127.0.0.1:{port}\n{guard.WINDOW_KEY}")
    return _HELD["address"]


def window_script() -> str:
    if not _HELD.get("address"):
        return ""
    from app.services import window_store

    return window_store.script(_HELD["data"], _HELD["address"].split("\n", 1)[0])


def alive() -> bool:
    thread = _HELD.get("thread")
    server = _HELD.get("server")
    return bool(thread and thread.is_alive() and server and not server.should_exit)


def stop() -> None:
    server = _HELD.get("server")
    thread = _HELD.get("thread")
    if server is not None:
        server.should_exit = True
    if thread is not None:
        thread.join(10)
    _HELD.clear()
