import math
import re

from fontTools.varLib.models import piecewiseLinearMap

from app.doc import interp, outline, varc

WEIGHTS = (("Thin", 100, ("thin", "hairline")), ("ExtraLight", 200, ("extralight", "ultralight")), ("Light", 300, ("light",)),
           ("Regular", 400, ("regular", "normal", "roman", "book")), ("Medium", 500, ("medium",)), ("SemiBold", 600, ("semibold", "demibold", "demi")),
           ("Bold", 700, ("bold",)), ("ExtraBold", 800, ("extrabold", "ultrabold")), ("Black", 900, ("black", "heavy")))
WIDTHS = (("UltraCondensed", 50, ("ultracondensed", "compressed")), ("ExtraCondensed", 62.5, ("extracondensed",)), ("Condensed", 75, ("condensed",)),
          ("SemiCondensed", 87.5, ("semicondensed", "narrow")), ("Normal", 100, ("normalwidth",)), ("SemiExpanded", 112.5, ("semiexpanded", "semiextended", "wide")),
          ("Expanded", 125, ("expanded", "extended")), ("ExtraExpanded", 150, ("extraexpanded", "extraextended")), ("UltraExpanded", 200, ("ultraexpanded", "ultraextended")))
SLANTS = (("Oblique", -12, ("oblique", "slanted")), ("Upright", 0, ("upright",)))
ITALICS = (("Italic", 1, ("italic",)), ("Roman", 0, ()))
KNOWN = {"wdth": WIDTHS, "wght": WEIGHTS, "slnt": SLANTS, "ital": ITALICS}
AXES = {"wght": ("Weight", 400), "wdth": ("Width", 100), "slnt": ("Slant", 0), "ital": ("Italic", 0)}
PLAIN = {"Regular", "Normal", "Upright", "Roman"}
STEM_AT = ((100, 0.28), (200, 0.5), (300, 0.72), (400, 1.0), (500, 1.2), (600, 1.42), (700, 1.68), (800, 1.92), (900, 2.2))


def places(name: str) -> dict:
    text = re.sub(r"[^a-z]", "", name.lower())
    out = {}
    for tag, table in KNOWN.items():
        words = sorted(((w, value) for _, value, ws in table for w in ws), key=lambda x: -len(x[0]))
        for w, value in words:
            if w in text:
                out[tag] = value
                text = text.replace(w, "|", 1)
                break
    return out


def stem_share(weight: float) -> float:
    pts = STEM_AT
    if weight <= pts[0][0]:
        return pts[0][1]
    for (a, x), (b, y) in zip(pts, pts[1:]):
        if weight <= b:
            return x + (y - x) * (weight - a) / (b - a)
    return pts[-1][1]


def stops(axis: dict) -> list:
    table = KNOWN.get(axis["tag"])
    if table:
        found = [(n, v) for n, v, _ in table if axis["minimum"] <= v <= axis["maximum"]]
        if found:
            return found
    values = sorted({axis["minimum"], axis["default"], axis["maximum"]})
    return [("%s %g" % (axis["name"], v) if v != axis["default"] else "Regular", v) for v in values]


def style_name(words: list) -> str:
    kept = [w for w in words if w not in PLAIN]
    return " ".join(kept) or "Regular"


def _said(name: str) -> tuple:
    words, out, rest = name.split(), {}, []
    i = 0
    while i < len(words):
        for n in (3, 2, 1):
            text = " ".join(words[i:i + n])
            plain = re.sub(r"[^a-z]", "", text.lower())
            tag = next((t for t, table in KNOWN.items() if t not in out and any(plain in ws for _, _, ws in table)), None)
            if tag and i + n <= len(words):
                out[tag] = text
                i += n
                break
        else:
            rest.append(words[i])
            i += 1
    return out, rest


def axis_names(project: dict) -> list:
    instances = project.get("instances") or []
    out = []
    for a in project["axes"]:
        back = {d: u for u, d in a.get("map") or []}
        at = {}
        for i in instances:
            v = i["location"].get(a["name"], interp.design(a, a["default"]))
            at.setdefault(round(piecewiseLinearMap(v, back) if back else v, 3), []).append(i)
        table = {float(v): n for n, v, _ in KNOWN.get(a["tag"], ())}
        values = []
        for v, here in sorted(at.items()):
            if a["tag"] in KNOWN:
                name = next((s[a["tag"]] for s in (_said(i["name"])[0] for i in here) if a["tag"] in s), None) or table.get(v)
            else:
                shared = [set(_said(i["name"])[1]) for i in here]
                name = " ".join(w for w in _said(here[0]["name"])[1] if all(w in s for s in shared))
            if not name and v == a["default"]:
                name = "Normal"
            if name:
                values.append({"value": v, "name": name, "elidable": v == a["default"] and name in PLAIN})
        out.append({"axis": a["name"], "tag": a["tag"], "values": values})
    return out


