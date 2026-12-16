import base64
import copy
import re

from fontTools.varLib.models import piecewiseLinearMap

from app.cmd.commands.glyph import MASTER, NAME, _have
from app.cmd.registry import CommandError, Param, command
from app.doc import compile, interp, model, outline

LOCATION = Param("location", "string", "Axis positions, like Weight=700, Width=100; axes left out sit at their default.", True, 2000)
REGISTERED = {"wght": "Weight", "wdth": "Width", "opsz": "Optical size", "ital": "Italic", "slnt": "Slant"}


def _location(doc, text: str, user: bool = True) -> dict:
    data = doc.need()
    axes = {a["name"]: a for a in data["axes"]}
    tags = {a["tag"]: a["name"] for a in data["axes"]}
    out = {}
    for part in re.split(r"[,;]+", text or ""):
        if not part.strip():
            continue
        if "=" not in part:
            raise CommandError("Write each position as Axis=value: %s" % part.strip())
        k, v = part.split("=", 1)
        k = tags.get(k.strip(), k.strip())
        if k not in axes:
            raise CommandError("There is no axis %s; the axes are %s." % (k, ", ".join(axes) or "none yet"))
        try:
            out[k] = float(v)
        except ValueError:
            raise CommandError("%s is not a number." % v.strip()) from None
    full = {a["name"]: a["default"] for a in data["axes"]}
    full.update(out)
    return interp.user_to_design(data, full) if user else full


def _axis(doc, name: str) -> tuple:
    for i, a in enumerate(doc.need()["axes"]):
        if a["name"] == name or a["tag"] == name:
            return i, a
    raise CommandError("There is no axis %s." % name)


def _relocate(doc, old: str, new: str | None) -> None:
    data = doc.data
    for i, m in enumerate(data["masters"]):
        loc = dict(m["location"])
        if old in loc:
            v = loc.pop(old)
            if new:
                loc[new] = v
            doc.set(("masters", i, "location"), loc)
    for key in ("instances", "sparse"):
        items = copy.deepcopy(data.get(key) or [])
        for it in items:
            if old in it.get("location", {}):
                v = it["location"].pop(old)
                if new:
                    it["location"][new] = v
        doc.set((key,), items)
    rules = copy.deepcopy(data.get("rules") or [])
    for r in rules:
        r["conditions"] = [dict(c, axis=new) if c["axis"] == old and new else c for c in r["conditions"] if new or c["axis"] != old]
    doc.set(("rules",), [r for r in rules if r["conditions"]])
    for i, m in enumerate(data["masters"]):
        for n, g in m["glyphs"].items():
            if not any(old in (c.get("location") or {}) and old not in {a["name"] for a in (m["glyphs"].get(c["base"]) or {}).get("axes") or []}
                       for c in g.get("components", [])):
                continue
            g = copy.deepcopy(g)
            for c in g["components"]:
                if old in (c.get("location") or {}) and old not in {a["name"] for a in (m["glyphs"].get(c["base"]) or {}).get("axes") or []}:
                    v = c["location"].pop(old)
                    if new:
                        c["location"][new] = v
                    if not c["location"]:
                        c.pop("location")
            doc.set(("masters", i, "glyphs", n), g)


@command("axis.add", "Add Axis",
         "Add a design axis with its tag, range and default, in user units (Weight 100 to 900, Width 50 to 200, Optical size in points). Registered tags are wght, wdth, opsz, ital and slnt; a custom tag is four capitals. Existing masters sit at the new axis's default.",
         params=(Param("tag", "string", "Four letters: wght, wdth, opsz, ital, slnt, or a custom tag in capitals.", True, 4),
                 Param("name", "string", "The axis name; the registered name when left out.", False, 63), Param("minimum", "number", "Lowest value.", True),
                 Param("default", "number", "The default value, where the default master sits.", True), Param("maximum", "number", "Highest value.", True),
                 Param("hidden", "boolean", "true hides the axis from font menus.", False)),
         destructive=False, idempotent=False)
