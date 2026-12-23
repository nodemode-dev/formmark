import copy
import math

from app.cmd.commands.glyph import MASTER, NAME, _have
from app.cmd.registry import CommandError, Param, command
from app.doc import model, outline, reshape

ORIGINS = ("origin", "centre", "baseline")


def _mul(a, b):
    return (a[0] * b[0] + a[2] * b[1], a[1] * b[0] + a[3] * b[1], a[0] * b[2] + a[2] * b[3], a[1] * b[2] + a[3] * b[3],
            a[0] * b[4] + a[2] * b[5] + a[4], a[1] * b[4] + a[3] * b[5] + a[5])


def _at(m, x, y):
    return m[0] * x + m[2] * y + m[4], m[1] * x + m[3] * y + m[5]


def _n(v, grid=0.0):
    if grid:
        return outline._num(round(round(v / grid) * grid, 3))
    return outline._num(round(v, 3))


@command("glyph.transform", "Transform Glyph",
         "Scale, rotate and move a glyph's outline, anchors and component positions in one master: scale in percent about the origin (0, 0), the centre of its bounds, or the middle of its bounds on the baseline, then rotate counter-clockwise in degrees, then move by units. The advance width scales with the horizontal scale unless metrics is false.",
         params=(NAME, Param("scale_x", "number", "Horizontal scale in percent, like 90; 100 when left out.", False),
                 Param("scale_y", "number", "Vertical scale in percent; the horizontal scale when left out.", False),
                 Param("rotate", "number", "Rotation in degrees, counter-clockwise; 0 when left out.", False),
                 Param("move_x", "number", "Horizontal move in units.", False), Param("move_y", "number", "Vertical move in units.", False),
                 Param("origin", "string", "origin, centre or baseline: the point the scale and rotation are about; origin when left out.", False, 10),
                 Param("metrics", "boolean", "false keeps the advance width; it scales with scale_x when left out.", False),
                 Param("scale_components", "boolean", "true also scales and rotates each component itself, for when its base glyph is not transformed too; only their positions move when left out.", False),
                 MASTER),
         destructive=False, idempotent=False)
def transform(doc, name: str, scale_x: float = 100, scale_y: float | None = None, rotate: float = 0, move_x: float = 0, move_y: float = 0,
              origin: str = "origin", metrics: bool = True, scale_components: bool = False, master: str = "") -> dict:
    data = doc.need()
    _have(doc, name)
    if origin not in ORIGINS:
        raise CommandError("origin is origin, centre or baseline.")
    sy = scale_x if scale_y is None else scale_y
    if not (0 < abs(scale_x) <= 10000 and 0 < abs(sy) <= 10000):
        raise CommandError("A scale is a percentage between -10000 and 10000, not 0.")
    i = model.master_index(data, master or None)
    glyphs = data["masters"][i]["glyphs"]
    g = glyphs[name]
    ox = oy = 0.0
    box = outline.bounds(g, glyphs)
    if origin != "origin" and box:
        ox = (box[0] + box[2]) / 2
        oy = (box[1] + box[3]) / 2 if origin == "centre" else 0.0
    a = math.radians(rotate)
    linear = _mul((math.cos(a), math.sin(a), -math.sin(a), math.cos(a), 0, 0), (scale_x / 100, 0, 0, sy / 100, 0, 0))
    m = _mul((1, 0, 0, 1, ox + move_x, oy + move_y), _mul(linear, (1, 0, 0, 1, -ox, -oy)))
    new = copy.deepcopy(g)
    new["contours"] = [[{**p, "x": _n(_at(m, p["x"], p["y"])[0]), "y": _n(_at(m, p["x"], p["y"])[1])} for p in c] for c in g.get("contours", [])]
    if scale_x * sy < 0:
        new["contours"] = [reshape.turned(c) if reshape.closed(c) else c for c in new["contours"]]
    comps = []
    for c in g.get("components", []):
        t = list(c.get("transform") or outline.IDENTITY)
        x, y = _at(m, t[4], t[5])
        inner = _mul(linear, (t[0], t[1], t[2], t[3], 0, 0)) if scale_components else tuple(t[:4]) + (0, 0)
        comps.append({**c, "transform": [_n(v) for v in inner[:4]] + [_n(x), _n(y)]})
    new["components"] = comps
    new["anchors"] = [{**an, "x": _n(_at(m, an["x"], an["y"])[0]), "y": _n(_at(m, an["x"], an["y"])[1])} for an in g.get("anchors", [])]
    if metrics and scale_x != 100:
        new["width"] = max(0, int(round(g.get("width", 0) * abs(scale_x) / 100)))
    doc.set(("masters", i, "glyphs", name), new)
    return {"name": name, "master": data["masters"][i]["name"], "width": new.get("width", 0), "bounds": outline.bounds(new, glyphs)}


@command("path.round", "Round Coordinates",
         "Round a glyph's points, anchors, component positions and advance width in one master to whole units, or to a coarser grid like 2 or 5.",
         params=(NAME, Param("grid", "number", "The step to round to, like 1, 2 or 5; 1 when left out.", False), MASTER),
         destructive=False, idempotent=True)
def round_coordinates(doc, name: str, grid: float = 1, master: str = "") -> dict:
    data = doc.need()
    _have(doc, name)
    if not 0 < grid <= 1000:
        raise CommandError("grid is more than 0 and at most 1000 units.")
    i = model.master_index(data, master or None)
    g = data["masters"][i]["glyphs"][name]
    new = copy.deepcopy(g)
    new["contours"] = [[{**p, "x": _n(p["x"], grid), "y": _n(p["y"], grid)} for p in c] for c in g.get("contours", [])]
    new["components"] = [{**c, "transform": list((c.get("transform") or outline.IDENTITY)[:4]) + [_n(v, grid) for v in (c.get("transform") or outline.IDENTITY)[4:6]]}
                         for c in g.get("components", [])]
    new["anchors"] = [{**an, "x": _n(an["x"], grid), "y": _n(an["y"], grid)} for an in g.get("anchors", [])]
    new["width"] = int(_n(g.get("width", 0), grid))
    moved = sum(1 for c0, c1 in zip(g.get("contours", []), new["contours"]) for p, q in zip(c0, c1) if (p["x"], p["y"]) != (q["x"], q["y"]))
    doc.set(("masters", i, "glyphs", name), new)
    return {"name": name, "master": data["masters"][i]["name"], "moved": moved}
