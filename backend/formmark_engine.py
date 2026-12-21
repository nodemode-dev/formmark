import json
import os
import sys

import engine_start

PORT_NAME = "engine.port"
KEPT_PORT_NAME = "window.port"


def resource_dir() -> str:
    return getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))


def selfcheck() -> int:
    info = {"python": sys.version.split()[0]}
    for name in ("fastapi", "uvicorn", "pydantic", "winpty" if os.name == "nt" else "ptyprocess"):
        try:
            module = __import__(name)
            info[name] = getattr(module, "__version__", "ok")
        except Exception as exc:
            info[name] = f"missing: {exc}"
    from app import __version__

    info["formmark"] = __version__
    info["dist_bundled"] = os.path.isdir(os.path.join(resource_dir(), "frontend_dist"))
    if getattr(sys, "frozen", False):
        info["window"] = "ok" if info["dist_bundled"] else "missing: the window (frontend_dist) was not packed"
        pack = os.path.join(resource_dir(), "skills", "formmark-driving", "SKILL.md")
        info["packs"] = "ok" if os.path.isfile(pack) else "missing: the skill packs were not packed"
    try:
        import importlib

        import app.main
        from app.automation import mcp
        from app.cmd import registry

        for path, _prefix in app.main.ROUTERS:
            importlib.import_module(path)
        info["app"] = "ok"
        info["routers"] = len(app.main.ROUTERS)
        info["commands"] = len(registry.catalogue())
        info["tools"] = len(mcp.tool_list())
        import pkgutil

        broken = []
        for module in pkgutil.walk_packages(app.__path__, "app."):
            try:
                importlib.import_module(module.name)
            except Exception as exc:
                broken.append(f"{module.name}: {exc}")
        info["modules"] = "missing: " + "; ".join(broken)[:800] if broken else "ok"
    except Exception as exc:
        info["app"] = f"failed: {exc!r}"
        print(json.dumps(info))
        return 1
    print(json.dumps(info))
    missing = [k for k, v in info.items() if isinstance(v, str) and v.startswith("missing")]
    return 1 if missing else 0


def watch_parent() -> None:
    from app.core import runtime

    watched = runtime.shell_pid()
    parent = os.getppid()
    if os.name != "posix" and not watched:
        return
    if not watched and parent <= 1:
        return
    import shutil
    import threading
    import time

    handle = None
    if runtime.WINDOWS:
        try:
            handle = runtime.open_process(watched, runtime.SYNCHRONIZE)
        except PermissionError:
            return

    def run() -> None:
        if handle is not None:
            while runtime._kernel().WaitForSingleObject(handle, 2000) == runtime.WAIT_TIMEOUT:
                pass
        elif watched:
            while runtime.alive(watched):
                time.sleep(2)
        else:
            while os.getppid() == parent:
                time.sleep(2)
        unpacked = getattr(sys, "_MEIPASS", "")
        if os.path.basename(unpacked).startswith("_MEI"):
            shutil.rmtree(unpacked, ignore_errors=True)
        os._exit(0)

    threading.Thread(target=run, name="formmark-parent-watch", daemon=True).start()


def run_cli(argv: list[str]) -> int:
    from app.automation import cli

    return cli.main(argv)


def kept_port(data, host: str) -> int:
    saved = data / KEPT_PORT_NAME
    try:
        text = saved.read_text(encoding="utf-8").strip() if saved.is_file() else ""
    except OSError:
        text = ""
    if not text.isdigit():
        return 0
    number = int(text)
    if number < 1024 or number > 65535 or port_taken(host, number):
        return 0
    return number


def announce_port(server, data, reuse: bool = False) -> None:
    import threading
    import time

    def run() -> None:
        for _ in range(600):
            if server.started and server.servers:
                break
            time.sleep(0.1)
        else:
            return
        try:
            port = server.servers[0].sockets[0].getsockname()[1]
            (data / PORT_NAME).write_text(json.dumps({"pid": os.getpid(), "port": port}), encoding="utf-8")
            if reuse:
                (data / KEPT_PORT_NAME).write_text(f"{port}\n", encoding="utf-8")
        except (OSError, IndexError):
            return

    threading.Thread(target=run, name="formmark-port-file", daemon=True).start()


