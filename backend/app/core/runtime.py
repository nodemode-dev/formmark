import json
import logging
import os
import re
import signal
import socket
import subprocess
import sys
import time
from logging.handlers import RotatingFileHandler
from pathlib import Path

LOG_NAME = "formmark-engine.log"
LOCK_NAME = "engine.lock"
PORT_NAME = "engine.port"
STEADY_NAME = "window-port.txt"
LOG_BYTES = 1_048_576
LOG_KEEP = 3
STARTED = time.time()
SHELL_ENV = "FORMMARK_SHELL_PID"
WINDOWS = sys.platform == "win32"
SYNCHRONIZE = 0x00100000
QUERY_LIMITED = 0x1000
WAIT_TIMEOUT = 0x102
ACCESS_DENIED = 5
NO_WINDOW = 0x08000000
FILETIME_EPOCH = 116_444_736_000_000_000
END_WAIT = 5.0
SLACK = 3.0
OLD_SLACK = 180.0
FREE, BUSY, LEFTOVER = "free", "busy", "leftover"
_FORMAT = "%(asctime)s %(levelname)s %(name)s %(message)s"
_LOGGERS = ("formmark", "uvicorn", "uvicorn.error", "uvicorn.access")


_SECRET = re.compile(r"(token=)[^&\s\"']+")


