import os
import sys
from pathlib import Path

from fontTools.pens.pointPen import SegmentToPointPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTCollection, TTFont, TTLibError

from app.doc import outline
from app.doc.model import ModelError

FONT_SUFFIXES = (".ttf", ".otf", ".ttc", ".otc")
TEXT_MAX = 64
_cache: dict | None = None


def font_dirs() -> list[Path]:
    home = Path.home()
    if sys.platform == "darwin":
        dirs = [Path("/System/Library/Fonts"), Path("/Library/Fonts"), home / "Library/Fonts"]
    elif os.name == "nt":
        dirs = [Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts", Path(os.environ.get("LOCALAPPDATA", str(home))) / "Microsoft/Windows/Fonts"]
    else:
        dirs = [Path("/usr/share/fonts"), Path("/usr/local/share/fonts"), home / ".local/share/fonts", home / ".fonts"]
    return [d for d in dirs if d.is_dir()]


def _family(font) -> str:
    name = font["name"]
    return str(name.getBestFamilyName() or "").strip(), str(name.getBestSubFamilyName() or "").strip()


def installed() -> dict:
    global _cache
    if _cache is not None:
        return _cache
    found: dict = {}
    for d in font_dirs():
        for path in sorted(d.rglob("*")):
            if path.suffix.lower() not in FONT_SUFFIXES or len(found) > 4000:
                continue
            try:
                fonts = TTCollection(str(path), lazy=True).fonts if path.suffix.lower() in (".ttc", ".otc") else [TTFont(str(path), lazy=True)]
                for k, f in enumerate(fonts):
                    fam, sub = _family(f)
                    if fam:
                        found.setdefault("%s %s" % (fam, sub) if sub and sub != "Regular" else fam, (str(path), k))
            except (TTLibError, OSError, KeyError, AssertionError, ValueError):
                continue
    _cache = found
    return found


def open_font(font: str):
    text = font.strip()
    path = Path(text).expanduser()
    if path.suffix.lower() in FONT_SUFFIXES and path.is_file():
        where = (str(path), 0)
    else:
        table = installed()
        low = text.lower()
        near = sorted((k for k in table if k.lower() == low or k.lower().startswith(low + " ")),
                      key=lambda k: (k.lower() not in (low, low + " book", low + " regular", low + " roman"), len(k)))
        where = table.get(text) or (table[near[0]] if near else None)
        if not where:
            raise ModelError("No installed font is called %s; icon.fonts lists them." % text)
    try:
        if where[0].lower().endswith((".ttc", ".otc")):
            return TTFont(where[0], fontNumber=where[1])
        return TTFont(where[0])
    except (TTLibError, OSError) as exc:
        raise ModelError("The font could not be read: %s" % exc) from None


def outlines(text: str, font: str) -> list:
    if not text.strip() or len(text) > TEXT_MAX:
        raise ModelError("The text is 1 to %d characters." % TEXT_MAX)
    f = open_font(font)
    cmap = f.getBestCmap() or {}
    gs = f.getGlyphSet()
    hmtx = f["hmtx"]
    collect = outline.Collect()
    x = 0
    missing = []
    for ch in text:
        gname = cmap.get(ord(ch))
        if gname is None:
            missing.append(ch)
            continue
        gs[gname].draw(TransformPen(SegmentToPointPen(collect), (1, 0, 0, 1, x, 0)))
        x += hmtx[gname][0]
    if missing:
        raise ModelError("The font has no glyph for %s." % "".join(sorted(set(missing))))
    if not collect.contours:
        raise ModelError("The text has no outlines in that font.")
    return collect.contours


def fit(contours, upm, padding):
    pts = [p for c in contours for p in c]
    x0, x1 = min(p["x"] for p in pts), max(p["x"] for p in pts)
    y0, y1 = min(p["y"] for p in pts), max(p["y"] for p in pts)
    room = upm - 2 * padding
    k = room / max(x1 - x0, y1 - y0, 1)
    ox = padding + (room - (x1 - x0) * k) / 2
    oy = padding + (room - (y1 - y0) * k) / 2
    return [[{**p, "x": outline._num(round(ox + (p["x"] - x0) * k, 2)), "y": outline._num(round(oy + (p["y"] - y0) * k, 2))} for p in c] for c in contours]