def axis_add(doc, tag: str, minimum: float, default: float, maximum: float, name: str = "", hidden: bool = False) -> dict:
    data = doc.need()
    if not re.match(r"^[a-z]{4}$|^[A-Z][A-Z0-9]{3}$", tag):
        raise CommandError("An axis tag is a registered lowercase tag (wght, wdth, opsz, ital, slnt) or four capitals and digits starting with a capital.")
    if tag.islower() and tag not in REGISTERED:
        raise CommandError("%s is not a registered tag; custom tags are capitals, like GRAD." % tag)
    name = (name or REGISTERED.get(tag) or tag).strip()
    if any(a["tag"] == tag or a["name"] == name for a in data["axes"]):
        raise CommandError("The font already has that axis.")
    axis = model.clean_axis({"name": name, "tag": tag, "minimum": minimum, "default": default, "maximum": maximum, "hidden": hidden})
    doc.set(("axes",), data["axes"] + [axis])
    for i, m in enumerate(data["masters"]):
        loc = dict(m["location"])
        loc.setdefault(name, axis["default"])
        doc.set(("masters", i, "location"), loc)
    return {"axis": axis}


@command("axis.set", "Change Axis", "Change an axis's name, tag, range, default or whether it is hidden; locations follow a rename.",
         params=(Param("name", "string", "The axis name or tag now.", True, 63), Param("new_name", "string", "A new name.", False, 63),
                 Param("minimum", "number", "Lowest value.", False), Param("default", "number", "Default value.", False), Param("maximum", "number", "Highest value.", False),
                 Param("hidden", "boolean", "true hides it from font menus.", False)), destructive=False, idempotent=False)
def axis_set(doc, name: str, new_name: str = "", minimum: float | None = None, default: float | None = None, maximum: float | None = None, hidden: bool | None = None) -> dict:
    i, a = _axis(doc, name)
    fresh = dict(a)
    for k, v in (("minimum", minimum), ("default", default), ("maximum", maximum)):
        if v is not None:
            fresh[k] = v
    if hidden is not None:
        fresh["hidden"] = hidden
    if new_name and new_name != a["name"]:
        if any(x["name"] == new_name for x in doc.data["axes"]):
            raise CommandError("There is already an axis %s." % new_name)
        fresh["name"] = new_name
        _relocate(doc, a["name"], new_name)
    axes = list(doc.data["axes"])
    axes[i] = model.clean_axis(fresh)
    doc.set(("axes",), axes)
    return {"axis": axes[i]}


@command("axis.remove", "Remove Axis", "Remove an axis; refused while two masters would end up at the same place.",
         params=(Param("name", "string", "The axis name or tag.", True, 63),), destructive=True, idempotent=False)
def axis_remove(doc, name: str) -> dict:
    i, a = _axis(doc, name)
    rest = [x["name"] for x in doc.data["axes"] if x["name"] != a["name"]]
    seen = set()
    for m in doc.data["masters"]:
        key = tuple(round(m["location"].get(k, 0), 4) for k in rest)
        if key in seen:
            raise CommandError("Two masters differ only along %s; remove one of them first." % a["name"])
        seen.add(key)
    _relocate(doc, a["name"], None)
    doc.set(("axes",), [x for x in doc.data["axes"] if x["name"] != a["name"]])
    return {"removed": a["name"]}


@command("axis.set_map", "Axis Mapping",
         "Map user values to design values for an axis (the avar table), as user:design pairs like 100:20, 400:80, 900:200; the ends must include the minimum, default and maximum. Empty clears the mapping.",
         params=(Param("name", "string", "The axis name or tag.", True, 63), Param("map", "string", "Pairs user:design separated by commas.", False, 4000)),
         destructive=False, idempotent=True)
