import math
import statistics

from app.doc import outline
from app.doc.kerning import _Flat

SCANS = (0.2, 0.35, 0.5, 0.65, 0.8)
STEEP = math.cos(math.radians(22))
WIDEST = 0.6
_cache: dict = {}


def _segments(glyph: dict, glyphs: dict) -> list:
    pen = _Flat()
    try:
        outline.draw(glyph, glyphs, pen)
    except ValueError:
        return []
    return pen.segments


def _spans(segments: list, at: float, vertical: bool) -> list:
    hits = []
    for (x0, y0), (x1, y1) in segments:
        a0, a1, b0, b1 = (y0, y1, x0, x1) if vertical else (x0, x1, y0, y1)
        if not ((a0 <= at < a1) or (a1 <= at < a0)):
            continue
        b = b0 + (at - a0) * (b1 - b0) / (a1 - a0)
        length = math.hypot(x1 - x0, y1 - y0) or 1.0
        hits.append((b, abs(a1 - a0) / length, 1 if a1 > a0 else -1))
    hits.sort()
    out, wind, start = [], 0, None
    for b, steep, w in hits:
        was = wind
        wind += w
        if was == 0 and wind != 0:
            start = (b, steep)
        elif was != 0 and wind == 0 and start is not None:
            out.append((start[0], b, min(start[1], steep)))
            start = None
    return out


def _long(segments: list, mid: float, at: float, vertical: bool) -> float:
    for a, b, _ in _spans(segments, mid, not vertical):
        if a <= at <= b:
            return b - a
    return 0.0


def glyph_stems(glyph: dict, glyphs: dict, upm: float) -> list:
    segs = _segments(glyph, glyphs)
    if not segs:
        return []
    xs = [p[0] for s in segs for p in s]
    ys = [p[1] for s in segs for p in s]
    box = (min(xs), min(ys), max(xs), max(ys))
    out = []
    for vertical in (True, False):
        lo, hi = (box[1], box[3]) if vertical else (box[0], box[2])
        found = []
        for f in SCANS:
            at = round(lo + (hi - lo) * f) + 0.5
            for a, b, steep in _spans(segs, at, vertical):
                width = b - a
                if steep >= STEEP and 1 <= width <= upm * WIDEST and _long(segs, (a + b) / 2, at, vertical) >= width:
                    found.append({"a": a, "b": b, "at": at, "width": width})
        groups: list[list[dict]] = []
        for s in found:
            mid = (s["a"] + s["b"]) / 2
            for grp in groups:
                ref = grp[0]
                if abs(mid - (ref["a"] + ref["b"]) / 2) < ref["width"] / 2 and abs(s["width"] - ref["width"]) <= 0.25 * ref["width"]:
                    grp.append(s)
                    break
            else:
                groups.append([s])
        for grp in groups:
            width = statistics.median(s["width"] for s in grp)
            rep = min(grp, key=lambda s: abs(s["width"] - width))
            stem = {"dir": "v" if vertical else "h", "width": round(width, 1), "at": round(rep["at"] - 0.5, 1),
                    "from": round(rep["a"], 1), "to": round(rep["b"], 1)}
            out.append(stem)
    return out


def _clusters(widths: list, tol: float) -> list:
    out: list[list[float]] = []
    for w in sorted(widths):
        if out and w - out[-1][-1] <= tol:
            out[-1].append(w)
        else:
            out.append([w])
    return out


def dominant(widths: list, upm: float, most: int = 3) -> list:
    if not widths:
        return []
    tol = max(2.0, upm * 0.006)
    groups = sorted(_clusters(widths, tol), key=lambda g: -len(g))
    top = len(groups[0])
    picked = [g for g in groups if len(g) >= max(2, top * 0.1)][:most] or groups[:1]
    return [{"width": round(statistics.median(g), 1), "count": len(g)} for g in picked]


def histogram(widths: list, step: float) -> list:
    bins: dict = {}
    for w in widths:
        k = math.floor(w / step) * step
        bins[k] = bins.get(k, 0) + 1
    return [{"from": round(k, 1), "count": n} for k, n in sorted(bins.items())]


def master_stems(project: dict, i: int, names: list | None = None) -> dict:
    master = project["masters"][i]
    glyphs = master["glyphs"]
    upm = float(master["info"].get("unitsPerEm", 1000))
    out = {}
    for name in names or project["glyphOrder"]:
        g = glyphs.get(name)
        if g is not None and g.get("export") is not False:
            out[name] = glyph_stems(g, glyphs, upm)
    return out


def _measured(project: dict, revision, i: int) -> dict:
    key = (id(project), revision, i)
    if key not in _cache:
        if len(_cache) > 8:
            _cache.clear()
        _cache[key] = master_stems(project, i)
    return _cache[key]


def family_dominant(project: dict, revision, i: int) -> dict:
    upm = float(project["masters"][i]["info"].get("unitsPerEm", 1000))
    measured = _measured(project, revision, i)
    return {d: dominant([s["width"] for stems in measured.values() for s in stems if s["dir"] == d], upm) for d in ("v", "h")}


def deviation(width: float, doms: list) -> tuple:
    if not doms:
        return None, 0.0
    near = min(doms, key=lambda d: abs(d["width"] - width))["width"]
    return near, round(width - near, 1)


def auto_threshold(near: float) -> float:
    return max(2.0, round(near * 0.04, 1))


def analyse(project: dict, revision, masters: list, threshold: float = 0, step: float = 0, limit: int = 500) -> dict:
    out = []
    for i in masters:
        m = project["masters"][i]
        upm = float(m["info"].get("unitsPerEm", 1000))
        bin_step = step or max(1.0, round(upm / 250))
        measured = _measured(project, revision, i)
        per = {}
        deviants = []
        for d in ("v", "h"):
            widths = [s["width"] for stems in measured.values() for s in stems if s["dir"] == d]
            per[d] = {"count": len(widths), "histogram": histogram(widths, bin_step), "dominant": dominant(widths, upm),
                      "min": min(widths) if widths else None, "max": max(widths) if widths else None}
        for name, stems in measured.items():
            off = []
            for s in stems:
                near, dev = deviation(s["width"], per[s["dir"]]["dominant"])
                if near is None:
                    continue
                limit_units = threshold or auto_threshold(near)
                if abs(dev) > limit_units:
                    off.append({**s, "nearest": near, "deviation": dev})
            if off:
                deviants.append({"glyph": name, "worst": max(abs(s["deviation"]) for s in off), "stems": off})
        deviants.sort(key=lambda r: (-r["worst"], r["glyph"]))
        out.append({"master": m["name"], "step": bin_step, "glyphs": len(measured), "vertical": per["v"], "horizontal": per["h"],
                    "deviants": deviants[:limit], "deviantCount": len(deviants)})
    return {"masters": out, "threshold": threshold or "auto"}
