import argparse
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "THIRD-PARTY-NOTICES.txt")
LOCK = os.path.join(ROOT, "frontend", "package-lock.json")
REQS = os.path.join(ROOT, "backend", "requirements.txt")
CARGO = os.path.join(ROOT, "src-tauri", "Cargo.lock")
BANNED = re.compile(r"(?<![L])\bA?GPL", re.I)
PIN = re.compile(r"^([A-Za-z0-9_.\-]+)(?:\[[^\]]*\])?==([^\s;#]+)[^#]*#\s*(.*)$")


def npm():
    data = json.load(open(LOCK, encoding="utf-8"))
    rows = []
    for key, entry in sorted(data.get("packages", {}).items()):
        if not key or entry.get("dev"):
            continue
        rows.append((key.split("node_modules/")[-1], entry.get("version", "?"), entry.get("license", "unknown")))
    return rows


def python():
    rows = []
    for line in open(REQS, encoding="utf-8"):
        found = PIN.match(line.strip())
        if found:
            name, version, note = found.groups()
            licence = note.split(";", 1)[1].strip() if ";" in note else "unknown"
            rows.append((name, version, licence))
    return rows


def rust():
    text = open(CARGO, encoding="utf-8").read()
    pairs = re.findall(r'\[\[package\]\]\nname = "([^"]+)"\nversion = "([^"]+)"', text)
    return sorted(set(p for p in pairs if p[0] != "formmark"))


def render():
    lines = [
        "FormMark third-party notices",
        "",
        "Written by setup/notices.py from frontend/package-lock.json, backend/requirements.txt and src-tauri/Cargo.lock;",
        "never edit it by hand. Each package's full licence text ships inside the package itself.",
        "",
        "== The window (npm packages that ship) ==",
        "",
    ]
    lines += ["%s %s · %s" % r for r in npm()]
    lines += ["", "== The engine (Python packages, with the licences vetted in requirements.txt) ==", ""]
    lines += ["%s %s · %s" % r for r in python()]
    lines += ["", "== The desktop shell (Rust crates in Cargo.lock) ==", "",
              "Their licences are read from each crate at the desktop build, where formcompiler collects the texts.", ""]
    lines += ["%s %s" % r for r in rust()]
    return "\n".join(lines) + "\n"


def banned():
    return ["%s %s · %s" % r for r in npm() + python() if BANNED.search(r[2])]


def main():
    parser = argparse.ArgumentParser(prog="notices", description="write or check THIRD-PARTY-NOTICES.txt")
    parser.add_argument("--check", action="store_true", help="fail when the file differs or a shipped package is GPL or AGPL")
    args = parser.parse_args()
    bad = banned()
    if bad:
        print("[notices] GPL or AGPL in what ships: " + "; ".join(bad), file=sys.stderr)
        return 1
    text = render()
    if args.check:
        have = open(OUT, encoding="utf-8").read() if os.path.isfile(OUT) else ""
        if have != text:
            print("[notices] THIRD-PARTY-NOTICES.txt differs from the lock files; run python3 setup/notices.py", file=sys.stderr)
            return 1
        print("[notices] clean: the notices match the lock files and nothing that ships is GPL or AGPL")
        return 0
    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    print("[notices] wrote THIRD-PARTY-NOTICES.txt")
    return 0


if __name__ == "__main__":
    sys.exit(main())