def axis_set_map(doc, name: str, map: str = "") -> dict:
    i, a = _axis(doc, name)
    pairs = []
    for part in [p for p in re.split(r"[,;\s]+", map or "") if p]:
        u, _, d = part.partition(":")
        try:
            pairs.append([float(u), float(d)])
        except ValueError:
            raise CommandError("Write each pair as user:design, like 400:80.") from None
    pairs.sort()
    if pairs:
        users = [p[0] for p in pairs]
        if a["minimum"] not in users or a["default"] not in users or a["maximum"] not in users:
            raise CommandError("The mapping must include the minimum %s, default %s and maximum %s." % (a["minimum"], a["default"], a["maximum"]))
        if any(b[1] < x[1] for x, b in zip(pairs, pairs[1:])):
            raise CommandError("Design values must rise with user values.")
    fresh = dict(a)
    fresh.pop("map", None)
    if pairs:
        fresh["map"] = pairs
    old = a.get("map") or []

    def move(v: float) -> float:
        user = piecewiseLinearMap(v, {d: u for u, d in old}) if old else v
        return interp.design(fresh, user)

    _remap(doc, a["name"], move)
    axes = list(doc.data["axes"])
    axes[i] = model.clean_axis(fresh)
    doc.set(("axes",), axes)
    return {"axis": axes[i], "masters": [{"name": m["name"], "location": m["location"]} for m in doc.data["masters"]]}


def _remap(doc, axis_name: str, move) -> None:
    data = doc.data
    for i, m in enumerate(data["masters"]):
        if axis_name in m["location"]:
            doc.set(("masters", i, "location"), dict(m["location"], **{axis_name: move(m["location"][axis_name])}))
    for key in ("instances", "sparse"):
        items = copy.deepcopy(data.get(key) or [])
        for it in items:
            if axis_name in it.get("location", {}):
                it["location"][axis_name] = move(it["location"][axis_name])
        doc.set((key,), items)
    rules = copy.deepcopy(data.get("rules") or [])
    for r in rules:
        for c in r["conditions"]:
            if c["axis"] == axis_name:
                c["minimum"], c["maximum"] = move(c["minimum"]), move(c["maximum"])
    doc.set(("rules",), rules)


@command("master.add", "Add Master",
         "Add a master at a place on the axes. Its glyphs, metrics and kerning are copied from another master, or interpolated (and extrapolated beyond the masters) at that place when from is instance.",
         params=(Param("name", "string", "The master's name, like Bold.", True, 63), LOCATION,
                 Param("source", "string", "A master to copy, or instance to interpolate; the default master when left out.", False, 63)),
         destructive=False, idempotent=False)
def master_add(doc, name: str, location: str, source: str = "") -> dict:
    data = doc.need()
    if not data["axes"]:
        raise CommandError("Add an axis first.")
    if any(m["name"] == name for m in data["masters"]):
        raise CommandError("There is already a master %s." % name)
    loc = _location(doc, location)
    if any(all(abs(m["location"].get(k, 0) - v) < 1e-6 for k, v in loc.items()) for m in data["masters"]):
        raise CommandError("A master is already at that place.")
    if source == "instance":
        made = interp.instance_project(data, loc, None, design_coords=True)["masters"][0]
    else:
        made = copy.deepcopy(data["masters"][model.master_index(data, source or None)])
    made["name"] = name
    made["location"] = loc
    made["info"]["styleName"] = name
    doc.set(("masters",), data["masters"] + [made])
    return {"master": name, "location": loc, "masters": [m["name"] for m in doc.data["masters"]]}


@command("master.extrapolate", "Extrapolate Master",
         "Make a new master beyond the existing ones, such as a Light or a Black from Regular and Bold, by extending the interpolation to that place.",
         params=(Param("name", "string", "The new master's name.", True, 63), LOCATION), destructive=False, idempotent=False)
def master_extrapolate(doc, name: str, location: str) -> dict:
    data = doc.need()
    if len(data["masters"]) < 2:
        raise CommandError("Extrapolating needs two masters.")
    loc = _location(doc, location)
    designs = {k: [m["location"].get(k) for m in data["masters"]] for k in loc}
    if all(min(v) <= loc[k] <= max(v) for k, v in designs.items()):
        raise CommandError("That place is between the masters; use master.add with source instance to interpolate.")
    report = interp.check(data)
    if report["incompatible"]:
        raise CommandError("%d glyphs are not compatible; run interp.check and interp.fix first." % report["incompatible"])
    user = _location(doc, location, user=False)
    axes = []
    for a in doc.data["axes"]:
        v = user.get(a["name"], a["default"])
        axes.append(model.clean_axis(dict(a, minimum=min(a["minimum"], v), maximum=max(a["maximum"], v))))
    doc.set(("axes",), axes)
    return master_add(doc, name, location, "instance")


