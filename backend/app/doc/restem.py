import copy
import math

from app.doc import handles as hd
from app.doc import outline, paths

REACH = 3.0


def _side(contours: list) -> int:
    areas = [paths.signed_area(paths.flatten(c)) for c in contours if hd.closed(c) and len(c) > 2]
    return 1 if not areas or max(areas, key=abs) > 0 else -1


def _shifted(u: tuple, d: float, e: float, side: int) -> tuple:
    return u[1] * side * d, -u[0] * side * e


def _corner(p: tuple, u: tuple, v: tuple, d: float, e: float, side: int) -> tuple:
    a, b = _shifted(u, d, e, side), _shifted(v, d, e, side)
    cross = u[0] * v[1] - u[1] * v[0]
    middle = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
    if abs(cross) < 0.05:
        return p[0] + middle[0], p[1] + middle[1]
    t = ((b[0] - a[0]) * v[1] - (b[1] - a[1]) * v[0]) / cross
    x, y = a[0] + u[0] * t, a[1] + u[1] * t
    far, most = math.hypot(x, y), REACH * max(abs(d), abs(e), 1e-9)
    k = most / far if far > most else 1.0
    return p[0] + x * k, p[1] + y * k


def _moved(contour: list, d: float, e: float, side: int) -> list:
    parts = hd.spans(contour)
    if not parts or not hd.closed(contour) or any(p.get("type") == "qcurve" for p in contour):
        return [dict(p) for p in contour]
    into, away = {}, {}
    for s, offs, en in parts:
        p = hd.cubic(contour, (s, offs, en)) or [hd.xy(contour[s]), hd.xy(contour[s]), hd.xy(contour[en]), hd.xy(contour[en])]
        first, last = hd.tangents(p)
        away[s], into[en] = first, (-last[0], -last[1])
    to = {i: _corner(hd.xy(contour[i]), into[i], away[i], d, e, side) for i in away}
    out = [dict(p) for p in contour]
    for i, (x, y) in to.items():
        out[i]["x"], out[i]["y"] = hd._r(x), hd._r(y)
    for s, offs, en in parts:
        for j, near in ((offs[0], s), (offs[-1], en)) if len(offs) == 2 else ():
            q, on, was = contour[j], to[near], contour[near]
            other = en if near == s else s
            for axis, k in (("x", 0), ("y", 1)):
                wide = contour[other][axis] - was[axis]
                ratio = (to[other][k] - on[k]) / wide if abs(wide) > 1e-6 else 1.0
                out[j][axis] = hd._r(on[k] + (q[axis] - was[axis]) * max(0.0, min(4.0, ratio)))
    return out


def adjust(glyph: dict, width: float, stem: float, stems: float, bar: float, bars: float) -> dict:
    out = copy.deepcopy(glyph)
    scaled = [[{**p, "x": p["x"] * width} for p in c] for c in glyph.get("contours", [])]
    d, e = stem * (stems - width) / 2, bar * (bars - 1) / 2
    fresh = scaled
    if abs(d) > 1e-6 or abs(e) > 1e-6:
        side = _side(scaled)
        fresh = [_moved(c, d, e, side) for c in scaled]
    if abs(e) > 1e-6 and scaled:
        ys = [p["y"] for c in scaled for p in c]
        lo, hi = min(ys), max(ys)
        if hi - lo > 4 * abs(e):
            k = (hi - lo) / (hi - lo + 2 * e)
            fresh = [[{**p, "y": lo + (p["y"] - (lo - e)) * k} for p in c] for c in fresh]
    out["contours"] = [[{**p, "x": hd._r(p["x"]), "y": hd._r(p["y"])} for p in c] for c in fresh]
    out["width"] = outline._num(round(glyph.get("width", 0) * width))
    for a in out.get("anchors", []):
        a["x"] = hd._r(a["x"] * width)
    for g in out.get("guidelines", []):
        if g.get("angle", 0) % 180:
            g["x"] = hd._r(g["x"] * width)
    for c in out.get("components", []):
        t = list(c.get("transform") or outline.IDENTITY)
        t[4] = hd._r(t[4] * width)
        c["transform"] = t
        if c.get("parts"):
            c["parts"] = {**c["parts"], "x": hd._r(c["parts"].get("x", 0) * width)}
    return out
