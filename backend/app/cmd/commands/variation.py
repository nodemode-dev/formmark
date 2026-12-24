import copy
import itertools
import re

from app.cmd.commands.glyph import MASTER, NAME, _have
from app.cmd.commands.icon import _restroke
from app.cmd.commands.reshape import _lines, _stroke
from app.cmd.commands.variable import axis_add, master_add
from app.cmd.registry import CommandError, Param, command
from app.doc import interp, matching, model, restem, stems, variation

NAMES = Param("names", "string", "Only these glyphs, separated by spaces or commas; every glyph when left out.", False, 40000)
LIVE_MOST = 80


def _targets(doc, names: str) -> list:
    return [_have(doc, n) for n in re.split(r"[\s,]+", names) if n] or list(doc.data["glyphOrder"])


def _usual(doc, i: int) -> tuple:
    upm = float(doc.data["masters"][i]["info"].get("unitsPerEm", 1000))
    measured = [s for found in stems.master_stems(doc.data, i).values() for s in found]
    usual = [stems.dominant([s["width"] for s in measured if s["dir"] == d], upm) for d in ("v", "h")]
    return tuple(float(found[0]["width"]) if found else 0.0 for found in usual)


def _adjust(doc, i: int, names: list, width: float, keep: float, bars: float) -> dict:
    upright, level = _usual(doc, i)
    if not upright and keep != width:
        raise CommandError("%s has no upright stems to measure, so its stems cannot be kept; leave stems out to scale plainly." % doc.data["masters"][i]["name"])
    for n in names:
        g = doc.data["masters"][i]["glyphs"][n]
        stroke = _stroke(g)
        if stroke:
            _restroke(doc, i, n, {**copy.deepcopy(stroke), "source": [[{**p, "x": round(p["x"] * width, 2)} for p in c] for c in stroke["source"]]})
            continue
        fresh = restem.adjust(g, width, upright, keep, level, bars)
        if fresh != g:
            doc.set(("masters", i, "glyphs", n), fresh)
    return {"stem": round(upright * keep, 1), "bar": round(level * bars, 1), "from": {"stem": upright, "bar": level}}


@command("master.adjust", "Change Width and Weight",
         "Make one master's glyphs narrower, wider, lighter or heavier while keeping their points, so it still interpolates with the others: width in percent of the advance, stems and bars in percent of the thickness of upright and level strokes there now. Stems keep their thickness when left out. A starting point for a Condensed or a Bold, to be corrected by hand.",
         params=(Param("name", "string", "The master's name.", True, 63), Param("width", "number", "Percent of the width now, like 75; 100 when left out.", False),
                 Param("stems", "number", "Percent of the upright strokes' thickness, like 92; 100 keeps it.", False),
                 Param("bars", "number", "Percent of the level strokes' thickness; 100 keeps it. The glyph's height stays.", False), NAMES),
         destructive=False, idempotent=False)
def master_adjust(doc, name: str, width: float = 100, stems: float = 100, bars: float = 100, names: str = "") -> dict:
    data = doc.need()
    i = model.master_index(data, name)
    if not 20 <= width <= 400 or not 5 <= stems <= 800 or not 5 <= bars <= 800:
        raise CommandError("width is 20 to 400 percent, stems and bars 5 to 800 percent.")
    if width == stems == bars == 100:
        raise CommandError("Say what to change: width, stems or bars.")
    targets = _targets(doc, names)
    done = _adjust(doc, i, targets, width / 100, stems / 100, bars / 100)
    return {"master": data["masters"][i]["name"], "glyphs": len(targets), **done}


@command("master.add_variation", "Add Variation",
         "Add a master from its style name alone: Condensed, Bold, Light Expanded or Oblique say which axis they are on and where, and the axis is added when the font does not have it yet. The new master starts as a copy; with shape true its width and stems are changed towards the name as a first sketch, with the same points.",
         params=(Param("name", "string", "The style, like Condensed or Bold.", True, 63), Param("source", "string", "The master to start from; the first one when left out.", False, 63),
                 Param("shape", "boolean", "true changes width and stems towards the name; a plain copy when left out.", False)),
         destructive=False, idempotent=False)
