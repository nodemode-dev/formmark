import contextlib
import contextvars
import copy
import math

from fontTools.misc.transform import DecomposedTransform, Transform
from fontTools.pens.pointPen import SegmentToPointPen
from fontTools.pens.transformPen import TransformPen
from fontTools.varLib.models import VariationModel, normalizeValue

from app.doc import outline
from app.doc.model import ModelError

PARTS = {"x": 0, "y": 0, "scaleX": 1, "scaleY": 1, "rotation": 0, "skewX": 0, "skewY": 0, "centerX": 0, "centerY": 0}
AXES_MAX = 8
LOCAL_MAX = 64
AT: contextvars.ContextVar = contextvars.ContextVar("formmark_varc_at", default=None)


@contextlib.contextmanager
def using(project: dict | None, at: dict | None = None):
    a = outline.FONT.set(project)
    b = AT.set(at)
    try:
        yield
    finally:
        AT.reset(b)
        outline.FONT.reset(a)


def matrix(parts: dict) -> list:
    p = {**PARTS, **(parts or {})}
    t = DecomposedTransform(translateX=p["x"], translateY=p["y"], rotation=p["rotation"], scaleX=p["scaleX"], scaleY=p["scaleY"],
                            skewX=p["skewX"], skewY=p["skewY"], tCenterX=p["centerX"], tCenterY=p["centerY"]).toTransform()
    return [outline._num(round(v, 6)) for v in t]


def parts_of(comp: dict) -> dict:
    if comp.get("parts"):
        return {**PARTS, **comp["parts"]}
    d = Transform(*(comp.get("transform") or outline.IDENTITY)).toDecomposed()
    return {"x": d.translateX, "y": d.translateY, "scaleX": d.scaleX, "scaleY": d.scaleY, "rotation": d.rotation,
            "skewX": d.skewX, "skewY": d.skewY, "centerX": 0, "centerY": 0}


def clean_parts(given: dict) -> dict:
    out = {}
    for k, v in (given or {}).items():
        if k in PARTS:
            f = float(v)
            if not math.isfinite(f):
                raise ModelError("A component's %s is a finite number." % k)
            out[k] = outline._num(round(f, 4))
    return {**PARTS, **out}


def clean_axis(a: dict) -> dict:
    name = str(a.get("name") or "").strip()[:31]
    if not name:
        raise ModelError("A glyph axis needs a name, like length or width.")
    try:
        lo, de, hi = float(a.get("minimum", 0)), float(a.get("default", a.get("minimum", 0))), float(a.get("maximum", 100))
    except (TypeError, ValueError):
        raise ModelError("A glyph axis's minimum, default and maximum are numbers.") from None
    if not lo <= de <= hi or lo == hi:
        raise ModelError("Glyph axis %s needs minimum <= default <= maximum, with minimum below maximum." % name)
    return {"name": name, "minimum": outline._num(lo), "default": outline._num(de), "maximum": outline._num(hi)}


def axes_of(g: dict) -> list:
    return list(g.get("axes") or [])


def triples(g: dict) -> dict:
    return {a["name"]: (a["minimum"], a["default"], a["maximum"]) for a in axes_of(g)}


def _norm(tri: dict, loc: dict) -> dict:
    return {k: normalizeValue(float(v), tri[k]) for k, v in loc.items() if k in tri and normalizeValue(float(v), tri[k])}


def _key(c: dict) -> tuple:
    return tuple(sorted((k, round(float(v), 6)) for k, v in (c or {}).items()))


def blend_components(sources: list, scalars: list) -> list:
    ref = sources[0].get("components", [])
    out = []
    for ki, comp in enumerate(ref):
        new = copy.deepcopy(comp)
        others = [s.get("components", [])[ki] if ki < len(s.get("components", [])) else comp for s in sources]
        if all(o.get("parts") for o in others):
            parts = {k: outline._num(round(sum(s * float(o["parts"].get(k, d)) for s, o in zip(scalars, others)), 4)) for k, d in PARTS.items()}
            new["parts"] = parts
            new["transform"] = matrix(parts)
        else:
            new["transform"] = [outline._num(round(sum(s * (o.get("transform") or outline.IDENTITY)[t] for s, o in zip(scalars, others)), 4)) for t in range(6)]
            new.pop("parts", None)
        keys = set().union(*[set(o.get("location") or {}) for o in others])
        if keys:
            loc = {}
            for k in sorted(keys):
                vals = [float((o.get("location") or {}).get(k, (comp.get("location") or {}).get(k, 0))) for o in others]
                loc[k] = outline._num(round(sum(s * v for s, v in zip(scalars, vals)), 4))
            new["location"] = loc
        out.append(new)
    return out


