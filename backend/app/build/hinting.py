import contextlib
import hashlib
import importlib.util
import io
import json
import os
import platform
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
from pathlib import Path

from app.core import config

RECORD = Path(__file__).resolve().parent.parent / "data" / "ttfautohint-licence.json"
TIMEOUT = 120


def record() -> dict:
    try:
        return json.loads(RECORD.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"targets": {}, "files": []}


def triple() -> str:
    machine = platform.machine().lower()
    if config.on_android():
        return "aarch64-linux-android"
    if sys.platform == "darwin":
        return ("aarch64" if machine in ("arm64", "aarch64") else "x86_64") + "-apple-darwin"
    if sys.platform == "win32":
        return "x86_64-pc-windows-msvc"
    return "x86_64-unknown-linux-gnu"


def _home() -> Path:
    return Path(config.data_dir()) / "bin" / "ttfautohint"


def _sha(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _packed() -> Path | None:
    given = os.environ.get("FORMMARK_TTFAUTOHINT")
    return Path(given) if given and Path(given).is_file() else None


def ttfautohint_path() -> Path | None:
    if config.on_android():
        return _packed()
    rec = record()
    target = rec.get("targets", {}).get(triple())
    if not target:
        return None
    folder = _home() / rec["release"] / target["folder"]
    files = [f for f in rec.get("files", []) if f["triple"] == triple()]
    if not files or not all((folder / f["path"]).is_file() and _sha(folder / f["path"]) == f["sha256"] for f in files):
        return None
    return folder / target["program"]


def status() -> dict:
    rec = record()
    t = triple()
    android = config.on_android()
    out = {
        "otfautohint": {"available": _has_afdko() if android else shutil.which("otfautohint", path=str(Path(sys.executable).parent)) is not None or _has_afdko(), "licence": "Apache-2.0"},
        "ttfautohint": {"available": ttfautohint_path() is not None, "downloadable": not android and t in rec.get("targets", {}), "release": rec.get("release"), "licence": rec.get("licence"), "triple": t},
    }
    if android and not out["otfautohint"]["available"]:
        out["otfautohint"]["note"] = config.not_on_android("PostScript (CFF) hinting", "TrueType hinting works when this build carries ttfautohint.")
    if android and not out["ttfautohint"]["available"]:
        out["ttfautohint"]["note"] = config.not_on_android("TrueType hinting", "This build of the app was made without ttfautohint.")
    return out


def _has_afdko() -> bool:
    try:
        return importlib.util.find_spec("afdko.otfautohint") is not None
    except Exception:
        return False


def download_ttfautohint(progress=None) -> Path:
    if config.on_android():
        raise RuntimeError("Android runs no program downloaded after install; FormMark for Android carries ttfautohint in the app when its build includes it.")
    rec = record()
    t = triple()
    target = rec.get("targets", {}).get(t)
    if not target:
        raise RuntimeError("No ttfautohint build is published for %s yet." % t)
    url = rec["url"].format(archive=target["archive"])
    if progress:
        progress("Downloading ttfautohint %s" % rec["release"])
    with urllib.request.urlopen(url, timeout=TIMEOUT) as r:
        raw = r.read()
    dest = _home() / rec["release"]
    with tempfile.TemporaryDirectory() as tmp:
        with tarfile.open(fileobj=io.BytesIO(raw), mode="r:gz") as tar:
            tar.extractall(tmp, filter="data")
        files = [f for f in rec["files"] if f["triple"] == t]
        src = Path(tmp) / target["folder"]
        for f in files:
            if _sha(src / f["path"]) != f["sha256"]:
                raise RuntimeError("The downloaded %s does not match FormMark's record, so it was not used." % f["path"])
        shutil.rmtree(dest / target["folder"], ignore_errors=True)
        dest.mkdir(parents=True, exist_ok=True)
        shutil.copytree(src, dest / target["folder"])
    prog = dest / target["folder"] / target["program"]
    if os.name != "nt":
        prog.chmod(0o755)
    return prog


def hint_otf(path: Path) -> str:
    if not _has_afdko():
        raise RuntimeError(config.not_on_android("PostScript (CFF) hinting") if config.on_android() else "otfautohint (afdko) is missing from this install; run ./formmark install.")
    from afdko.otfautohint.__main__ import main as otfautohint

    out = path.with_suffix(".hinted.otf")
    log = io.StringIO()
    try:
        with contextlib.redirect_stdout(log), contextlib.redirect_stderr(log):
            code = otfautohint(["-o", str(out), str(path)])
    except SystemExit as exc:
        code = exc.code
    if code not in (None, 0) or not out.is_file():
        raise RuntimeError("otfautohint failed: %s" % log.getvalue().strip()[-400:])
    os.replace(out, path)
    return "otfautohint"


def hint_ttf(path: Path, download: bool = False, progress=None) -> str:
    prog = ttfautohint_path()
    if prog is None and config.on_android():
        raise RuntimeError(config.not_on_android("TrueType hinting", "This build of the app was made without ttfautohint."))
    if prog is None and download:
        prog = download_ttfautohint(progress)
    if prog is None:
        raise RuntimeError("ttfautohint is not on this computer; build with download true to fetch FormMark's checked copy.")
    out = path.with_suffix(".hinted.ttf")
    done = subprocess.run([str(prog), "--no-info", str(path), str(out)], capture_output=True, text=True, timeout=600)
    if done.returncode != 0 or not out.is_file():
        raise RuntimeError("ttfautohint failed: %s" % (done.stderr or done.stdout).strip()[-400:])
    os.replace(out, path)
    return "ttfautohint %s" % record().get("release")