def _placed(contours: list, t) -> list:
    a, b, c, d, e, f = t
    out = []
    for contour in contours:
        fresh = [{**p, "x": a * p["x"] + c * p["y"] + e, "y": b * p["x"] + d * p["y"] + f} for p in contour]
        out.append(fresh)
    return out


def flat(glyph: dict, glyphs: dict, depth: int = 0):
    if depth > 6 or glyph.get("booleans") or glyph.get("skins") or (glyph.get("icon") or {}).get("stroke") or varc.needs_flatten(glyph, glyphs):
        return None
    out = list(glyph.get("contours", []))
    for c in glyph.get("components", []):
        base = glyphs.get(c["base"])
        inner = flat(base, glyphs, depth + 1) if base else []
        if inner is None:
            return None
        out += _placed(inner, c.get("transform") or outline.IDENTITY)
    return out


def _shape(contours: list) -> list:
    return [[(p.get("type") or "") for p in c] for c in contours]


def _signs(contours: list) -> list:
    return [[bool(p.get("type")) for p in c] for c in contours]


def live_model(project: dict, name: str) -> dict:
    found = [(m["location"], m["glyphs"][name], m["glyphs"], m["name"]) for m in project["masters"] if name in m["glyphs"]]
    base = project["masters"][0]["glyphs"]
    found += [(s["location"], s["glyphs"][name], base, s.get("name") or "layer") for s in project.get("sparse") or [] if name in s["glyphs"]]
    drawn = [flat(g, glyphs) for _, g, glyphs, _ in found]
    if any(d is None for d in drawn):
        return {"live": False, "why": "worked out by the engine"}
    if any(_signs(d) != _signs(drawn[0]) for d in drawn[1:]):
        wrong = next(where for d, (_, _, _, where) in zip(drawn, found) if _signs(d) != _signs(drawn[0]))
        return {"live": False, "why": "the points differ in %s" % wrong}
    names = tuple(a["name"] for a in project["axes"])
    norm = tuple(tuple(sorted((k, round(v, 9)) for k, v in interp._norm(project, loc).items() if v)) for loc, _, _, _ in found)
    if len(set(norm)) != len(norm) or () not in norm:
        return {"live": False, "why": "no master sits at the default place"}
    m = interp._model(norm, names)
    return {"live": True, "types": _shape(drawn[0]),
            "drawings": [{"name": where, "width": g.get("width", 0), "points": [[[p["x"], p["y"]] for p in c] for c in d]} for d, (_, g, _, where) in zip(drawn, found)],
            "own": len(found[0][1].get("contours", [])),
            "order": list(m.reverseMapping), "supports": [{k: list(v) for k, v in s.items()} for s in m.supports],
            "weights": [{str(j): w for j, w in ws.items()} for ws in m.deltaWeights], "ranges": {k: list(v) for k, v in m.axisRanges.items()}}


def on_guide(contours: list, guide: dict, reach: float = 0.5) -> set:
    a = math.radians(guide.get("angle", 0))
    nx, ny = -math.sin(a), math.cos(a)
    return {(ci, i) for ci, c in enumerate(contours) for i, p in enumerate(c) if abs((p["x"] - guide["x"]) * nx + (p["y"] - guide["y"]) * ny) <= reach}


def keep_sidebearings(before: dict, after: dict, glyphs: dict) -> dict:
    was, now = outline.bounds(before, glyphs), outline.bounds(after, glyphs)
    if was is None or now is None:
        return after
    left, wide = was[0] - now[0], (now[2] - now[0]) - (was[2] - was[0])
    out = dict(after)
    r = lambda v: outline._num(round(v, 2))
    if left:
        out["contours"] = [[{**p, "x": r(p["x"] + left)} for p in c] for c in after.get("contours", [])]
        out["anchors"] = [{**a, "x": r(a["x"] + left)} for a in after.get("anchors", [])]
        out["components"] = []
        for c in after.get("components", []):
            t = list(c.get("transform") or outline.IDENTITY)
            t[4] = r(t[4] + left)
            out["components"].append({**c, "transform": t, **({"parts": {**c["parts"], "x": r(c["parts"].get("x", 0) + left)}} if c.get("parts") else {})})
    out["width"] = outline._num(max(0, round(before.get("width", 0) + wide)))
    return out
