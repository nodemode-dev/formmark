import copy
import json
import re

from app.cmd.commands.component import clean_location, users_of
from app.cmd.commands.glyph import MASTER, NAME, _have
from app.cmd.registry import CommandError, Param, command
from app.doc import model, outline, varc
from app.doc.model import ModelError

AXIS = Param("axis", "string", "The glyph axis's name, like length or width.", True, 31)
LAYER = Param("layer", "string", "The glyph layer's name, like long or wide.", True, 40)
PART_PARAMS = (("x", "x"), ("y", "y"), ("scale_x", "scaleX"), ("scale_y", "scaleY"), ("rotation", "rotation"),
               ("skew_x", "skewX"), ("skew_y", "skewY"), ("center_x", "centerX"), ("center_y", "centerY"))


def _parse(text: str) -> dict:
    text = (text or "").strip()
    if not text:
        return {}
    if text.startswith("{"):
        try:
            given = json.loads(text)
        except ValueError:
            raise CommandError("location is Axis=value pairs like length=80, or a JSON object.") from None
        if not isinstance(given, dict):
            raise CommandError("location is Axis=value pairs like length=80, or a JSON object.")
        return given
    out = {}
    for part in re.split(r"[,;]+", text):
        if not part.strip():
            continue
        if "=" not in part:
            raise CommandError("Write each position as axis=value: %s" % part.strip())
        k, v = part.split("=", 1)
        try:
            out[k.strip()] = float(v)
        except ValueError:
            raise CommandError("%s is not a number." % v.strip()) from None
    return out


def _local_location(g: dict, text: str) -> dict:
    tri = varc.triples(g)
    loc = _parse(text)
    for k, v in loc.items():
        if k not in tri:
            raise CommandError("The glyph has no axis %s; its axes are %s." % (k, ", ".join(tri) or "none yet"))
        lo, _, hi = tri[k]
        if not lo <= float(v) <= hi:
            raise CommandError("%s=%g is outside the axis, %g to %g." % (k, float(v), lo, hi))
    return {k: outline._num(float(v)) for k, v in loc.items()}


def _set_all(doc, name: str, fn) -> None:
    for i, m in enumerate(doc.data["masters"]):
        g = copy.deepcopy(m["glyphs"][name])
        fn(g, i)
        doc.set(("masters", i, "glyphs", name), g)


def _rename_in_users(doc, name: str, old: str, new: str | None) -> int:
    changed = 0
    for i, m in enumerate(doc.data["masters"]):
        for uname in users_of(m["glyphs"], name):
            g = m["glyphs"][uname]
            if not any(c["base"] == name and old in (c.get("location") or {}) for c in g.get("components", [])):
                continue
            g = copy.deepcopy(g)
            for c in g["components"]:
                if c["base"] == name and old in (c.get("location") or {}):
                    v = c["location"].pop(old)
                    if new:
                        c["location"][new] = v
                    if not c["location"]:
                        c.pop("location")
            doc.set(("masters", i, "glyphs", uname), g)
            changed += 1
    return changed


@command("glyph.add_axis", "Add Glyph Axis",
         "Give a glyph an axis of its own, like length or width, in every master, so it can have glyph layers along it and be used at different places on it by each variable component. Values are in the glyph's own units, whatever you choose; the glyph's drawing is the default.",
         params=(NAME, AXIS, Param("minimum", "number", "Lowest value; 0 when left out.", False), Param("default", "number", "Where the glyph's own drawing sits; the minimum when left out.", False),
                 Param("maximum", "number", "Highest value; 100 when left out.", False)), destructive=False, idempotent=False)
