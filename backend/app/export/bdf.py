import math
from pathlib import Path

from fontTools.ttLib import TTFont

from app.doc.kerning import _Flat

RESOLUTION = 72
WEIGHTS = ((150, "Thin"), (250, "ExtraLight"), (350, "Light"), (550, "Medium"), (650, "DemiBold"), (750, "Bold"), (850, "ExtraBold"), (10000, "Black"))


def parse_sizes(text: str) -> list:
    out = []
    for word in str(text or "").replace(",", " ").split():
        try:
            px = int(word)
        except ValueError:
            raise ValueError("Sizes are whole pixel sizes, like 12, 16, 24.") from None
        if not 4 <= px <= 256:
            raise ValueError("A BDF size is 4 to 256 pixels.")
        if px not in out:
            out.append(px)
    return out


def rasterize(glyphset, name: str, scale: float) -> tuple:
    pen = _Flat(glyphset)
    glyphset[name].draw(pen)
    segs = [((a[0] * scale, a[1] * scale), (b[0] * scale, b[1] * scale)) for a, b in pen.segments if a and b]
    if not segs:
        return set(), None
    ys = [p[1] for s in segs for p in s]
    on = set()
    for j in range(math.floor(min(ys)), math.ceil(max(ys)) + 1):
        yc = j + 0.5
        cross = []
        for (x0, y0), (x1, y1) in segs:
            if y0 <= yc < y1 or y1 <= yc < y0:
                cross.append((x0 + (yc - y0) * (x1 - x0) / (y1 - y0), 1 if y1 > y0 else -1))
        cross.sort()
        wind = 0
        for k, (x, d) in enumerate(cross[:-1]):
            wind += d
            if wind:
                for i in range(math.ceil(x - 0.5), math.ceil(cross[k + 1][0] - 0.5)):
                    on.add((i, j))
    if not on:
        return on, None
    xs, ys2 = [p[0] for p in on], [p[1] for p in on]
    return on, (min(xs), min(ys2), max(xs) - min(xs) + 1, max(ys2) - min(ys2) + 1)


def _rows(on: set, box: tuple) -> list:
    x0, y0, w, h = box
    nbytes = (w + 7) // 8
    out = []
    for j in range(y0 + h - 1, y0 - 1, -1):
        bits = 0
        for i in range(w):
            if (x0 + i, j) in on:
                bits |= 1 << (nbytes * 8 - 1 - i)
        out.append("%0*X" % (nbytes * 2, bits))
    return out


def _string(value) -> str:
    return '"%s"' % str(value or "").replace("\n", " ").replace('"', '""')


def _name(font, nid: int) -> str:
    return (font["name"].getDebugName(nid) or "") if "name" in font else ""