def add_variation(doc, name: str, source: str = "", shape: bool = False) -> dict:
    data = doc.need()
    name = name.strip()
    found = variation.places(name)
    if not found:
        raise CommandError("%s does not name a place on a known axis. Use a name like Light, Bold, Condensed, Expanded or Oblique, or add the axis and the master yourself." % (name or "That"))
    if any(m["name"] == name for m in data["masters"]):
        raise CommandError("There is already a master %s." % name)
    start = model.master_index(data, source or None)
    own = variation.places(data["masters"][start]["name"])
    added = []
    for tag, value in found.items():
        axis = next((a for a in doc.data["axes"] if a["tag"] == tag), None)
        if axis is None:
            title, usual = variation.AXES[tag]
            here = own.get(tag, usual)
            if here == value:
                raise CommandError("%s is where %s already sits on the %s axis." % (name, data["masters"][start]["name"], title))
            axis_add(doc, tag, min(here, value), here, max(here, value))
            added.append(title)
        elif not axis["minimum"] <= value <= axis["maximum"]:
            if axis.get("map"):
                raise CommandError("%s is at %g, outside the %s axis, which has a mapping; widen the axis and its mapping first." % (name, value, axis["name"]))
            doc.set(("axes",), [model.clean_axis(dict(a, minimum=min(a["minimum"], value), maximum=max(a["maximum"], value))) if a["tag"] == tag else a for a in doc.data["axes"]])
    back = {a["name"]: a for a in doc.data["axes"]}
    home = doc.data["masters"][start]["location"]
    place = {}
    for a in doc.data["axes"]:
        place[a["name"]] = found[a["tag"]] if a["tag"] in found else _user(back[a["name"]], home.get(a["name"], a["default"]))
    made = master_add(doc, name, ", ".join("%s=%g" % x for x in place.items()), doc.data["masters"][start]["name"])
    out = {"master": name, "axes": added, "location": place, "masters": made["masters"]}
    if shape and ("wdth" in found or "wght" in found):
        by = {a["tag"]: _user(a, home.get(a["name"], a["default"])) for a in doc.data["axes"]}
        width = found["wdth"] / by["wdth"] if "wdth" in found else 1.0
        heavier = variation.stem_share(found["wght"]) / variation.stem_share(by["wght"]) if "wght" in found else 1.0
        if "wght" in found:
            width *= 1 + (heavier - 1) * 0.08
        keep = heavier * (1 - (1 - width) * 0.3 if "wdth" in found else 1.0)
        out["shaped"] = _adjust(doc, len(doc.data["masters"]) - 1, list(doc.data["glyphOrder"]), width, keep, 1 + (heavier - 1) * 0.8)
    return out


@command("master.import_font", "Add Master from Font File",
         "Add another font file of the same family as a master, such as the Bold beside an open Regular: its style name says where it sits, the axis is added when needed, and glyphs are taken by name. Glyphs the file lacks stay copies of the first master's. Run interp.match afterwards when the two were drawn with different points.",
         params=(Param("path", "string", "The other font: a .fmark project, a .ufo, .designspace or .glyphs source, or an .otf, .ttf, .woff or .woff2 file.", True, 4096),
                 Param("name", "string", "The style, like Bold; the file's own style name when left out.", False, 63)),
         destructive=False, idempotent=False)
def import_font(doc, path: str, name: str = "") -> dict:
    from app.cmd.commands.project import _where
    from app.doc import fmark, outline

    data = doc.need()
    first = data["masters"][0]
    quadratic = any(outline.has_quadratic(g) for g in first["glyphs"].values())
    other, _ = fmark.load(_where(path), not quadratic)
    theirs = other["masters"][0]
    if float(theirs["info"].get("unitsPerEm", 1000)) != float(first["info"].get("unitsPerEm", 1000)):
        raise CommandError("That font has %g units per em and this one %g; they have to be the same." % (theirs["info"].get("unitsPerEm", 1000), first["info"].get("unitsPerEm", 1000)))
    style = (name or theirs["info"].get("styleName") or theirs["name"]).strip()
    made = add_variation(doc, style)
    i = len(doc.data["masters"]) - 1
    taken, missing = 0, []
    for n in doc.data["glyphOrder"]:
        g = theirs["glyphs"].get(n)
        if g is None:
            missing.append(n)
            continue
        fresh = copy.deepcopy(doc.data["masters"][i]["glyphs"][n])
        fresh.update({k: copy.deepcopy(g.get(k, [])) for k in ("contours", "anchors", "guidelines")}, width=g.get("width", 0))
        parts = copy.deepcopy(g.get("components", []))
        if any(c["base"] not in first["glyphs"] for c in parts):
            fresh["contours"] = variation.flat(g, theirs["glyphs"]) or fresh["contours"]
            parts = []
        fresh["components"] = parts
        doc.set(("masters", i, "glyphs", n), fresh)
        taken += 1
    groups, own = other.get("groups") or {}, doc.data.get("groups") or {}
    known = lambda side: side in first["glyphs"] or side in own and sorted(own[side]) == sorted(groups.get(side, []))
    kerning = {left: {right: v for right, v in pairs.items() if known(right)} for left, pairs in (theirs.get("kerning") or {}).items() if known(left)}
    doc.set(("masters", i, "kerning"), {k: v for k, v in kerning.items() if v})
    doc.set(("masters", i, "info"), {**copy.deepcopy(theirs["info"]), "styleName": style, "familyName": first["info"].get("familyName") or theirs["info"].get("familyName")})
    report = interp.check(doc.data)
    return {**made, "glyphs": taken, "missing": missing[:200], "incompatible": report["incompatible"]}


