import copy
import math
from functools import lru_cache

from fontTools.varLib.models import VariationModel, normalizeLocation, piecewiseLinearMap

from app.doc import outline, varc
from app.doc.model import ModelError

CLOSE = 0.02


def design(axis: dict, user: float) -> float:
    if not axis.get("map"):
        return user
    return piecewiseLinearMap(user, {u: d for u, d in axis["map"]})


def triples(project: dict) -> dict:
    return {a["name"]: (design(a, a["minimum"]), design(a, a["default"]), design(a, a["maximum"])) for a in project["axes"]}


def user_to_design(project: dict, location: dict) -> dict:
    by = {a["name"]: a for a in project["axes"]}
    return {k: design(by[k], v) for k, v in location.items() if k in by}


def default_location(project: dict) -> dict:
    return {a["name"]: design(a, a["default"]) for a in project["axes"]}


def _norm(project: dict, loc: dict) -> dict:
    full = default_location(project)
    full.update(loc)
    return normalizeLocation(full, triples(project), extrapolate=True)


def sources(project: dict, name: str, centre: bool = True) -> list:
    out = [(m["location"], m["glyphs"][name], m["name"]) for m in project["masters"] if name in m["glyphs"]]
    for s in project.get("sparse") or []:
        if name in s["glyphs"]:
            out.append((s["location"], s["glyphs"][name], s.get("name") or "sparse"))
    if centre and out and all(((g.get("icon") or {}).get("stroke") or {}).get("source") for _, g, _ in out):
        return [(loc, dict(g, contours=g["icon"]["stroke"]["source"]), where) for loc, g, where in out]
    return out


def _live(srcs: list) -> bool:
    return bool(srcs) and all(((g.get("icon") or {}).get("stroke") or {}).get("source") for _, g, _ in srcs)


def scalars(project: dict, locs: list, at: dict) -> list:
    if not project["axes"]:
        return [1.0] + [0.0] * (len(locs) - 1)
    names = tuple(a["name"] for a in project["axes"])
    norm = tuple(tuple(sorted((k, round(v, 9)) for k, v in _norm(project, loc).items() if v)) for loc in locs)
    raw = _model(norm, names).getMasterScalars({k: v for k, v in _norm(project, at).items() if v})
    return list(raw)


@lru_cache(maxsize=256)
def _model(norm: tuple, names: tuple) -> VariationModel:
    return VariationModel([dict(n) for n in norm], axisOrder=list(names), extrapolate=True)


def signature(g: dict) -> tuple:
    return (tuple(tuple(p.get("type") is not None for p in c) for c in g.get("contours", [])),
            tuple(c["base"] for c in g.get("components", [])))


def _box(g: dict) -> tuple:
    pts = [(p["x"], p["y"]) for c in g.get("contours", []) for p in c]
    if not pts:
        return 0.0, 0.0, 1.0, 1.0
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return min(xs), min(ys), (max(xs) - min(xs)) or 1.0, (max(ys) - min(ys)) or 1.0


def _unit(g: dict, c: list) -> list:
    x0, y0, w, h = _box(g)
    return [((p["x"] - x0) / w, (p["y"] - y0) / h) for p in c]


def _area(c: list) -> float:
    on = [(p["x"], p["y"]) for p in c]
    return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(on, on[1:] + on[:1])) / 2


def _centre(g: dict, c: list) -> tuple:
    u = _unit(g, c)
    return sum(p[0] for p in u) / len(u), sum(p[1] for p in u) / len(u)


def _best_start(ref_g: dict, ref: list, g: dict, c: list) -> int:
    if len(ref) != len(c) or len(c) < 2:
        return 0
    a, b = _unit(ref_g, ref), _unit(g, c)
    kinds_ref = [p.get("type") is not None for p in ref]
    best, score = 0, float("inf")
    for k in range(len(c)):
        if [c[(i + k) % len(c)].get("type") is not None for i in range(len(c))] != kinds_ref:
            continue
        s = sum((a[i][0] - b[(i + k) % len(c)][0]) ** 2 + (a[i][1] - b[(i + k) % len(c)][1]) ** 2 for i in range(len(c)))
        if s < score:
            best, score = k, s
    return best


