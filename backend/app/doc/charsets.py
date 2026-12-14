import unicodedata

from fontTools import agl

CHARSETS = {
    "latin-basic": ("Basic Latin", [(0x20, 0x7E)]),
    "latin-1": ("Latin-1 Supplement", [(0xA0, 0xFF)]),
    "latin-ext-a": ("Latin Extended-A", [(0x100, 0x17F)]),
    "latin-ext-b": ("Latin Extended-B", [(0x180, 0x24F)]),
    "latin-ext-additional": ("Latin Extended Additional, with Vietnamese", [(0x1E00, 0x1EFF)]),
    "greek": ("Greek and Coptic", [(0x370, 0x3FF)]),
    "cyrillic": ("Cyrillic", [(0x400, 0x4FF)]),
    "hebrew": ("Hebrew", [(0x590, 0x5FF)]),
    "arabic": ("Arabic", [(0x600, 0x6FF)]),
    "punctuation": ("General Punctuation", [(0x2000, 0x206F)]),
    "currency": ("Currency Symbols", [(0x20A0, 0x20CF)]),
    "numbers": ("Number Forms and Superscripts", [(0x2070, 0x209F), (0x2150, 0x218F)]),
}


def codepoints(key: str) -> list[int]:
    _, ranges = CHARSETS[key]
    out = []
    for a, b in ranges:
        for cp in range(a, b + 1):
            ch = chr(cp)
            if unicodedata.category(ch) in ("Cn", "Co", "Cs") or not unicodedata.name(ch, ""):
                continue
            out.append(cp)
    return out


def nice_name(cp: int) -> str:
    try:
        from glyphsLib import glyphdata

        if glyphdata.GLYPHDATA is None:
            glyphdata.get_glyph("A")
        found = glyphdata.GLYPHDATA.unicodes.get("%04X" % cp)
        if found and found.get("name"):
            return found["name"]
    except Exception:
        pass
    return agl.UV2AGL.get(cp) or ("uni%04X" % cp if cp <= 0xFFFF else "u%05X" % cp)


def listing() -> list:
    return [{"id": k, "name": v[0], "count": len(codepoints(k))} for k, v in CHARSETS.items()]
