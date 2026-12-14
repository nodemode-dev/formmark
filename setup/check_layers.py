#!/usr/bin/env python3
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = ROOT / "frontend" / "src"
TOKENS = FRONTEND / "styles" / "tokens.css"
CSS_RULE = re.compile(r"z-index\s*:\s*(?=\S)(?!var\(--z-[a-z-]+\))")
TS_RULE = re.compile(r"""zIndex\s*=\s*['"]?(?=\S)(?!var\(--z-)""")


def main() -> int:
    hits = []
    for path in sorted(FRONTEND.rglob("*")):
        if path == TOKENS or path.suffix not in (".css", ".ts"):
            continue
        text = path.read_text(encoding="utf-8")
        rule = CSS_RULE if path.suffix == ".css" else TS_RULE
        for number, line in enumerate(text.splitlines(), 1):
            if rule.search(line):
                hits.append(f"{path.relative_to(ROOT)}:{number}: {line.strip()[:120]}")
    if hits:
        print("z-index must read a --z- token from frontend/src/styles/tokens.css:")
        print("\n".join(hits))
        return 1
    print("every z-index reads a layer token")
    return 0


if __name__ == "__main__":
    sys.exit(main())