def add_axis(doc, name: str, axis: str, minimum: float = 0, default: float | None = None, maximum: float = 100) -> dict:
    data = doc.need()
    _have(doc, name)
    g = data["masters"][0]["glyphs"][name]
    try:
        new = varc.clean_axis({"name": axis, "minimum": minimum, "default": minimum if default is None else default, "maximum": maximum})
    except ModelError as exc:
        raise CommandError(str(exc)) from None
    if any(a["name"] == new["name"] for a in varc.axes_of(g)):
        raise CommandError("%s already has an axis %s." % (name, new["name"]))
    if len(varc.axes_of(g)) >= varc.AXES_MAX:
        raise CommandError("A glyph has at most %d axes." % varc.AXES_MAX)
    if any(a["name"] == new["name"] for a in data["axes"]):
        raise CommandError("%s is a font axis; give the glyph axis another name." % new["name"])
    _set_all(doc, name, lambda gg, i: gg.__setitem__("axes", varc.axes_of(gg) + [dict(new)]))
    return {"name": name, "axes": varc.axes_of(doc.data["masters"][0]["glyphs"][name])}


@command("glyph.set_axis", "Change Glyph Axis",
         "Rename a glyph axis or change its range or default in every master; glyph layers and the variable components that use the glyph follow a rename.",
         params=(NAME, AXIS, Param("new_name", "string", "A new name.", False, 31), Param("minimum", "number", "Lowest value.", False),
                 Param("default", "number", "Default value.", False), Param("maximum", "number", "Highest value.", False)), destructive=False, idempotent=False)
def set_axis(doc, name: str, axis: str, new_name: str = "", minimum: float | None = None, default: float | None = None, maximum: float | None = None) -> dict:
    data = doc.need()
    _have(doc, name)
    g = data["masters"][0]["glyphs"][name]
    old = next((a for a in varc.axes_of(g) if a["name"] == axis), None)
    if old is None:
        raise CommandError("%s has no axis %s." % (name, axis))
    want = dict(old)
    for k, v in (("minimum", minimum), ("default", default), ("maximum", maximum)):
        if v is not None:
            want[k] = v
    if new_name.strip():
        want["name"] = new_name.strip()
    try:
        want = varc.clean_axis(want)
    except ModelError as exc:
        raise CommandError(str(exc)) from None
    if want["name"] != axis and any(a["name"] == want["name"] for a in varc.axes_of(g)):
        raise CommandError("%s already has an axis %s." % (name, want["name"]))
    for lm in g.get("localMasters") or []:
        v = (lm.get("location") or {}).get(axis)
        if v is not None and not want["minimum"] <= v <= want["maximum"]:
            raise CommandError("Glyph layer %s sits at %s=%g, outside the new range." % (lm.get("name"), axis, v))

    def change(gg, i):
        gg["axes"] = [want if a["name"] == axis else a for a in varc.axes_of(gg)]
        for lm in gg.get("localMasters") or []:
            if axis in (lm.get("location") or {}):
                lm["location"][want["name"]] = lm["location"].pop(axis)

    _set_all(doc, name, change)
    users = _rename_in_users(doc, name, axis, want["name"]) if want["name"] != axis else 0
    return {"name": name, "axis": want, "usersChanged": users}


@command("glyph.remove_axis", "Remove Glyph Axis",
         "Remove a glyph axis in every master. Glyph layers placed only on it are removed with it, and the variable components that set it stop doing so.",
         params=(NAME, AXIS), destructive=True, idempotent=False)
def remove_axis(doc, name: str, axis: str) -> dict:
    data = doc.need()
    _have(doc, name)
    if not any(a["name"] == axis for a in varc.axes_of(data["masters"][0]["glyphs"][name])):
        raise CommandError("%s has no axis %s." % (name, axis))
    dropped = []

    def change(gg, i):
        gg["axes"] = [a for a in varc.axes_of(gg) if a["name"] != axis]
        keep = []
        for lm in gg.get("localMasters") or []:
            loc = {k: v for k, v in (lm.get("location") or {}).items() if k != axis}
            if loc:
                keep.append(dict(lm, location=loc))
            elif i == 0:
                dropped.append(lm.get("name"))
        gg["localMasters"] = keep
        for k in ("axes", "localMasters"):
            if not gg[k]:
                gg.pop(k)

    _set_all(doc, name, change)
    users = _rename_in_users(doc, name, axis, None)
    return {"name": name, "removedLayers": dropped, "usersChanged": users}