@command("master.remove", "Remove Master", "Remove a master and its glyph drawings; the last master stays.",
         params=(Param("name", "string", "The master's name.", True, 63),), destructive=True, idempotent=False)
def master_remove(doc, name: str) -> dict:
    data = doc.need()
    i = model.master_index(data, name)
    if len(data["masters"]) == 1:
        raise CommandError("A project keeps at least one master.")
    doc.set(("masters",), [m for j, m in enumerate(data["masters"]) if j != i])
    return {"removed": name}


@command("master.set", "Change Master", "Rename a master or move it on the axes.",
         params=(Param("name", "string", "The master's name now.", True, 63), Param("new_name", "string", "A new name.", False, 63),
                 Param("location", "string", "A new place, like Weight=700.", False, 2000)), destructive=False, idempotent=False)
def master_set(doc, name: str, new_name: str = "", location: str = "") -> dict:
    data = doc.need()
    i = model.master_index(data, name)
    if new_name and new_name != name:
        if any(m["name"] == new_name for m in data["masters"]):
            raise CommandError("There is already a master %s." % new_name)
        doc.set(("masters", i, "name"), new_name)
        doc.set(("masters", i, "info"), dict(data["masters"][i]["info"], styleName=new_name))
        if any(name in (s.get("masters") or {}) for s in data.get("skins") or []):
            doc.set(("skins",), [dict(s, masters={(new_name if k == name else k): v for k, v in (s.get("masters") or {}).items()}) for s in data["skins"]])
    if location:
        doc.set(("masters", i, "location"), _location(doc, location))
    return {"master": doc.data["masters"][i]["name"], "location": doc.data["masters"][i]["location"]}


@command("instance.add", "Add Instance", "Add a named instance (a style such as Regular or SemiBold) at a place on the axes, exported as a static font, a named instance of the variable font, or both.",
         params=(Param("name", "string", "The style name.", True, 63), LOCATION, Param("static", "boolean", "false skips the static font; true when left out.", False),
                 Param("variable", "boolean", "false leaves it out of the variable font's named instances; true when left out.", False)), destructive=False, idempotent=False)
def instance_add(doc, name: str, location: str, static: bool = True, variable: bool = True) -> dict:
    data = doc.need()
    if any(i["name"] == name for i in data.get("instances") or []):
        raise CommandError("There is already an instance %s." % name)
    inst = {"name": name, "location": _location(doc, location), "static": static, "variable": variable}
    doc.set(("instances",), (data.get("instances") or []) + [inst])
    return {"instance": inst}


@command("instance.remove", "Remove Instance", "Remove a named instance.",
         params=(Param("name", "string", "The instance name.", True, 63),), destructive=True, idempotent=False)
def instance_remove(doc, name: str) -> dict:
    data = doc.need()
    rest = [i for i in data.get("instances") or [] if i["name"] != name]
    if len(rest) == len(data.get("instances") or []):
        raise CommandError("There is no instance %s." % name)
    doc.set(("instances",), rest)
    return {"removed": name}


@command("instance.set", "Change Instance", "Rename a named instance, move it, or choose whether it is exported as a static font and as a named instance of the variable font.",
         params=(Param("name", "string", "The instance name now.", True, 63), Param("new_name", "string", "A new name.", False, 63), Param("location", "string", "A new place, like Weight=600.", False, 2000),
                 Param("static", "boolean", "Export it as a static font.", False), Param("variable", "boolean", "Keep it as a named instance of the variable font.", False)), destructive=False, idempotent=False)