def write(font: TTFont, px: int, path: Path) -> dict:
    upm = font["head"].unitsPerEm
    scale = px / upm
    glyphset = font.getGlyphSet()
    order = font.getGlyphOrder()
    hmtx = font["hmtx"]
    cmap = font.getBestCmap() or {}
    entries = [(code, name) for code, name in sorted(cmap.items())]
    mapped = {n for _, n in entries}
    entries += [(-1, n) for n in order if n not in mapped]
    seen, chars, boxes, widths = set(), [], [], []
    cache = {}
    for code, name in entries:
        if name not in cache:
            cache[name] = rasterize(glyphset, name, scale)
        on, box = cache[name]
        adv = hmtx[name][0]
        label = name if name not in seen else ("uni%04X" % code if code <= 0xFFFF else "u%05X" % code)
        seen.add(name)
        dw = round(adv * scale)
        widths.append(dw)
        lines = ["STARTCHAR %s" % label, "ENCODING %d" % code, "SWIDTH %d 0" % round(adv * 1000 / upm), "DWIDTH %d 0" % dw]
        if box:
            boxes.append(box)
            lines += ["BBX %d %d %d %d" % (box[2], box[3], box[0], box[1]), "BITMAP"] + _rows(on, box)
        else:
            lines += ["BBX 0 0 0 0", "BITMAP"]
        chars.append("\n".join(lines + ["ENDCHAR"]))
    if boxes:
        x0, y0 = min(b[0] for b in boxes), min(b[1] for b in boxes)
        x1, y1 = max(b[0] + b[2] for b in boxes), max(b[1] + b[3] for b in boxes)
        fbb = (x1 - x0, y1 - y0, x0, y0)
    else:
        fbb = (0, 0, 0, 0)
    os2 = font["OS/2"] if "OS/2" in font else None
    hhea = font["hhea"]
    family = (_name(font, 16) or _name(font, 1) or "Font").replace("-", " ")
    style = _name(font, 17) or _name(font, 2) or "Regular"
    wclass = os2.usWeightClass if os2 else 400
    named = {w.lower(): w for _, w in WEIGHTS}
    weight = named.get(style.replace(" ", "").lower()) or next(w for limit, w in WEIGHTS if wclass < limit)
    italic = bool(os2 and os2.fsSelection & 1) or bool(font["post"].italicAngle)
    slant = "I" if italic else "R"
    nonzero = {w for w in widths if w}
    spacing = "M" if len(nonzero) == 1 else "P"
    average = round(10 * sum(widths) / len(widths)) if widths else 0
    ascent, descent = round(hhea.ascent * scale), round(-hhea.descent * scale)
    xlfd = "-FormMark-%s-%s-%s-Normal--%d-%d-%d-%d-%s-%d-ISO10646-1" % (family, weight, slant, px, px * 10, RESOLUTION, RESOLUTION, spacing, average)
    props = [
        ("FOUNDRY", _string("FormMark")), ("FAMILY_NAME", _string(family)), ("WEIGHT_NAME", _string(weight)), ("SLANT", _string(slant)),
        ("SETWIDTH_NAME", _string("Normal")), ("ADD_STYLE_NAME", _string("")), ("PIXEL_SIZE", str(px)), ("POINT_SIZE", str(px * 10)),
        ("RESOLUTION_X", str(RESOLUTION)), ("RESOLUTION_Y", str(RESOLUTION)), ("SPACING", _string(spacing)), ("AVERAGE_WIDTH", str(average)),
        ("CHARSET_REGISTRY", _string("ISO10646")), ("CHARSET_ENCODING", _string("1")), ("FONT_ASCENT", str(ascent)), ("FONT_DESCENT", str(descent)),
        ("FACE_NAME", _string(_name(font, 4) or "%s %s" % (family, style))), ("FONT_VERSION", _string(_name(font, 5))),
    ]
    if os2 and getattr(os2, "sxHeight", 0):
        props.append(("X_HEIGHT", str(round(os2.sxHeight * scale))))
    if os2 and getattr(os2, "sCapHeight", 0):
        props.append(("CAP_HEIGHT", str(round(os2.sCapHeight * scale))))
    if _name(font, 0):
        props.append(("COPYRIGHT", _string(_name(font, 0))))
    if 0x20 in cmap:
        props.append(("DEFAULT_CHAR", "32"))
    head = ["STARTFONT 2.1", "FONT %s" % xlfd, "SIZE %d %d %d" % (px, RESOLUTION, RESOLUTION), "FONTBOUNDINGBOX %d %d %d %d" % fbb,
            "STARTPROPERTIES %d" % len(props)] + ["%s %s" % p for p in props] + ["ENDPROPERTIES", "CHARS %d" % len(chars)]
    path.write_text("\n".join(head + chars + ["ENDFONT", ""]), encoding="ascii", errors="replace")
    return {"file": str(path), "size": px, "chars": len(chars), "boundingBox": list(fbb)}


def export(ttfs: list, sizes: list, folder: Path, progress=None) -> dict:
    files, details = [], []
    for ttf in ttfs:
        font = TTFont(ttf)
        for px in sizes:
            out = folder / ("%s-%dpx.bdf" % (Path(ttf).stem, px))
            if progress:
                progress("Rasterizing %s" % out.name)
            r = write(font, px, out)
            files.append(r["file"])
            details.append(r)
    return {"files": files, "fonts": details}