def _user(axis: dict, value: float) -> float:
    from fontTools.varLib.models import piecewiseLinearMap

    return piecewiseLinearMap(value, {d: u for u, d in axis["map"]}) if axis.get("map") else value


@command("interp.match", "Match Masters",
         "Make glyphs interpolate when their masters were drawn with different points: contours are put in the same order, direction and start, points one master lacks are added to it where they lie on its outline, and lines get handles where another master has a curve. Shapes stay as they are. Glyphs with a different number of contours, or with TrueType curves, are named and left alone.",
         params=(NAMES,), destructive=False, idempotent=False)
def interp_match(doc, names: str = "") -> dict:
    data = doc.need()
    if len(data["masters"]) < 2:
        raise CommandError("Matching needs two masters.")
    targets = _targets(doc, names) if names else [r["glyph"] for r in interp.check(data)["report"] if r["issues"]]
    matched, left = [], []
    for n in targets:
        many = [m["glyphs"][n] for m in data["masters"]]
        live = [_stroke(g) for g in many]
        if any(live) and not all(live):
            left.append({"glyph": n, "why": "a live stroke in some masters only"})
            continue
        fresh, why = matching.match([{**g, "contours": _lines(g)} for g in many], [m["name"] for m in data["masters"]])
        changed = False
        for i, (g, f) in enumerate(zip(many, fresh)):
            if f["contours"] == _lines(g):
                continue
            changed = True
            if live[i]:
                _restroke(doc, i, n, {**copy.deepcopy(live[i]), "source": f["contours"]})
            else:
                doc.set(("masters", i, "glyphs", n), {**copy.deepcopy(g), "contours": f["contours"]})
        if changed:
            matched.append({"glyph": n, "points": sum(len(c) for c in fresh[0]["contours"]), "were": [sum(len(c) for c in _lines(g)) for g in many]})
        if why:
            left.append({"glyph": n, "why": "; ".join(why)})
    after = interp.check(doc.data, targets or None) if targets else {"incompatible": 0, "report": []}
    return {"matched": matched, "left": left, "incompatible": after["incompatible"], "check": after}


@command("instance.from_axes", "Instances from Axis Stops",
         "Make a named instance for every combination of the stops on the axes, such as Light, Regular and Bold on Weight with Condensed and Normal on Width. Places that already have an instance are kept.",
         params=(Param("stops", "string", "Per axis its stops, like Weight: Light=300, Regular=400, Bold=700; Width: Condensed=75, Normal=100. The usual names within each axis's range when left out.", False, 4000),
                 Param("replace", "boolean", "true removes the instances there are now first.", False)), destructive=False, idempotent=True)
