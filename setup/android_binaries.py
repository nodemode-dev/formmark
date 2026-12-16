"""Puts the one program FormMark for Android runs into the APK: ttfautohint from formai-binaries' aarch64-linux-android
release, checked against the record FormMark ships (backend/app/data/ttfautohint-licence.json), as
jniLibs/arm64-v8a/libttfautohint.so (Android runs programs only from the app's native library folder, never from storage
it can write), with the release's licence texts and written offer for the notices. The desktop app downloads ttfautohint
on first use instead; only the Android build carries it.

  python3 setup/android_binaries.py --jnilibs android/staged/jniLibs --texts android/staged/ttfautohint

Exit 2 when formai-binaries has no aarch64-linux-android release of ttfautohint yet, unless
FORMAI_ANDROID_ALLOW_MISSING_BINARIES=1, and then the build goes on without it and TrueType hinting says it is not in
this build.
"""
import argparse
import hashlib
import json
import os
import shutil
import sys
import tarfile
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
RECORD = REPO / "backend" / "app" / "data" / "ttfautohint-licence.json"
TRIPLE = "aarch64-linux-android"
TARGET = "libttfautohint.so"
DOCUMENTS = ("FTL.TXT", "HARFBUZZ-COPYING.txt", "LGPL-2.1.txt", "LGPL-OFFER.txt", "THIRD-PARTY-NOTICES.txt")


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def missing(release: str, why: str) -> int:
    print(f"formai-binaries has no {TRIPLE} release of ttfautohint-{release} yet; publish it first ({why})", file=sys.stderr)
    if os.environ.get("FORMAI_ANDROID_ALLOW_MISSING_BINARIES") == "1":
        print("FORMAI_ANDROID_ALLOW_MISSING_BINARIES=1: building without ttfautohint; TrueType hinting says it is not in this build")
        return 0
    return 2


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--jnilibs", required=True, type=Path)
    parser.add_argument("--texts", required=True, type=Path)
    args = parser.parse_args()
    record = json.loads(RECORD.read_text(encoding="utf-8"))
    release = str(record.get("release") or "?")
    target = (record.get("targets") or {}).get(TRIPLE)
    pins = [f for f in record.get("files") or [] if f.get("triple") == TRIPLE]
    if not target or not pins:
        return missing(release, f"{RECORD.relative_to(REPO)} records no {TRIPLE} build")
    url = record["url"].format(archive=target["archive"])
    with tempfile.TemporaryDirectory(prefix="formmark-android-binaries-") as temp:
        archive = Path(temp) / "ttfautohint.tar.gz"
        try:
            with urllib.request.urlopen(url, timeout=300) as response, archive.open("wb") as f:
                shutil.copyfileobj(response, f, 1 << 20)
        except urllib.error.HTTPError as err:
            if err.code == 404:
                return missing(release, f"{url} answered 404")
            raise
        unpacked = Path(temp) / "archive"
        with tarfile.open(archive) as bundle:
            bundle.extractall(unpacked, filter="data")
        root = unpacked / target["folder"]
        for pin in pins:
            if not (root / pin["path"]).is_file() or digest(root / pin["path"]) != pin["sha256"]:
                raise SystemExit(f"{pin['path']} does not match {RECORD.relative_to(REPO)}; nothing was packed")
        out = args.jnilibs / "arm64-v8a"
        out.mkdir(parents=True, exist_ok=True)
        shutil.copy2(root / target["program"], out / TARGET)
        (out / TARGET).chmod(0o755)
        print(f"{target['program']} -> {out / TARGET}")
        args.texts.mkdir(parents=True, exist_ok=True)
        for doc in DOCUMENTS:
            if (root / doc).is_file():
                shutil.copy2(root / doc, args.texts / doc)
        (args.texts / "RELEASE").write_text(release + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