@command("glyph.add_local_master", "Add Glyph Layer",
         "Add a glyph layer at a place on the glyph's own axes, in every master: a second drawing of the glyph, such as a long stroke beside the short default, that variable components interpolate to. It starts as a copy of the glyph's drawing, or of the glyph as interpolated there when from is instance.",
         params=(NAME, LAYER, Param("location", "string", "Where it sits on the glyph's axes, like length=100.", True, 400),
                 Param("source", "string", "default copies the glyph's own drawing, instance its interpolation at the place; default when left out.", False, 10)),
         destructive=False, idempotent=False)
def add_local_master(doc, name: str, layer: str, location: str, source: str = "default") -> dict:
    data = doc.need()
    _have(doc, name)
    g = data["masters"][0]["glyphs"][name]
    if not varc.axes_of(g):
        raise CommandError("%s has no axes of its own yet; add one with glyph.add_axis." % name)
    layer = layer.strip()[:40]
    if not layer:
        raise CommandError("A glyph layer needs a name.")
    if any(lm.get("name") == layer for lm in g.get("localMasters") or []):
        raise CommandError("%s already has a glyph layer %s." % (name, layer))
    if len(g.get("localMasters") or []) >= varc.LOCAL_MAX:
        raise CommandError("A glyph has at most %d glyph layers." % varc.LOCAL_MAX)
    loc = _local_location(g, location)
    tri = varc.triples(g)
    if not any(abs(float(v) - tri[k][1]) > 1e-9 for k, v in loc.items()):
        raise CommandError("A glyph layer sits away from the default; the glyph's own drawing is the default.")
    if any(varc._key(lm.get("location")) == varc._key(loc) for lm in g.get("localMasters") or []):
        raise CommandError("Another glyph layer of %s already sits there." % name)
    if source not in ("default", "instance"):
        raise CommandError("source is default or instance.")

    def change(gg, i):
        base = varc.local_instance(gg, loc) if source == "instance" else gg
        new = {"name": layer, "location": dict(loc), "width": base.get("width", 0), "contours": copy.deepcopy(base.get("contours", [])),
               "components": copy.deepcopy(base.get("components", [])), "anchors": copy.deepcopy(base.get("anchors", []))}
        gg["localMasters"] = list(gg.get("localMasters") or []) + [new]

    _set_all(doc, name, change)
    return {"name": name, "layer": layer, "location": loc}


@command("glyph.set_local_master", "Draw Glyph Layer",
         "Replace a glyph layer's drawing in one master, from SVG path data with y up or points as JSON like glyph.set_outline takes, set its advance width, or move it on the glyph's axes (in every master). It must keep the glyph's contours, points and components to interpolate.",
         params=(NAME, LAYER, Param("svg_path", "string", "SVG path data, y up, in font units.", False, 400000),
                 Param("points", "string", "Contours as JSON: [[[x, y, type, smooth], ...], ...].", False, 400000),
                 Param("width", "number", "The advance width there.", False), Param("location", "string", "A new place on the glyph's axes, like length=120.", False, 400), MASTER),
         destructive=False, idempotent=True)
def set_local_master(doc, name: str, layer: str, svg_path: str = "", points: str = "", width: float | None = None, location: str = "", master: str = "") -> dict:
    data = doc.need()
    _have(doc, name)
    i = model.master_index(data, master or None)
    g = copy.deepcopy(data["masters"][i]["glyphs"][name])
    lms = g.get("localMasters") or []
    k = next((n for n, lm in enumerate(lms) if lm.get("name") == layer), None)
    if k is None:
        raise CommandError("%s has no glyph layer %s." % (name, layer))
    if svg_path and points:
        raise CommandError("Give svg_path or points, not both.")
    if svg_path:
        lms[k]["contours"] = outline.from_svg(svg_path, None)
    elif points:
        try:
            lms[k]["contours"] = model.clean_contours(json.loads(points))
        except ValueError:
            raise CommandError("points is not valid JSON.") from None
    if width is not None:
        lms[k]["width"] = outline._num(width)
    doc.set(("masters", i, "glyphs", name), g)
    if location.strip():
        loc = _local_location(g, location)
        if any(n != k and varc._key(lm.get("location")) == varc._key(loc) for n, lm in enumerate(lms)):
            raise CommandError("Another glyph layer of %s already sits there." % name)

        def move(gg, j):
            for lm in gg.get("localMasters") or []:
                if lm.get("name") == layer:
                    lm["location"] = dict(loc)

        _set_all(doc, name, move)
    lm = next(x for x in doc.data["masters"][i]["glyphs"][name]["localMasters"] if x.get("name") == layer)
    return {"name": name, "layer": layer, "location": lm["location"], "contours": len(lm.get("contours", [])), "width": lm.get("width", 0)}


