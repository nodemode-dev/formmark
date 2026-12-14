import os
import shutil
import sys
from pathlib import Path

from fontTools.ttLib import TTFont

MARK = "FormMark test "


def fonts_dir() -> Path:
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Fonts"
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "Microsoft" / "Windows" / "Fonts"
    return Path(os.environ.get("XDG_DATA_HOME", str(Path.home() / ".local" / "share"))) / "fonts"


def _title(path: Path) -> str:
    f = TTFont(path, lazy=True)
    return f["name"].getDebugName(4) or path.stem


def install(path: Path) -> dict:
    if path.suffix.lower() not in (".otf", ".ttf"):
        raise ValueError("Only OTF and TTF fonts install.")
    folder = fonts_dir()
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / ("formmark-test-" + path.name)
    shutil.copy2(path, target)
    if sys.platform == "win32":
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows NT\CurrentVersion\Fonts", 0, winreg.KEY_SET_VALUE) as key:
            winreg.SetValueEx(key, MARK + _title(target), 0, winreg.REG_SZ, str(target))
    return {"installed": str(target), "name": _title(target)}


def installed() -> list:
    folder = fonts_dir()
    return sorted(str(p) for p in folder.glob("formmark-test-*")) if folder.is_dir() else []


def remove(path: str = "") -> dict:
    gone = []
    for p in installed():
        if path and Path(p).name != Path(path).name and p != path:
            continue
        if sys.platform == "win32":
            import winreg

            try:
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows NT\CurrentVersion\Fonts", 0, winreg.KEY_SET_VALUE) as key:
                    winreg.DeleteValue(key, MARK + _title(Path(p)))
            except OSError:
                pass
        Path(p).unlink(missing_ok=True)
        gone.append(p)
    return {"removed": gone}
