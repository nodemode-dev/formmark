import os
import re
import shutil
from pathlib import Path

BATCH_ENDINGS = (".cmd", ".bat")
NEVER_SAFE = re.compile(r'["%^!\r\n\x00]')
SAFE_QUOTED = re.compile(r"[&|<>()]")
SHIM_TARGET = re.compile(r'"%~?dp0%?\\?([^"%]+\.(?:[cm]?js|exe))"\s+%\*', re.IGNORECASE)


class Unsafe(Exception):
    pass


def shim_target(path: str, env: dict | None = None) -> list[str] | None:
    try:
        text = Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    found = SHIM_TARGET.search(text)
    if not found:
        return None
    folder = Path(path).parent
    script = folder / found.group(1).replace("\\", os.sep)
    if not script.is_file():
        return None
    if script.suffix.lower() == ".exe":
        return [str(script)]
    beside = folder / "node.exe"
    node = str(beside) if beside.is_file() else shutil.which("node", path=(env if env is not None else os.environ).get("PATH"))
    return [node, str(script)] if node else None


def windows_words(words: list[str], env: dict | None = None) -> list[str]:
    if not words or not str(words[0]).lower().endswith(BATCH_ENDINGS):
        return words
    direct = shim_target(str(words[0]), env)
    if direct:
        return [*direct, *words[1:]]
    for word in (str(w) for w in words[1:]):
        if NEVER_SAFE.search(word) or (SAFE_QUOTED.search(word) and " " not in word and "\t" not in word):
            raise Unsafe(f"{Path(str(words[0])).name} is a batch file, and the command interpreter would read part of {word[:60]!r} as its own syntax, so it was not started; install the program so that it is not a batch file, or type the message into the program once it runs")
    interpreter = (env if env is not None else os.environ).get("COMSPEC") or "cmd.exe"
    return [interpreter, "/d", "/v:off", "/c", "call", *[str(w) for w in words]]