def _blend_points(ref: list, many: list, scalars: list) -> list:
    out = copy.deepcopy(ref)
    for ci, c in enumerate(out):
        for pi, p in enumerate(c):
            p["x"] = outline._num(round(sum(s * g[ci][pi]["x"] for s, g in zip(scalars, many)), 2))
            p["y"] = outline._num(round(sum(s * g[ci][pi]["y"] for s, g in zip(scalars, many)), 2))
    return out


def shape(contours: list) -> list:
    return [[p.get("type") is not None for p in c] for c in contours or []]


def blend_glyph(sources: list, scalars: list) -> dict:
    ref = sources[0]
    if any(shape(s.get("contours")) != shape(ref.get("contours")) for s in sources[1:]):
        raise ModelError("the drawings do not have the same contours and points")
    if any([c["base"] for c in s.get("components", [])] != [c["base"] for c in ref.get("components", [])] for s in sources[1:]):
        raise ModelError("the drawings do not have the same components")
    out = copy.deepcopy(ref)
    out["contours"] = _blend_points(ref.get("contours", []), [s.get("contours", []) for s in sources], scalars)
    out["width"] = outline._num(round(sum(s * float(g.get("width", 0)) for s, g in zip(scalars, sources)), 2))
    out["components"] = blend_components(sources, scalars)
    names = [a.get("name") for a in ref.get("anchors", [])]
    common = [n for n in names if all(any(a.get("name") == n for a in s.get("anchors", [])) for s in sources)]
    out["anchors"] = []
    for n in common:
        vals = [next(a for a in s.get("anchors", []) if a.get("name") == n) for s in sources]
        out["anchors"].append({"name": n, "x": outline._num(round(sum(s * v["x"] for s, v in zip(scalars, vals)), 2)),
                               "y": outline._num(round(sum(s * v["y"] for s, v in zip(scalars, vals)), 2))})
    if "skinOutline" in ref:
        many = [s.get("skinOutline") or [] for s in sources]
        if all(shape(m) == shape(many[0]) for m in many[1:]):
            out["skinOutline"] = _blend_points(many[0], many, scalars)
    return out


def local_sources(g: dict) -> list:
    tri = triples(g)
    out = [({}, g)]
    for lm in g.get("localMasters") or []:
        out.append((_norm(tri, lm.get("location") or {}), lm))
    return out


def local_scalars(g: dict, loc: dict) -> tuple:
    tri = triples(g)
    srcs = local_sources(g)
    norm = _norm(tri, {k: v for k, v in (loc or {}).items() if k in tri})
    if not norm or len(srcs) < 2:
        return srcs, None
    model = VariationModel([s[0] for s in srcs], axisOrder=list(tri))
    return srcs, model.getMasterScalars(norm)


def local_instance(g: dict, loc: dict) -> dict:
    srcs, sc = local_scalars(g, loc)
    if sc is None:
        return g
    try:
        out = blend_glyph([s[1] for s in srcs], sc)
    except ModelError:
        return g
    for k in ("axes", "localMasters"):
        out.pop(k, None)
    return out


def _context_location(glyphs: dict):
    at = AT.get()
    project = outline.FONT.get()
    if project is None:
        return None, None
    if at is not None:
        return project, at
    for m in project["masters"]:
        if m["glyphs"] is glyphs:
            return project, dict(m["location"])
    return None, None


def font_design(project: dict, loc: dict) -> dict:
    from app.doc import interp

    return interp.user_to_design(project, loc)


def component_glyph(comp: dict, glyphs: dict):
    base = glyphs.get(comp["base"])
    if base is None:
        return None
    loc = comp.get("location") or {}
    if not loc:
        return base
    tri = triples(base)
    font = {k: v for k, v in loc.items() if k not in tri}
    if font:
        project, at = _context_location(glyphs)
        if project is not None:
            names = {a["name"] for a in project["axes"]}
            want = {k: v for k, v in font.items() if k in names}
            if want:
                from app.doc import interp

                target = dict(at)
                target.update(font_design(project, want))
                try:
                    base = interp.instance_glyph(project, comp["base"], target, design_coords=True)
                except ModelError:
                    pass
    if tri:
        base = local_instance(base, {k: v for k, v in loc.items() if k in tri})
    return base


def is_variable(comp: dict, glyphs: dict) -> bool:
    loc = comp.get("location") or {}
    if not loc:
        return False
    base = glyphs.get(comp["base"]) or {}
    tri = triples(base)
    for k, v in loc.items():
        if k not in tri or abs(float(v) - tri[k][1]) > 1e-9:
            return True
    return False


def needs_flatten(g: dict, glyphs: dict) -> bool:
    return bool(g.get("skins")) or any(is_variable(c, glyphs) for c in g.get("components", []))