def _gap(a: list, b: list) -> float:
    def one(p: list, q: list) -> float:
        return sum(min((x - u) ** 2 + (y - v) ** 2 for u, v in q) for x, y in p) / len(p)

    return one(a, b) + one(b, a)


def _size(g: dict, c: list) -> tuple:
    u = _unit(g, c)
    return max(p[0] for p in u) - min(p[0] for p in u), max(p[1] for p in u) - min(p[1] for p in u)


def _order(ref_g: dict, g: dict) -> list:
    ref = [_centre(ref_g, c) + _size(ref_g, c) for c in ref_g.get("contours", [])]
    mine = [_centre(g, c) + _size(g, c) for c in g.get("contours", [])]
    left = list(range(len(mine)))
    order = []
    for i, rc in enumerate(ref):
        if not left:
            break
        far = {k: sum((a - b) ** 2 for a, b in zip(mine[k], rc)) for k in left}
        near = [k for k in left if far[k] <= min(far.values()) + CLOSE]
        if len(near) > 1:
            ref_pts = _unit(ref_g, ref_g["contours"][i])
            far.update({k: _gap(ref_pts, _unit(g, g["contours"][k])) - (1e-9 if k == i else 0) for k in near})
        j = min(near, key=far.get)
        order.append(j)
        left.remove(j)
    return order + left


def _kinks(project: dict, name: str, srcs: list) -> list:
    if len(srcs) < 2:
        return []
    mid = {k: (srcs[0][0].get(k, v) + srcs[1][0].get(k, v)) / 2 for k, v in default_location(project).items()}
    try:
        g = instance_glyph(project, name, mid, design_coords=True)
    except ModelError:
        return []
    out = []
    for ci, c in enumerate(g.get("contours", [])):
        n = len(c)
        for i, p in enumerate(c):
            if not p.get("smooth") or p.get("type") is None:
                continue
            a, b = c[i - 1], c[(i + 1) % n]
            if a.get("type") is not None and b.get("type") is not None:
                continue
            v1 = (p["x"] - a["x"], p["y"] - a["y"])
            v2 = (b["x"] - p["x"], b["y"] - p["y"])
            if math.hypot(*v1) < 1 or math.hypot(*v2) < 1:
                continue
            ang = math.degrees(abs(math.atan2(v1[0] * v2[1] - v1[1] * v2[0], v1[0] * v2[0] + v1[1] * v2[1])))
            if ang > 3:
                out.append({"contour": ci, "point": i, "degrees": round(ang, 1)})
    return out