@command("glyph.remove_local_master", "Remove Glyph Layer", "Remove a glyph layer in every master.",
         params=(NAME, LAYER), destructive=True, idempotent=False)
def remove_local_master(doc, name: str, layer: str) -> dict:
    data = doc.need()
    _have(doc, name)
    if not any(lm.get("name") == layer for lm in data["masters"][0]["glyphs"][name].get("localMasters") or []):
        raise CommandError("%s has no glyph layer %s." % (name, layer))

    def change(gg, i):
        gg["localMasters"] = [lm for lm in gg.get("localMasters") or [] if lm.get("name") != layer]
        if not gg["localMasters"]:
            gg.pop("localMasters")

    _set_all(doc, name, change)
    return {"name": name, "removed": layer}


@command("glyph.local_instance", "Glyph at a Place on Its Axes",
         "Answer a glyph interpolated at a place on its own axes in one master, as a variable component would draw it: SVG path data with y up, width and contours.",
         params=(NAME, Param("location", "string", "Places on the glyph's axes, like length=60; the default for axes left out.", False, 400), MASTER),
         read_only=True, destructive=False, idempotent=True)
def local_instance(doc, name: str, location: str = "", master: str = "") -> dict:
    data = doc.need()
    _have(doc, name)
    i = model.master_index(data, master or None)
    glyphs = data["masters"][i]["glyphs"]
    loc = _local_location(glyphs[name], location)
    g = varc.local_instance(glyphs[name], loc)
    return {"name": name, "location": loc, "width": g.get("width", 0), "path": outline.svg_path(g, glyphs), "contours": g.get("contours", [])}


def _component_change(data, i: int, name: str, index: int, location: str, clear_location: bool, given: dict) -> dict:
    glyphs = data["masters"][i]["glyphs"]
    g = copy.deepcopy(glyphs[name])
    comps = g.get("components", [])
    if not 0 <= index < len(comps):
        raise CommandError("%s has %d components; index counts from 0." % (name, len(comps)))
    c = comps[index]
    if given:
        parts = varc.parts_of(c)
        parts.update({k: v for k, v in given.items()})
        try:
            c["parts"] = varc.clean_parts(parts)
        except (TypeError, ValueError, ModelError) as exc:
            raise CommandError(str(exc)) from None
        c["transform"] = varc.matrix(c["parts"])
    if clear_location:
        c.pop("location", None)
    if location.strip():
        loc = dict(c.get("location") or {})
        loc.update(clean_location(_parse(location), glyphs[c["base"]], data["axes"]))
        c["location"] = loc
    return g


def _given(**kw) -> dict:
    return {key: float(kw[p]) for p, key in PART_PARAMS if kw.get(p) is not None}


COMPONENT_PARAMS = (NAME, Param("index", "integer", "Which component, counting from 0 in the order glyph.get lists them.", True),
                    Param("location", "string", "Axis positions for this component, like length=80 or Weight=700: the base glyph's own axes, or the font's axes in user units.", False, 2000),
                    Param("clear_location", "boolean", "true makes it a plain component again before location is applied.", False),
                    Param("x", "number", "Horizontal offset.", False), Param("y", "number", "Vertical offset.", False),
                    Param("scale_x", "number", "Horizontal scale, 1 for none.", False), Param("scale_y", "number", "Vertical scale, 1 for none.", False),
                    Param("rotation", "number", "Rotation in degrees, counter-clockwise.", False), Param("skew_x", "number", "Horizontal skew in degrees.", False),
                    Param("skew_y", "number", "Vertical skew in degrees.", False), Param("center_x", "number", "The x the rotation, scale and skew turn about.", False),
                    Param("center_y", "number", "The y the rotation, scale and skew turn about.", False))


