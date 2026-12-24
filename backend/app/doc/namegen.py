import re
import unicodedata
from functools import lru_cache

from fontTools import agl

SMALL = (".sc", ".smcp", ".c2sc")
SPACING = {0x0300: 0x0060, 0x0301: 0x00B4, 0x0302: 0x02C6, 0x0303: 0x02DC, 0x0304: 0x00AF, 0x0306: 0x02D8, 0x0307: 0x02D9, 0x0308: 0x00A8,
           0x030A: 0x02DA, 0x030B: 0x02DD, 0x030C: 0x02C7, 0x0327: 0x00B8, 0x0328: 0x02DB}
DOTLESS = {"i": (0x0131, ("dotlessi", "idotless")), "j": (0x0237, ("dotlessj", "jdotless"))}
SCRIPT_TAG = re.compile(r"(-[a-z]{2,4})$")
NOT_AGL = {"Delta": 0x0394, "Omega": 0x03A9, "mu": 0x03BC, "perpendicular": 0x27C2}


def known(name: str):
    try:
        from glyphsLib import glyphdata

        found = glyphdata.get_glyph(name).unicode
        if found:
            return int(found, 16)
    except Exception:
        pass
    text = agl.toUnicode(name)
    return NOT_AGL.get(name) or (ord(text) if len(text) == 1 else None)


@lru_cache(maxsize=1)
def ligatures() -> dict:
    out = {}
    for cp in range(0x00A0, 0x10000):
        raw = unicodedata.decomposition(chr(cp))
        if raw.startswith("<compat>") and unicodedata.category(chr(cp))[0] == "L":
            parts = tuple(int(w, 16) for w in raw.split()[1:])
            if len(parts) >= 2:
                out.setdefault(parts, cp)
    return out


def split(name: str) -> tuple:
    if "." in name[1:]:
        at = name.index(".", 1)
        return name[:at], name[at:]
    return name, ""


def parts_of(base: str) -> list:
    if "_" not in base or base.startswith("_"):
        return []
    parts = base.split("_")
    tag = SCRIPT_TAG.search(parts[-1])
    if tag:
        parts = [p if SCRIPT_TAG.search(p) else p + tag.group(1) for p in parts]
    return [p for p in parts if p]


def code_of(name: str) -> int | None:
    base, suffix = split(name)
    if suffix:
        return None
    m = re.match(r"^uni([0-9A-F]{4})$", name) or re.match(r"^u([0-9A-F]{4,6})$", name)
    if m:
        return int(m.group(1), 16)
    if parts_of(base):
        codes = [known(p) for p in parts_of(base)]
        return ligatures().get(tuple(codes)) if all(codes) else None
    return known(name)


def glyph_for(code: int, cmap: dict, have: set) -> str | None:
    if code in cmap:
        return cmap[code]
    nice = agl.UV2AGL.get(code) or ("uni%04X" % code if code <= 0xFFFF else "u%05X" % code)
    return nice if nice in have else None


def mark_for(code: int, cmap: dict, have: set, upper: bool, suffix: str) -> str | None:
    found = glyph_for(code, cmap, have) or (glyph_for(SPACING[code], cmap, have) if code in SPACING else None)
    if not found:
        return None
    for extra in ((suffix,) if suffix else ()) + ((".case",) if upper else ()):
        if found + extra in have:
            return found + extra
    return found


def plan(name: str, cmap: dict, have: set) -> dict:
    base, suffix = split(name)
    code = code_of(name)
    out = {"name": name, "unicode": "%04X" % code if code is not None else ""}
    lig = parts_of(base)
    if lig:
        names = [p + suffix if suffix and p + suffix in have else p for p in lig]
        missing = [p for p in names if p not in have]
        return out | ({"kind": "ligature", "parts": names} if not missing else {"kind": "empty", "waits": missing, "note": "needs %s" % ", ".join(missing)})
    base_code = code if code is not None else (code_of(base) if suffix else None)
    if base_code is not None:
        nfd = unicodedata.normalize("NFD", chr(base_code))
        if len(nfd) > 1:
            first = nfd[0]
            upper = unicodedata.category(first) == "Lu"
            above = any(unicodedata.combining(c) == 230 for c in nfd[1:])
            root = None
            if first in DOTLESS and above:
                cp, names = DOTLESS[first]
                root = glyph_for(cp, cmap, have) or next((n for n in names if n in have), None)
            root = root or glyph_for(ord(first), cmap, have)
            if root and suffix and root + suffix in have:
                root = root + suffix
            elif suffix and root:
                root = None
            marks = [mark_for(ord(c), cmap, have, upper, suffix) for c in nfd[1:]]
            if root and all(marks):
                return out | {"kind": "composite", "parts": [root] + marks}
            if not suffix:
                missing = ([] if root else ["%s (U+%04X)" % (first, ord(first))]) + ["U+%04X" % ord(c) for c, m in zip(nfd[1:], marks) if not m]
                return out | {"kind": "empty", "waits": missing, "note": "needs %s" % ", ".join(missing)}
        kd = unicodedata.normalize("NFKD", chr(base_code))
        if not suffix and len(kd) > 1 and unicodedata.category(chr(base_code))[0] == "L" and all(unicodedata.category(c)[0] == "L" for c in kd):
            found = [glyph_for(ord(c), cmap, have) for c in kd]
            if all(found):
                return out | {"kind": "ligature", "parts": found}
            missing = ["U+%04X" % ord(c) for c, f in zip(kd, found) if not f]
            return out | {"kind": "empty", "waits": missing, "note": "needs %s" % ", ".join(missing)}
    if suffix:
        source = base
        if suffix in SMALL:
            upper = base[:1].upper() + base[1:]
            source = upper if upper in have else base
        if source in have:
            return out | {"kind": "copy", "from": source}
        return out | {"kind": "empty", "waits": [source], "note": "needs %s" % source}
    return out | {"kind": "empty"}