def instance_set(doc, name: str, new_name: str = "", location: str = "", static: bool | None = None, variable: bool | None = None) -> dict:
    items = copy.deepcopy(doc.need().get("instances") or [])
    inst = next((i for i in items if i["name"] == name), None)
    if inst is None:
        raise CommandError("There is no instance %s." % name)
    if new_name and new_name != name:
        if any(i["name"] == new_name for i in items):
            raise CommandError("There is already an instance %s." % new_name)
        inst["name"] = new_name
    if location:
        inst["location"] = _location(doc, location)
    if static is not None:
        inst["static"] = static
    if variable is not None:
        inst["variable"] = variable
    doc.set(("instances",), items)
    return {"instance": inst}


@command("font.axes", "Axes and Masters",
         "Read the axes (with mappings), masters with their places, named instances, alternate-layer rules, intermediate layers, and the STAT entries FormMark derives from them.",
         params=(), read_only=True, destructive=False, idempotent=True)
def font_axes(doc) -> dict:
    data = doc.need()
    stat = []
    for a in data["axes"]:
        back = {d: u for u, d in a.get("map") or []}
        user = lambda v: piecewiseLinearMap(v, back) if back else v
        values = sorted({(round(user(i["location"].get(a["name"], interp.design(a, a["default"]))), 3), i["name"]) for i in data.get("instances") or []})
        stat.append({"axis": a["name"], "tag": a["tag"], "values": [{"value": v, "name": n, "elidable": n in ("Regular", "Normal")} for v, n in values]})
    return {"axes": data["axes"], "masters": [{"name": m["name"], "location": m["location"]} for m in data["masters"]],
            "instances": data.get("instances") or [], "rules": data.get("rules") or [],
            "sparse": [{"name": s.get("name"), "location": s["location"], "glyphs": sorted(s["glyphs"])} for s in data.get("sparse") or []], "stat": stat}


@command("interp.check", "Check Compatibility",
         "Check that every glyph can interpolate between the masters and intermediate layers: the same contours, points, point kinds, components and anchors, contours in the same order, the same start points and directions; also warns where smooth points kink between masters. Fixable problems are marked.",
         params=(Param("names", "string", "Only these glyphs; every glyph when left out.", False, 40000),), read_only=True, destructive=False, idempotent=True)
def interp_check(doc, names: str = "") -> dict:
    data = doc.need()
    targets = [_have(doc, n) for n in re.split(r"[\s,]+", names) if n] if names else None
    return interp.check(data, targets)


@command("interp.fix", "Fix Compatibility",
         "Fix what can be fixed automatically in other masters and layers: contour order, start points and contour directions are made to match the first master. Point counts and missing contours need drawing.",
         params=(Param("names", "string", "Only these glyphs; every glyph with fixable problems when left out.", False, 40000),), destructive=False, idempotent=False)
def interp_fix(doc, names: str = "") -> dict:
    data = doc.need()
    targets = [_have(doc, n) for n in re.split(r"[\s,]+", names) if n] if names else [r["glyph"] for r in interp.check(data)["report"]]
    fixed = []
    for n in targets:
        ref = data["masters"][0]["glyphs"][n]
        for i, m in enumerate(data["masters"][1:], start=1):
            f = interp.fix_glyph(ref, m["glyphs"][n])
            if f is not None:
                doc.set(("masters", i, "glyphs", n), f)
                fixed.append("%s in %s" % (n, m["name"]))
        sparse = copy.deepcopy(data.get("sparse") or [])
        touched = False
        for s in sparse:
            if n in s["glyphs"]:
                f = interp.fix_glyph(ref, s["glyphs"][n])
                if f is not None:
                    s["glyphs"][n] = f
                    touched = True
                    fixed.append("%s in %s" % (n, s.get("name")))
        if touched:
            doc.set(("sparse",), sparse)
    return {"fixed": fixed, "check": interp.check(doc.data, targets or None)}


@command("interp.glyph", "Interpolated Glyph", "Answer a glyph interpolated (or extrapolated) at a place on the axes: its outline as SVG path data with y up, width and points.",
         params=(NAME, LOCATION), read_only=True, destructive=False, idempotent=True)
