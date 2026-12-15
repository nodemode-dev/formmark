import os
import sys
from pathlib import Path

from app import __version__

APP_ID = "formmark"
APP_NAME = "FormMark"
VERSION = __version__
FRONTEND_PORT = 5440
BACKEND_PORT = 8440
BACKEND_DIR = Path(__file__).resolve().parents[2]
REPO_DIR = BACKEND_DIR.parent
PACKS_DIR = Path(getattr(sys, "_MEIPASS", BACKEND_DIR)) / "skills" if getattr(sys, "frozen", False) else REPO_DIR / "skills"
DEMOS_DIR = Path(getattr(sys, "_MEIPASS", BACKEND_DIR)) / "demo" if getattr(sys, "frozen", False) else Path(os.environ.get("FORMMARK_DEMOS") or REPO_DIR / "assets" / "demo")


def _load_env_file() -> None:
    env_file = BACKEND_DIR / ".env"
    if not env_file.is_file():
        return
    for entry in env_file.read_text(encoding="utf-8").splitlines():
        entry = entry.strip()
        if not entry or entry.startswith("#") or "=" not in entry:
            continue
        key, _, value = entry.partition("=")
        key, value = key.strip(), value.strip()
        if key and value:
            os.environ.setdefault(key, value)


_load_env_file()


def _ensure(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    return path


def portable_dir() -> Path | None:
    frozen = getattr(sys, "frozen", False)
    beside = Path(sys.executable).resolve().parent if frozen else BACKEND_DIR
    marker = frozen and any((beside / name).is_file() for name in ("portable", "portable.txt"))
    if os.environ.get("FORMMARK_PORTABLE") == "1" or marker:
        return beside / "FormMarkData"
    return None


def platform_data_dir() -> Path:
    home = Path.home()
    if sys.platform == "darwin":
        return home / "Library" / "Application Support" / "FormMark"
    if sys.platform.startswith("win"):
        return Path(os.environ.get("APPDATA") or home / "AppData" / "Roaming") / "FormMark"
    base = Path(os.environ.get("XDG_DATA_HOME") or ".")
    return (base if base.is_absolute() else home / ".local" / "share") / "FormMark"


def data_dir() -> Path:
    raw = os.environ.get("FORMMARK_DATA_DIR")
    if raw:
        return _ensure(Path(raw).expanduser())
    portable = portable_dir()
    if portable:
        return _ensure(portable)
    return _ensure(platform_data_dir())


def data_mark() -> str:
    import hashlib

    return hashlib.sha256(str(data_dir().resolve()).encode("utf-8")).hexdigest()[:16]


def data_dir_source() -> str:
    if os.environ.get("FORMMARK_DATA_DIR"):
        return "override"
    return "portable" if portable_dir() else "default"


def dist_dir() -> Path | None:
    raw = os.environ.get("FORMMARK_DIST")
    folder = Path(raw).expanduser() if raw else REPO_DIR / "frontend" / "dist"
    return folder if (folder / "index.html").is_file() else None


def is_desktop() -> bool:
    return os.environ.get("FORMMARK_DESKTOP") == "1"


def on_android() -> bool:
    return os.environ.get("FORMMARK_PLATFORM") == "android"


def not_on_android(what: str, instead: str = "") -> str:
    return f"{what} is not available in FormMark for Android." + (f" {instead}" if instead else "")


def cors_origins() -> list[str]:
    raw = os.environ.get("FORMMARK_CORS_ORIGINS")
    if raw:
        return [item.strip() for item in raw.split(",") if item.strip()]
    return [f"http://localhost:{FRONTEND_PORT}", f"http://127.0.0.1:{FRONTEND_PORT}"]


def allowed_origins() -> list[str]:
    preview = FRONTEND_PORT + 1
    return [
        *cors_origins(),
        f"http://localhost:{preview}",
        f"http://127.0.0.1:{preview}",
        f"http://127.0.0.1:{BACKEND_PORT}",
        "tauri://localhost",
        "http://tauri.localhost",
    ]