@command("glyph.set_component", "Set Variable Component",
         "Change one component of a glyph: its place on the base glyph's own axes or on the font's axes (which makes it a variable component, drawn live at that place), and its full transform as offset, scale, rotation, skew and centre. In one master, or every master with all_masters.",
         params=COMPONENT_PARAMS + (Param("all_masters", "boolean", "true changes every master; the given or first master when left out.", False), MASTER),
         destructive=False, idempotent=True)
def set_component(doc, name: str, index: int, location: str = "", clear_location: bool = False, x: float | None = None, y: float | None = None,
                  scale_x: float | None = None, scale_y: float | None = None, rotation: float | None = None, skew_x: float | None = None,
                  skew_y: float | None = None, center_x: float | None = None, center_y: float | None = None, all_masters: bool = False, master: str = "") -> dict:
    data = doc.need()
    _have(doc, name)
    given = _given(x=x, y=y, scale_x=scale_x, scale_y=scale_y, rotation=rotation, skew_x=skew_x, skew_y=skew_y, center_x=center_x, center_y=center_y)
    targets = range(len(data["masters"])) if all_masters and not master else [model.master_index(data, master or None)]
    for i in targets:
        doc.set(("masters", i, "glyphs", name), _component_change(data, i, name, index, location, clear_location, given))
    c = doc.data["masters"][targets[0]]["glyphs"][name]["components"][index]
    return {"name": name, "index": index, "component": c, "variable": varc.is_variable(c, doc.data["masters"][targets[0]]["glyphs"])}


@command("glyph.component_preview", "Preview Variable Component",
         "Answer how a glyph's components would draw with one component changed as glyph.set_component takes it, without changing anything: SVG path data with y up, for live sliders.",
         params=COMPONENT_PARAMS + (MASTER,), read_only=True, destructive=False, idempotent=True)
def component_preview(doc, name: str, index: int, location: str = "", clear_location: bool = False, x: float | None = None, y: float | None = None,
                      scale_x: float | None = None, scale_y: float | None = None, rotation: float | None = None, skew_x: float | None = None,
                      skew_y: float | None = None, center_x: float | None = None, center_y: float | None = None, master: str = "") -> dict:
    data = doc.need()
    _have(doc, name)
    i = model.master_index(data, master or None)
    given = _given(x=x, y=y, scale_x=scale_x, scale_y=scale_y, rotation=rotation, skew_x=skew_x, skew_y=skew_y, center_x=center_x, center_y=center_y)
    g = _component_change(data, i, name, index, location, clear_location, given)
    glyphs = data["masters"][i]["glyphs"]
    return {"name": name, "index": index, "componentsPath": outline.svg_path({"contours": [], "components": g["components"]}, glyphs)}


@command("glyph.variable_components", "Variable Components",
         "List where variable components are used: for one glyph, its own axes and glyph layers and its components with their places; or, with no name, every glyph that has axes or variable components.",
         params=(Param("name", "string", "One glyph; every glyph when left out.", False, 63), MASTER), read_only=True, destructive=False, idempotent=True)
def variable_components(doc, name: str = "", master: str = "") -> dict:
    data = doc.need()
    i = model.master_index(data, master or None)
    glyphs = data["masters"][i]["glyphs"]
    names = [_have(doc, name)] if name else data["glyphOrder"]
    out = []
    for n in names:
        g = glyphs[n]
        comps = [{"index": k, "base": c["base"], "location": c.get("location") or {}, "parts": varc.parts_of(c), "variable": varc.is_variable(c, glyphs)}
                 for k, c in enumerate(g.get("components", []))]
        if name or g.get("axes") or any(c["variable"] for c in comps):
            out.append({"name": n, "axes": varc.axes_of(g), "layers": [{"name": lm.get("name"), "location": lm.get("location")} for lm in g.get("localMasters") or []],
                        "components": comps, "usedBy": [u for u in users_of(glyphs, n) if any(c["base"] == n and c.get("location") for c in glyphs[u].get("components", []))] if g.get("axes") else []})
    return {"glyphs": out}