def check(project: dict, names: list | None = None) -> dict:
    report = []
    targets = names or project["glyphOrder"]
    for name in targets:
        srcs = sources(project, name)
        local = varc.check_glyph(name, srcs, None) if srcs else []
        if len(srcs) < 2:
            if local:
                report.append({"glyph": name, "compatible": False, "issues": local, "kinks": []})
            continue
        ref = srcs[0][1]
        issues = local
        for loc, g, where in srcs[1:]:
            rc, gc = ref.get("contours", []), g.get("contours", [])
            if len(rc) != len(gc):
                issues.append({"kind": "contours", "master": where, "text": "%d contours, %d in %s" % (len(rc), len(gc), srcs[0][2]), "fix": False})
                continue
            if [c["base"] for c in ref.get("components", [])] != [c["base"] for c in g.get("components", [])]:
                issues.append({"kind": "components", "master": where, "text": "components differ", "fix": False})
            order = _order(ref, g)
            if order != list(range(len(gc))) and sorted(len(gc[j]) for j in order) == sorted(len(c) for c in rc) and all(len(gc[j]) == len(rc[i]) for i, j in enumerate(order)):
                issues.append({"kind": "order", "master": where, "text": "contours are in another order", "fix": True})
                gc = [gc[j] for j in order]
            for i, (a, b) in enumerate(zip(rc, gc)):
                if len(a) != len(b):
                    issues.append({"kind": "points", "master": where, "contour": i, "text": "contour %d has %d points, %d in %s" % (i + 1, len(b), len(a), srcs[0][2]), "fix": False})
                    continue
                if (_area(a) > 0) != (_area(b) > 0):
                    issues.append({"kind": "direction", "master": where, "contour": i, "text": "contour %d runs the other way" % (i + 1), "fix": True})
                    continue
                if [p.get("type") is not None for p in a] != [p.get("type") is not None for p in b]:
                    k = _best_start(ref, a, g, b)
                    issues.append({"kind": "start" if k else "types", "master": where, "contour": i,
                                   "text": "contour %d starts at another point" % (i + 1) if k else "contour %d has curves where %s has lines" % (i + 1, srcs[0][2]), "fix": bool(k)})
                elif _best_start(ref, a, g, b):
                    issues.append({"kind": "start", "master": where, "contour": i, "text": "contour %d starts at another point" % (i + 1), "fix": True})
            names_a = {a.get("name") for a in ref.get("anchors", [])}
            names_b = {a.get("name") for a in g.get("anchors", [])}
            if names_a != names_b:
                issues.append({"kind": "anchors", "master": where, "text": "anchors differ: %s" % ", ".join(sorted((names_a ^ names_b) - {None})), "fix": False})
        if not issues and any(g.get("booleans") for _, g, _ in srcs):
            from app.doc import booleans

            issues += (booleans.check_glyph(project, name) or {}).get("issues", [])
        hard = [i for i in issues if i["kind"] in ("contours", "points", "types", "components", "local", "skins", "boolean")]
        kinks = [] if hard or issues else _kinks(project, name, srcs)
        if issues or kinks:
            report.append({"glyph": name, "compatible": not hard and not issues, "issues": issues, "kinks": kinks})
    bad = [r for r in report if not r["compatible"]]
    return {"glyphs": len(targets), "incompatible": len(bad), "warnings": sum(len(r["kinks"]) for r in report), "report": report[:2000]}


def fix_glyph(ref: dict, g: dict) -> dict | None:
    rc, gc = ref.get("contours", []), g.get("contours", [])
    if len(rc) != len(gc):
        return None
    order = _order(ref, g)
    gc = [copy.deepcopy(gc[j]) for j in order]
    out = []
    for a, b in zip(rc, gc):
        if len(a) == len(b) and (_area(a) > 0) != (_area(b) > 0):
            b = outline.reversed_direction(b)
        if len(a) == len(b):
            k = _best_start(ref, a, g, b)
            b = b[k:] + b[:k]
        out.append(b)
    fixed = dict(g)
    fixed["contours"] = out
    return fixed if out != g.get("contours", []) else None