START_FAILED = "formmark-start-error: "


def cannot_start(sentence: str, code: int) -> int:
    print(START_FAILED + " ".join(sentence.split()), file=sys.stderr, flush=True)
    return code


def port_taken(host: str, port: int) -> bool:
    import socket

    family = socket.AF_INET6 if ":" in host else socket.AF_INET
    trial = socket.socket(family, socket.SOCK_STREAM)
    try:
        if os.name != "nt":
            trial.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, True)
        trial.bind((host, port))
    except OSError:
        return True
    finally:
        trial.close()
    return False


def main() -> int:
    engine_start.prepare()
    if len(sys.argv) > 1 and not sys.argv[1].startswith("-"):
        return run_cli(sys.argv[1:])
    if len(sys.argv) > 1 and sys.argv[1] in ("--help", "-h", "--version"):
        return run_cli(sys.argv[1:])
    if "--selfcheck" in sys.argv:
        return selfcheck()
    from app.core import runtime

    runtime.apply_switches(sys.argv[1:])
    from app.core import config

    unwritable = "FormMark cannot write its data folder {} ({}). Make the folder writable, or start FormMark with --user-data-dir naming a folder you can write."
    try:
        data = config.data_dir()
    except OSError as err:
        return cannot_start(unwritable.format(err.filename or os.environ.get("FORMMARK_DATA_DIR", ""), err.strerror or err), 4)
    try:
        trial = data / f".writable-{os.getpid()}"
        trial.write_text("", encoding="utf-8")
        trial.unlink()
        ended = runtime.claim(data, runtime.shell_pid())
        if ended:
            sys.stderr.write(f"[formmark] ended engine process {ended}, left running by a window that had closed\n")
    except runtime.AlreadyRunning as err:
        return cannot_start(f"{err} Close that copy first, or start this one with --user-data-dir naming another folder.", 2)
    except OSError as err:
        return cannot_start(unwritable.format(data, err.strerror or err), 4)
    runtime.start_logging(data, "starting")
    starting = engine_start.watch_start("formmark")
    port = int(os.environ.get("FORMMARK_PORT", "0") or 0)
    host = os.environ.get("FORMMARK_HOST", "127.0.0.1")
    if port and port_taken(host, port):
        runtime.release(data)
        return cannot_start(f"Port {port} on {host} is held by another program, perhaps another FormMark. Close it, or set FORMMARK_PORT to a free port (0 lets the engine choose).", 3)
    reuse = port == 0
    if reuse:
        port = kept_port(data, host)
    watch_parent()
    bundled = os.path.join(resource_dir(), "frontend_dist")
    if os.path.isdir(bundled):
        os.environ.setdefault("FORMMARK_DIST", bundled)
    os.environ.setdefault("FORMMARK_DESKTOP", "1")
    try:
        import uvicorn

        from app.core import guard
        from app.main import app as fastapi_app
    except Exception as err:
        runtime.release(data)
        return cannot_start(f"The FormMark engine could not load ({type(err).__name__}: {err}). Reinstall FormMark.", 5)

    if guard.stdout_mode():
        print(guard.KEY_LINE + guard.WINDOW_KEY, flush=True)
    if host.strip().lower() not in guard.LOOPBACK:
        print("[formmark] warning: FORMMARK_HOST=%s makes the engine listen beyond this computer; it answers only requests whose Host is 127.0.0.1 or localhost" % host, file=sys.stderr, flush=True)
    server = uvicorn.Server(uvicorn.Config(fastapi_app, host=host, port=port, log_level="info"))
    announce_port(server, data, reuse)
    starting.set()
    try:
        server.run()
    finally:
        try:
            if json.loads((data / PORT_NAME).read_text(encoding="utf-8")).get("pid") == os.getpid():
                (data / PORT_NAME).unlink()
        except (OSError, ValueError, AttributeError):
            pass
        runtime.release(data)
    return 0 if server.started else 3


if __name__ == "__main__":
    import multiprocessing

    multiprocessing.freeze_support()
    sys.exit(main())