class Redact(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        text = record.getMessage()
        if "token=" in text:
            record.msg, record.args = _SECRET.sub(r"\1[hidden]", text), ()
        return True


class AlreadyRunning(RuntimeError):
    pass


def apply_switches(argv: list[str]) -> list[str]:
    rest: list[str] = []
    items = list(argv)
    valued = {"--user-data-dir": "FORMMARK_DATA_DIR", "--port": "FORMMARK_PORT", "--log-level": "FORMMARK_LOG_LEVEL"}
    flags = {"--portable": ("FORMMARK_PORTABLE", "1")}
    i = 0
    while i < len(items):
        arg = items[i]
        name, eq, value = arg.partition("=")
        if name in valued:
            if not eq:
                i += 1
                value = items[i] if i < len(items) else ""
            if value:
                os.environ[valued[name]] = value
        elif arg in flags:
            os.environ[flags[arg][0]] = flags[arg][1]
        else:
            rest.append(arg)
        i += 1
    return rest


def free_port(port: int = 0) -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        if port and not WINDOWS:
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        probe.bind(("127.0.0.1", port))
        return probe.getsockname()[1]


def steady_port(data: Path) -> int:
    kept = data / STEADY_NAME
    try:
        port = int(kept.read_text(encoding="utf-8"))
        if 1024 <= port <= 65535:
            return free_port(port)
    except (OSError, ValueError):
        pass
    port = free_port()
    try:
        kept.write_text(str(port), encoding="utf-8")
    except OSError:
        pass
    return port


def log_path(data: Path) -> Path:
    folder = data / "Logs"
    folder.mkdir(parents=True, exist_ok=True)
    return folder / LOG_NAME


def start_logging(data: Path, word: str = "started") -> Path:
    stop_logging()
    path = log_path(data)
    try:
        size = int(os.environ.get("FORMMARK_LOG_BYTES", "") or LOG_BYTES)
    except ValueError:
        size = LOG_BYTES
    level = getattr(logging, os.environ.get("FORMMARK_LOG_LEVEL", "INFO").upper(), logging.INFO)
    handler = RotatingFileHandler(path, maxBytes=max(size, 1024), backupCount=LOG_KEEP, encoding="utf-8")
    handler.setFormatter(logging.Formatter(_FORMAT))
    handler.addFilter(Redact())
    handler.set_name("formmark-file")
    for name in _LOGGERS:
        log = logging.getLogger(name)
        log.addHandler(handler)
        if name == "formmark" or log.level == logging.NOTSET or log.level > level:
            log.setLevel(level)
    logging.getLogger("formmark").info("engine %s, pid %s, data folder %s", word, os.getpid(), data)
    return path


def stop_logging() -> None:
    for name in _LOGGERS:
        log = logging.getLogger(name)
        for handler in list(log.handlers):
            if handler.get_name() == "formmark-file":
                log.removeHandler(handler)
                handler.close()


def _kernel():
    import ctypes

    lib = ctypes.WinDLL("kernel32", use_last_error=True)
    lib.OpenProcess.restype = ctypes.c_void_p
    lib.OpenProcess.argtypes = (ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32)
    lib.WaitForSingleObject.restype = ctypes.c_uint32
    lib.WaitForSingleObject.argtypes = (ctypes.c_void_p, ctypes.c_uint32)
    lib.CloseHandle.restype = ctypes.c_int
    lib.CloseHandle.argtypes = (ctypes.c_void_p,)
    lib.GetProcessTimes.restype = ctypes.c_int
    lib.GetProcessTimes.argtypes = (ctypes.c_void_p,) + (ctypes.POINTER(ctypes.c_uint64),) * 4
    return lib


def open_process(pid: int, access: int):
    import ctypes

    handle = _kernel().OpenProcess(access, 0, pid)
    if handle:
        return handle
    if ctypes.get_last_error() == ACCESS_DENIED:
        raise PermissionError(pid)
    return None


def _alive_windows(pid: int) -> bool:
    try:
        handle = open_process(pid, SYNCHRONIZE)
    except PermissionError:
        return True
    if handle is None:
        return False
    try:
        return _kernel().WaitForSingleObject(handle, 0) == WAIT_TIMEOUT
    finally:
        _kernel().CloseHandle(handle)


def _created_windows(pid: int) -> float:
    import ctypes

    try:
        handle = open_process(pid, QUERY_LIMITED)
    except PermissionError:
        return 0.0
    if handle is None:
        return 0.0
    try:
        times = [ctypes.c_uint64(0) for _ in range(4)]
        if not _kernel().GetProcessTimes(handle, *[ctypes.byref(item) for item in times]):
            return 0.0
        return (times[0].value - FILETIME_EPOCH) / 10_000_000
    finally:
        _kernel().CloseHandle(handle)


def _alive_posix(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    try:
        with open(f"/proc/{pid}/stat") as stat:
            return stat.read().rpartition(")")[2].split()[0] != "Z"
    except (OSError, IndexError):
        return True


def _created_posix(pid: int) -> float:
    try:
        with open(f"/proc/{pid}/stat") as stat:
            ticks = int(stat.read().rpartition(")")[2].split()[19])
        with open("/proc/stat") as stat:
            boot = int(next(line for line in stat if line.startswith("btime")).split()[1])
        return boot + ticks / os.sysconf("SC_CLK_TCK")
    except (OSError, IndexError, ValueError, StopIteration):
        pass
    found = subprocess.run(["ps", "-o", "etime=", "-p", str(pid)], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                           stderr=subprocess.DEVNULL, timeout=END_WAIT, check=False)
    days, _, clock = found.stdout.decode("ascii", "replace").strip().rpartition("-")
    try:
        parts = [int(part) for part in clock.split(":")]
    except ValueError:
        return 0.0
    if not 2 <= len(parts) <= 3:
        return 0.0
    seconds = 0
    for part in parts:
        seconds = seconds * 60 + part
    return time.time() - seconds - int(days or 0) * 86400


def alive(pid: int) -> bool:
    if pid <= 0:
        return False
    return _alive_windows(pid) if WINDOWS else _alive_posix(pid)


def created(pid: int) -> float:
    if pid <= 0:
        return 0.0
    try:
        return _created_windows(pid) if WINDOWS else _created_posix(pid)
    except (OSError, ValueError, subprocess.SubprocessError):
        return 0.0


def _moment(value) -> float:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0 else 0.0


def _number(value) -> int:
    return value if isinstance(value, int) and not isinstance(value, bool) and value > 0 else 0


def same(pid: int, born: float) -> bool:
    seen = created(pid)
    return alive(pid) and (not born or (seen > 0 and abs(seen - born) <= SLACK))


def _gone_by(pid: int, seconds: float) -> bool:
    until = time.monotonic() + seconds
    while alive(pid):
        if time.monotonic() >= until:
            return False
        time.sleep(0.1)
    return True


def end(pid: int) -> bool:
    try:
        if WINDOWS:
            subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, creationflags=NO_WINDOW, timeout=END_WAIT * 2, check=False)
        else:
            os.kill(pid, signal.SIGTERM)
        if _gone_by(pid, END_WAIT):
            return True
        if not WINDOWS:
            os.kill(pid, signal.SIGKILL)
    except (OSError, subprocess.SubprocessError):
        pass
    return _gone_by(pid, END_WAIT)


def holder(lock: dict, shelled: bool) -> str:
    pid = _number(lock.get("pid"))
    if not pid or pid == os.getpid() or not alive(pid):
        return FREE
    born, started, seen = _moment(lock.get("born")), _moment(lock.get("started")), created(pid)
    if born:
        if not same(pid, born):
            return FREE
    elif started:
        if not seen or not -SLACK <= started - seen <= OLD_SLACK:
            return FREE
    else:
        return BUSY
    if "shell" not in lock:
        return LEFTOVER if shelled else BUSY
    shell = _number(lock.get("shell"))
    if not shell:
        return BUSY
    return BUSY if same(shell, _moment(lock.get("shellBorn"))) else LEFTOVER


def shell_pid() -> int:
    raw = os.environ.get(SHELL_ENV, "").strip()
    return int(raw) if raw.isascii() and raw.isdigit() else 0


def claim(data: Path, shell: int = 0) -> int:
    path = data / LOCK_NAME
    try:
        lock = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        lock = {}
    lock = lock if isinstance(lock, dict) else {}
    held = _number(lock.get("pid"))
    state = holder(lock, shell > 0)
    if state == BUSY:
        raise AlreadyRunning(f"FormMark is already running on {data} (engine process {held}).")
    if state == LEFTOVER and not end(held):
        raise AlreadyRunning(f"FormMark could not stop an engine that was left running on {data} (engine process {held}).")
    record = {"pid": os.getpid(), "started": int(STARTED), "born": created(os.getpid()), "shell": shell, "shellBorn": created(shell)}
    fresh = path.with_name(f"{LOCK_NAME}.{os.getpid()}")
    fresh.write_text(json.dumps(record), encoding="utf-8")
    os.replace(fresh, path)
    return held if state == LEFTOVER else 0


def release(data: Path) -> None:
    for name in (LOCK_NAME, PORT_NAME):
        held = data / name
        try:
            if int(json.loads(held.read_text()).get("pid", 0)) == os.getpid():
                held.unlink()
        except (OSError, ValueError, AttributeError):
            pass


CODE_LOOK_EVERY = 2.0
_code = {"looked": 0.0, "newer": False}


def code_changed() -> bool:
    if getattr(sys, "frozen", False):
        return False
    now = time.time()
    if now - _code["looked"] < CODE_LOOK_EVERY:
        return _code["newer"]
    _code["looked"] = now
    backend = Path(__file__).resolve().parents[2]
    newest = 0.0
    for path in [*backend.glob("*.py"), *(backend / "app").rglob("*.py")]:
        try:
            newest = max(newest, path.stat().st_mtime)
        except OSError:
            continue
    _code["newer"] = newest > STARTED
    return _code["newer"]