def interp_glyph(doc, name: str, location: str) -> dict:
    data = doc.need()
    _have(doc, name)
    g = interp.instance_glyph(data, name, _location(doc, location), design_coords=True)
    first = data["masters"][0]["glyphs"]
    return {"name": name, "width": g.get("width", 0), "path": outline.svg_path(g, first), "contours": g.get("contours", [])}


@command("interp.previews", "Interpolated Previews", "Answer outlines and widths of glyphs at a place on the axes, for previews; at most 400 glyphs.",
         params=(Param("names", "string", "Glyph names separated by spaces or commas.", True, 40000), LOCATION), read_only=True, destructive=False, idempotent=True)
def interp_previews(doc, names: str, location: str) -> dict:
    data = doc.need()
    loc = _location(doc, location)
    first = data["masters"][0]["glyphs"]
    out = {}
    want = [n for n in re.split(r"[\s,]+", names) if n in first][:400]
    cache = {}
    for n in want:
        try:
            g = interp.instance_glyph(data, n, loc, design_coords=True)
        except model.ModelError:
            g = first[n]
        cache[n] = g
    view = dict(first)
    view.update(cache)
    for n in want:
        out[n] = {"path": outline.svg_path(cache[n], view), "width": cache[n].get("width", 0)}
    return {"location": loc, "glyphs": out}


@command("interp.preview_binary", "Preview Font at a Place", "Answer the shaping font for the text preview at a place on the axes, with interpolated widths and kerning; like font.preview_binary.",
         params=(LOCATION,), read_only=True, destructive=False, idempotent=True)
def interp_preview_binary(doc, location: str) -> dict:
    data = doc.need()
    loc = _location(doc, location)
    project = interp.instance_project(data, loc, names=[], design_coords=True)
    sc = interp.scalars(data, [m["location"] for m in data["masters"]], loc)
    for n in data["glyphOrder"]:
        widths = [m["glyphs"][n].get("width", 0) for m in data["masters"]]
        if len(set(widths)) > 1:
            project["masters"][0]["glyphs"][n] = dict(project["masters"][0]["glyphs"][n], width=round(sum(s * w for s, w in zip(sc, widths))))
    built = compile.build_font(project, 0)
    tags = set()
    for table in ("GSUB", "GPOS"):
        if table in built["font"] and built["font"][table].table.FeatureList:
            tags.update(r.FeatureTag for r in built["font"][table].table.FeatureList.FeatureRecord)
    return {"data": base64.b64encode(built["data"]).decode(), "glyphOrder": built["order"], "revision": doc.revision, "warning": built["warning"], "features": sorted(tags)}


@command("layer.add_alternate", "Add Alternate Layer",
         "Make a glyph switch to an alternate drawing partway along an axis, such as a dollar sign that loses its stroke in heavy weights. The alternate glyph is made as a copy if it does not exist; the switch is exported as a feature variation.",
         params=(NAME, Param("alternate", "string", "The alternate glyph's name; NAME.alt when left out.", False, 63), Param("axis", "string", "The axis name or tag.", True, 63),
                 Param("minimum", "number", "Where the alternate starts, in user units.", True), Param("maximum", "number", "Where it ends; the axis maximum when left out.", False)),
         destructive=False, idempotent=False)
def layer_add_alternate(doc, name: str, axis: str, minimum: float, alternate: str = "", maximum: float | None = None) -> dict:
    data = doc.need()
    _have(doc, name)
    _, a = _axis(doc, axis)
    alt = alternate or name + ".alt"
    model.check_glyph_name(alt)
    if alt not in data["masters"][0]["glyphs"]:
        for i, m in enumerate(data["masters"]):
            g = copy.deepcopy(m["glyphs"][name])
            g["unicodes"] = []
            doc.set(("masters", i, "glyphs", alt), g)
        order = list(doc.data["glyphOrder"])
        order.insert(order.index(name) + 1, alt)
        doc.set(("glyphOrder",), order)
    rule = {"name": "%s %s" % (name, a["tag"]), "conditions": [{"axis": a["name"], "minimum": interp.design(a, minimum), "maximum": interp.design(a, maximum if maximum is not None else a["maximum"])}], "subs": [[name, alt]]}
    doc.set(("rules",), [r for r in doc.data.get("rules") or [] if r["subs"] != [[name, alt]]] + [rule])
    return {"rule": rule}