def instance_glyph(project: dict, name: str, location: dict, design_coords: bool = False) -> dict:
    srcs = sources(project, name)
    if not srcs:
        raise ModelError("There is no glyph %s." % name)
    if len(srcs) == 1 or not project["axes"]:
        return copy.deepcopy(srcs[0][1])
    loc = location if design_coords else user_to_design(project, location)
    sig = signature(srcs[0][1])
    for _, g, where in srcs[1:]:
        if signature(g) != sig and [len(c) for c in g.get("contours", [])] != [len(c) for c in srcs[0][1].get("contours", [])]:
            raise ModelError("%s is not compatible in %s; run interp.check." % (name, where))
    sc = scalars(project, [s[0] for s in srcs], loc)
    ref = srcs[0][1]
    out = copy.deepcopy(ref)
    for ci, c in enumerate(out.get("contours", [])):
        for pi, p in enumerate(c):
            p["x"] = outline._num(round(sum(s * g["contours"][ci][pi]["x"] for s, (_, g, _) in zip(sc, srcs)), 2))
            p["y"] = outline._num(round(sum(s * g["contours"][ci][pi]["y"] for s, (_, g, _) in zip(sc, srcs)), 2))
    out["width"] = outline._num(round(sum(s * g.get("width", 0) for s, (_, g, _) in zip(sc, srcs)), 2))
    out["components"] = varc.blend_components([g for _, g, _ in srcs], sc)
    if ref.get("localMasters"):
        local = []
        for li, lm in enumerate(ref["localMasters"]):
            many = [next((x for x in g.get("localMasters") or [] if x.get("name") == lm.get("name")), lm) for _, g, _ in srcs]
            try:
                local.append(dict(varc.blend_glyph(many, sc), name=lm.get("name"), location=copy.deepcopy(lm.get("location") or {})))
            except ModelError:
                local.append(copy.deepcopy(lm))
        out["localMasters"] = local
    if "skinOutline" in ref:
        many = [g.get("skinOutline") or [] for _, g, _ in srcs]
        if all(varc.shape(m) == varc.shape(many[0]) for m in many[1:]):
            out["skinOutline"] = varc._blend_points(many[0], many, sc)
    common = set.intersection(*[{a.get("name") for a in g.get("anchors", [])} for _, g, _ in srcs])
    anchors = []
    for a in ref.get("anchors", []):
        if a.get("name") in common:
            vals = [next(b for b in g.get("anchors", []) if b.get("name") == a.get("name")) for _, g, _ in srcs]
            anchors.append({"name": a.get("name"), "x": outline._num(round(sum(s * v["x"] for s, v in zip(sc, vals)), 2)), "y": outline._num(round(sum(s * v["y"] for s, v in zip(sc, vals)), 2))})
    out["anchors"] = anchors
    if (ref.get("icon") or {}).get("layers"):
        from app.doc.paint import blend_layers

        out["icon"] = dict(out["icon"], layers=blend_layers(ref["icon"]["layers"], [(g.get("icon") or {}).get("layers") or [] for _, g, _ in srcs], sc))
    if _live(srcs):
        from app.cmd.commands.icon import generate

        stroke = copy.deepcopy(ref["icon"]["stroke"])
        stroke["source"] = out["contours"]
        from app.doc.model import icons_settings

        base = float(icons_settings(project)["stroke"]["width"])
        stroke["width"] = round(sum(s * float(g["icon"]["stroke"].get("width", base)) for s, (_, g, _) in zip(sc, srcs)), 4)
        out["icon"] = dict(ref.get("icon") or {}, stroke=stroke)
        out["contours"] = generate(project, stroke)
    return out


def instance_project(project: dict, location: dict, names: list | None = None, design_coords: bool = False) -> dict:
    loc = location if design_coords else user_to_design(project, location)
    out = copy.deepcopy({k: v for k, v in project.items() if k != "masters"})
    first = project["masters"][0]
    glyphs = {}
    for n in project["glyphOrder"]:
        if names is not None and n not in names:
            glyphs[n] = first["glyphs"][n]
            continue
        try:
            glyphs[n] = instance_glyph(project, n, loc, design_coords=True)
        except ModelError:
            glyphs[n] = copy.deepcopy(first["glyphs"][n])
    sc = scalars(project, [m["location"] for m in project["masters"]], loc)
    kern: dict = {}
    pairs = {(l, r) for m in project["masters"] for l, rs in (m.get("kerning") or {}).items() for r in rs}
    for l, r in pairs:
        v = sum(s * (m.get("kerning") or {}).get(l, {}).get(r, 0) for s, m in zip(sc, project["masters"]))
        if round(v):
            kern.setdefault(l, {})[r] = outline._num(round(v))
    master = {"name": "Instance", "location": loc, "info": copy.deepcopy(first["info"]), "glyphs": glyphs, "kerning": kern}
    from app.doc.tthints import blend

    hinting = blend(project, sc)
    if hinting is not None:
        master["ttHinting"] = hinting
    out["masters"] = [master]
    out["axes"] = []
    out["sparse"] = []
    return out