def flatten_glyph(g: dict, glyphs: dict) -> dict:
    out = {k: copy.deepcopy(v) for k, v in g.items() if k not in ("components", "contours", "skins", "skinOutline", "axes", "localMasters")}
    skinned = {s["contour"] for s in g.get("skins") or []}
    contours = [copy.deepcopy(c) for i, c in enumerate(g.get("contours", [])) if i not in skinned] + copy.deepcopy(g.get("skinOutline") or [] if skinned else [])
    comps = []
    for c in g.get("components", []):
        if not is_variable(c, glyphs):
            comps.append({k: copy.deepcopy(v) for k, v in c.items() if k == "base" or k == "transform"})
            continue
        base = component_glyph(c, glyphs)
        if base is None:
            continue
        collect = outline.Collect()
        outline.draw(base, glyphs, TransformPen(SegmentToPointPen(collect), tuple(c.get("transform") or outline.IDENTITY)), 1)
        contours += collect.contours
    out["contours"] = contours
    out["components"] = comps
    return out


def flatten_glyphs(project: dict, glyphs: dict, at: dict, names=None) -> dict:
    out = {}
    with using(project, at):
        for n in (names if names is not None else list(glyphs)):
            g = glyphs.get(n)
            if g is not None and (needs_flatten(g, glyphs) or g.get("axes") or g.get("localMasters")):
                out[n] = flatten_glyph(g, glyphs)
    return out


def has_variation(project: dict) -> bool:
    for m in project["masters"]:
        for g in m["glyphs"].values():
            if g.get("skins") or g.get("axes") or g.get("localMasters") or any(c.get("location") for c in g.get("components", [])):
                return True
    return False


def flatten_project(project: dict) -> dict:
    if not has_variation(project):
        return project
    out = copy.deepcopy(project)
    for i, m in enumerate(project["masters"]):
        out["masters"][i]["glyphs"].update(flatten_glyphs(project, m["glyphs"], dict(m["location"])))
    if project.get("sparse"):
        from app.doc import interp

        for n, s in enumerate(project["sparse"]):
            view = interp.instance_project(project, s["location"], design_coords=True)["masters"][0]["glyphs"]
            view.update(s["glyphs"])
            out["sparse"][n]["glyphs"].update(flatten_glyphs(project, view, dict(s["location"]), list(s["glyphs"])))
    return out


def flatten_instance(project: dict, single: dict, at: dict) -> dict:
    if not has_variation(project):
        return single
    glyphs = single["masters"][0]["glyphs"]
    glyphs.update(flatten_glyphs(project, glyphs, at))
    return single


def check_glyph(name: str, srcs: list, glyphs_of) -> list:
    issues = []
    ref_where = srcs[0][2]
    ref = srcs[0][1]
    for g, where in [(s[1], s[2]) for s in srcs]:
        for lm in g.get("localMasters") or []:
            if shape(lm.get("contours")) != shape(g.get("contours")) or [c["base"] for c in lm.get("components", [])] != [c["base"] for c in g.get("components", [])]:
                issues.append({"kind": "local", "master": where, "text": "glyph layer %s does not match the glyph's own drawing" % lm.get("name"), "fix": False})
    for _, g, where in srcs[1:]:
        if _axes_key(g) != _axes_key(ref):
            issues.append({"kind": "local", "master": where, "text": "the glyph axes differ from %s" % ref_where, "fix": False})
        elif [(lm.get("name"), _key(lm.get("location"))) for lm in g.get("localMasters") or []] != [(lm.get("name"), _key(lm.get("location"))) for lm in ref.get("localMasters") or []]:
            issues.append({"kind": "local", "master": where, "text": "the glyph layers differ from %s" % ref_where, "fix": False})
        rc, gc = ref.get("components", []), g.get("components", [])
        if len(rc) == len(gc):
            for i, (a, b) in enumerate(zip(rc, gc)):
                if set(a.get("location") or {}) != set(b.get("location") or {}):
                    issues.append({"kind": "components", "master": where, "text": "component %d (%s) sets other axes than in %s" % (i + 1, a["base"], ref_where), "fix": False})
        if shape(g.get("skinOutline")) != shape(ref.get("skinOutline")) or [(s["contour"], s["skin"]) for s in g.get("skins") or []] != [(s["contour"], s["skin"]) for s in ref.get("skins") or []]:
            issues.append({"kind": "skins", "master": where, "text": "the skins do not match %s" % ref_where, "fix": False})
    return issues


def _axes_key(g: dict) -> list:
    return [(a["name"], a["minimum"], a["default"], a["maximum"]) for a in axes_of(g)]