@command("layer.remove_alternate", "Remove Alternate Layer", "Stop a glyph switching to an alternate; the alternate glyph stays.",
         params=(NAME,), destructive=True, idempotent=True)
def layer_remove_alternate(doc, name: str) -> dict:
    data = doc.need()
    rules = [r for r in data.get("rules") or [] if not any(s[0] == name for s in r["subs"])]
    doc.set(("rules",), rules)
    return {"rules": len(rules)}


@command("layer.add_intermediate", "Add Intermediate Layer",
         "Add an intermediate layer for one glyph at a place between masters, starting from the interpolated drawing; edit it to correct the glyph there without a whole new master.",
         params=(NAME, LOCATION), destructive=False, idempotent=False)
def layer_add_intermediate(doc, name: str, location: str) -> dict:
    data = doc.need()
    _have(doc, name)
    loc = _location(doc, location)
    g = interp.instance_glyph(data, name, loc, design_coords=True)
    sparse = copy.deepcopy(data.get("sparse") or [])
    for s in sparse:
        if all(abs(s["location"].get(k, 0) - v) < 1e-6 for k, v in loc.items()):
            s["glyphs"][name] = g
            break
    else:
        sparse.append({"name": "intermediate.%d" % (len(sparse) + 1), "location": loc, "glyphs": {name: g}})
    doc.set(("sparse",), sparse)
    return {"layers": [{"name": s["name"], "location": s["location"], "glyphs": sorted(s["glyphs"])} for s in sparse]}


@command("layer.set_intermediate", "Draw Intermediate Layer",
         "Replace a glyph's drawing in an intermediate layer, from SVG path data with y up or points as JSON like glyph.set_outline takes; the layer must keep the masters' structure to interpolate.",
         params=(NAME, Param("layer", "string", "The layer name, as font.axes lists it.", True, 63), Param("svg_path", "string", "SVG path data, y up, in font units.", False, 400000),
                 Param("points", "string", "Contours as JSON: [[[x, y, type, smooth], ...], ...].", False, 400000), Param("width", "number", "The advance width there.", False)),
         destructive=False, idempotent=False)
def layer_set_intermediate(doc, name: str, layer: str, svg_path: str = "", points: str = "", width: float | None = None) -> dict:
    import json

    sparse = copy.deepcopy(doc.need().get("sparse") or [])
    target = next((s for s in sparse if s.get("name") == layer and name in s["glyphs"]), None)
    if target is None:
        raise CommandError("%s has no intermediate layer %s." % (name, layer))
    g = dict(target["glyphs"][name])
    if svg_path:
        g["contours"] = model.clean_contours(outline.from_svg(svg_path, None))
    elif points:
        try:
            raw = json.loads(points)
        except ValueError:
            raise CommandError("points is not JSON.") from None
        g["contours"] = model.clean_contours([[{"x": p[0], "y": p[1], "type": p[2] if len(p) > 2 else "line", "smooth": bool(p[3]) if len(p) > 3 else False} for p in c] for c in raw])
    if width is not None:
        g["width"] = outline._num(width)
    target["glyphs"][name] = g
    doc.set(("sparse",), sparse)
    report = interp.check(doc.data, [name])
    return {"name": name, "layer": layer, "compatible": not report["incompatible"], "check": report["report"]}


@command("layer.remove_intermediate", "Remove Intermediate Layer", "Remove a glyph's intermediate layer by the layer's name.",
         params=(NAME, Param("layer", "string", "The layer name, as font.axes lists it.", True, 63)), destructive=True, idempotent=True)