def instances_from_axes(doc, stops: str = "", replace: bool = False) -> dict:
    data = doc.need()
    if not data["axes"]:
        raise CommandError("Add an axis first.")
    given = {}
    for part in [p for p in re.split(r"[;\n]+", stops or "") if p.strip()]:
        axis, _, rest = part.partition(":")
        a = next((x for x in data["axes"] if axis.strip() in (x["name"], x["tag"])), None)
        if a is None:
            raise CommandError("There is no axis %s; write stops like Weight: Light=300, Bold=700." % axis.strip())
        found = []
        for word in [w for w in rest.split(",") if w.strip()]:
            label, _, value = word.rpartition("=")
            try:
                v = float(value)
            except ValueError:
                raise CommandError("Write each stop as Name=value, like Bold=700.") from None
            if not label.strip() or not a["minimum"] <= v <= a["maximum"]:
                raise CommandError("%s has to be a name and a value from %g to %g on %s." % (word.strip(), a["minimum"], a["maximum"], a["name"]))
            found.append((label.strip(), v))
        given[a["name"]] = found
    rows = [(a, given.get(a["name"]) or variation.stops(a)) for a in data["axes"]]
    count = 1
    for _, s in rows:
        count *= len(s)
    if count > 400:
        raise CommandError("That makes %d instances; name fewer stops." % count)
    have = [] if replace else copy.deepcopy(data.get("instances") or [])
    names = {i["name"] for i in have}
    spots = [i["location"] for i in have]
    made = []
    order = sorted(range(len(rows)), key=lambda k: {"wdth": 0, "wght": 1}.get(rows[k][0]["tag"], 2))
    for combo in itertools.product(*(s for _, s in rows)):
        loc = {a["name"]: interp.design(a, v) for (a, _), (_, v) in zip(rows, combo)}
        name = variation.style_name([combo[k][0] for k in order])
        if name in names or any(all(abs(s.get(k, 0) - v) < 1e-6 for k, v in loc.items()) for s in spots):
            continue
        names.add(name)
        have.append({"name": name, "location": loc, "static": True, "variable": True})
        made.append(name)
    doc.set(("instances",), have)
    return {"added": made, "instances": len(have), "stops": {a["name"]: ["%s=%g" % s for s in found] for a, found in rows}}


@command("interp.model", "Live Interpolation Model",
         "Answer everything needed to interpolate glyphs outside the engine, as the canvas does while an axis plays: each master's points and width, and the variation model's supports and weights. At most %d glyphs; those with live parts are marked and have to be asked for with interp.previews." % LIVE_MOST,
         params=(Param("names", "string", "Glyph names separated by spaces or commas.", True, 40000),), read_only=True, destructive=False, idempotent=True)
def interp_model(doc, names: str) -> dict:
    data = doc.need()
    want = [n for n in re.split(r"[\s,]+", names) if n in data["masters"][0]["glyphs"]][:LIVE_MOST]
    low = interp.triples(data)
    return {"axes": [{"name": a["name"], "tag": a["tag"], "minimum": a["minimum"], "default": a["default"], "maximum": a["maximum"], "map": a.get("map") or [], "design": list(low[a["name"]])} for a in data["axes"]],
            "masters": [{"name": m["name"], "location": {a["name"]: round(_user(a, m["location"].get(a["name"], a["default"])), 4) for a in data["axes"]}} for m in data["masters"]],
            "glyphs": {n: variation.live_model(data, n) for n in dict.fromkeys(want)}}


@command("glyph.move_guide", "Move Guide with Its Points",
         "Move one of a glyph's guidelines in one master and carry along every point and handle that lies on it, as one undo step; so a height or a stem edge is changed in one go.",
         params=(NAME, Param("guide", "integer", "The guideline's number, from 0, as glyph.get lists them.", True),
                 Param("x", "number", "The guide's new x; it stays when left out.", False), Param("y", "number", "The guide's new y; it stays when left out.", False),
                 Param("carry", "boolean", "false moves the guide alone.", False), MASTER), destructive=False, idempotent=False)
def move_guide(doc, name: str, guide: int, x: float | None = None, y: float | None = None, carry: bool = True, master: str = "") -> dict:
    from app.doc import handles, reshape

    data = doc.need()
    _have(doc, name)
    i = model.master_index(data, master or None)
    g = copy.deepcopy(data["masters"][i]["glyphs"][name])
    if not 0 <= guide < len(g.get("guidelines", [])):
        raise CommandError("The glyph has %d guidelines, numbered from 0." % len(g.get("guidelines", [])))
    line = g["guidelines"][guide]
    dx, dy = (0 if x is None else x - line["x"]), (0 if y is None else y - line["y"])
    if line.get("angle", 0) % 180 == 0:
        dx = 0
    elif line.get("angle", 0) % 180 == 90:
        dy = 0
    held = reshape.with_handles(g["contours"], variation.on_guide(g["contours"], line)) if carry and not _stroke(g) else set()
    for c, k in held:
        p = g["contours"][c][k]
        p["x"], p["y"] = handles._r(p["x"] + dx), handles._r(p["y"] + dy)
    line["x"], line["y"] = handles._r(line["x"] + dx), handles._r(line["y"] + dy)
    doc.set(("masters", i, "glyphs", name), g)
    return {"name": name, "master": data["masters"][i]["name"], "guide": line, "points": len(held)}
