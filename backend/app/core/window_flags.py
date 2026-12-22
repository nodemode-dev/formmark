"""Yes-or-no marks the window keeps in the data folder, so they hold whatever port the engine gets."""
import json
import os
import tempfile
import threading

from app.core import config

FILE_NAME = "window-flags.json"
NAMES = ("dockTourSeen",)
_lock = threading.Lock()


def read() -> dict:
    try:
        kept = json.loads((config.data_dir() / FILE_NAME).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        kept = {}
    kept = kept if isinstance(kept, dict) else {}
    return {name: kept.get(name) is True for name in NAMES}


def write(changes: dict) -> dict:
    with _lock:
        now = {**read(), **{k: v for k, v in changes.items() if k in NAMES and isinstance(v, bool)}}
        folder = config.data_dir()
        fd, temp = tempfile.mkstemp(dir=folder, prefix=".flags-", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(now, f)
            os.replace(temp, folder / FILE_NAME)
        except BaseException:
            os.unlink(temp)
            raise
        return now