def layer_remove_intermediate(doc, name: str, layer: str) -> dict:
    sparse = copy.deepcopy(doc.need().get("sparse") or [])
    for s in sparse:
        if s.get("name") == layer:
            s["glyphs"].pop(name, None)
    doc.set(("sparse",), [s for s in sparse if s["glyphs"]])
    return {"layers": len([s for s in sparse if s["glyphs"]])}


def _stroke_masters(doc, axis: dict, places: list) -> dict:
    from app.cmd.commands.icon import _restroke

    data = doc.need()
    if data.get("kind") != "icons":
        raise CommandError("This is for icon sets.")
    if any(a["tag"] == axis["tag"] for a in data["axes"]):
        raise CommandError("The set already has a %s axis." % axis["tag"])
    style = model.icons_settings(data)
    base = float(style["stroke"]["width"])
    doc.set(("axes",), data["axes"] + [model.clean_axis(axis)])
    for i, m in enumerate(doc.data["masters"]):
        doc.set(("masters", i, "location"), dict(m["location"], **{axis["name"]: axis["default"]}))
    made = []
    for name, value, factor in places:
        if value == axis["default"]:
            continue
        master = copy.deepcopy(doc.data["masters"][0])
        master["name"] = name
        master["location"] = dict(master["location"], **{axis["name"]: value})
        master["info"]["styleName"] = name
        doc.set(("masters",), doc.data["masters"] + [master])
        j = len(doc.data["masters"]) - 1
        for g in doc.data["glyphOrder"]:
            stroke = copy.deepcopy((master["glyphs"][g].get("icon") or {}).get("stroke"))
            if stroke and stroke.get("source"):
                stroke["width"] = round(float(stroke.get("width", base)) * factor, 4)
                _restroke(doc, j, g, stroke)
        made.append(name)
    return {"axis": axis["tag"], "masters": [m["name"] for m in doc.data["masters"]], "check": interp.check(doc.data)}


@command("icon.weight_axis", "Icon Weight Axis",
         "Give a set of live stroke icons a weight axis: one drawing at many stroke weights. Adds a wght axis from 100 to 900 with the current set at 400, and Light and Bold masters whose live strokes are the given widths in grid cells.",
         params=(Param("light", "number", "Stroke width at weight 100, in grid cells.", True), Param("bold", "number", "Stroke width at weight 900, in grid cells.", True)),
         destructive=False, idempotent=False)
def icon_weight_axis(doc, light: float, bold: float) -> dict:
    base = float(model.icons_settings(doc.need())["stroke"]["width"])
    if not 0 < light < base < bold:
        raise CommandError("Light must be thinner and bold thicker than the set's stroke of %s cells." % base)
    if doc.data["masters"][0]["name"] != "Regular":
        doc.set(("masters", 0, "name"), "Regular")
    return _stroke_masters(doc, {"name": "Weight", "tag": "wght", "minimum": 100, "default": 400, "maximum": 900},
                           [("Light", 100, light / base), ("Bold", 900, bold / base)])


@command("icon.optical_sizes", "Icon Optical Sizes",
         "Make optical size masters for an icon set drawn at one size: an opsz axis over the given pixel sizes, with smaller sizes given heavier strokes (the stroke scales by the square root of the size ratio) so they hold up on screen.",
         params=(Param("sizes", "string", "Pixel sizes, like 16, 20, 24.", True, 200), Param("base", "number", "The size the set is drawn for; the largest when left out.", False)),
         destructive=False, idempotent=False)
def icon_optical_sizes(doc, sizes: str, base: float | None = None) -> dict:
    values = sorted({float(s) for s in re.split(r"[\s,]+", sizes) if s})
    if len(values) < 2 or values[0] <= 0:
        raise CommandError("Give at least two positive sizes.")
    base = float(base or values[-1])
    if base not in values:
        values.append(base)
        values.sort()
    places = [("%g px" % v, v, (base / v) ** 0.5) for v in values]
    doc.set(("masters", 0, "name"), "%g px" % base)
    return _stroke_masters(doc, {"name": "Optical size", "tag": "opsz", "minimum": values[0], "default": base, "maximum": values[-1]}, places)
