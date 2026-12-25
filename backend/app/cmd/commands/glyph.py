import copy
import json
import unicodedata

from fontTools import agl
from fontTools.pens.pointPen import SegmentToPointPen

from app.cmd.registry import CommandError, Param, command
from app.doc import metrickeys, model, namegen, outline

UNICODE_CATEGORY = {"L": "Letter", "N": "Number", "P": "Punctuation", "S": "Symbol", "Z": "Separator", "M": "Mark", "C": "Other"}
NAME = Param("name", "string", "The glyph's name, as project.info lists it.", True, 63)
MASTER = Param("master", "string", "The master's name; the first master when left out.", False, 63)
UNICODES_MAX = 400
OUTLINE_MAX = 400000


def _glyph_names(doc) -> list[str]:
    return doc.need()["glyphOrder"]


def _have(doc, name: str) -> str:
    if name not in doc.need()["masters"][0]["glyphs"]:
        raise CommandError("There is no glyph %s." % name)
    return name


def _owner_of(doc, code: int, but: str = "") -> str | None:
    for gname, g in doc.data["masters"][0]["glyphs"].items():
        if gname != but and code in g.get("unicodes", []):
            return gname
    return None


def _plain_data(name: str) -> dict:
    code = None if namegen.split(name)[1] else namegen.known(name)
    if code is None:
        return {"unicode": None, "category": None, "subCategory": None, "productionName": None}
    return {"unicode": "%04X" % code, "category": UNICODE_CATEGORY[unicodedata.category(chr(code))[0]], "subCategory": None, "productionName": name_for(code)}


def glyph_data(name: str) -> dict:
    try:
        from glyphsLib import glyphdata
    except ImportError:
        return _plain_data(name)
    try:
        info = glyphdata.get_glyph(name)
    except Exception:
        return {}
    return {"unicode": info.unicode, "category": info.category, "subCategory": info.subCategory, "productionName": info.production_name}


def name_for(code: int) -> str:
    return agl.UV2AGL.get(code) or ("uni%04X" % code if code <= 0xFFFF else "u%05X" % code)


def _each_master(doc):
    return range(len(doc.data["masters"]))


@command(
    "glyph.add", "Add Glyph",
    "Add an empty glyph to every master, at the end of the glyph order or after a given glyph. Give a name, Unicode values, or both: a known name like A or aacute gets its Unicode value, and a Unicode value alone gets the standard name.",
    params=(
        Param("name", "string", "The new glyph's name.", False, 63),
        Param("unicodes", "string", "Unicode values in hex, separated by spaces, like 0041 or U+1F600.", False, UNICODES_MAX),
        Param("width", "integer", "The advance width in units; half the em for a font, the full em for an icon set, when left out.", False),
        Param("after", "string", "Put the glyph after this one in the glyph order.", False, 63),
    ),
    destructive=False, idempotent=False,
)
def add(doc, name: str = "", unicodes: str = "", width: int | None = None, after: str = "") -> dict:
    data = doc.need()
    codes = model.parse_unicodes(unicodes)
    if not name and not codes:
        raise CommandError("glyph.add needs a name, Unicode values, or both.")
    gname = model.check_glyph_name(name or name_for(codes[0]))
    if gname in data["masters"][0]["glyphs"]:
        raise CommandError("There is already a glyph %s." % gname)
    if not codes:
        found = glyph_data(gname).get("unicode")
        if found and not _owner_of(doc, int(found, 16)):
            codes = [int(found, 16)]
    for code in codes:
        other = _owner_of(doc, code)
        if other:
            raise CommandError("U+%04X already belongs to %s." % (code, other))
    order = list(data["glyphOrder"])
    if after:
        _have(doc, after)
        order.insert(order.index(after) + 1, gname)
    else:
        order.append(gname)
    for i in _each_master(doc):
        upm = data["masters"][i]["info"].get("unitsPerEm", 1000)
        w = width if width is not None else (upm if data["kind"] == "icons" else upm // 2)
        doc.set(("masters", i, "glyphs", gname), model.new_glyph(w, codes))
    doc.set(("glyphOrder",), order)
    return {"name": gname, "unicodes": ["%04X" % c for c in codes]}


@command(
    "glyph.rename", "Rename Glyph",
    "Rename a glyph in every master, and in the glyph order, components, kerning, groups, metrics keys, saved selections, sparse layers, substitution rules and icon code points that name it.",
    params=(NAME, Param("new_name", "string", "The glyph's new name.", True, 63)),
    destructive=False, idempotent=False,
)
def rename(doc, name: str, new_name: str) -> dict:
    _have(doc, name)
    new = model.check_glyph_name(new_name)
    if new == name:
        return {"name": new}
    rename_many(doc, {name: new})
    return {"name": new, "renamed": {name: new}}


def _key_text(text: str, mapping: dict, names: set) -> str:
    def swap(m):
        word = m.group(0)
        if word in mapping:
            return mapping[word]
        if word in names:
            return word
        cut = word.rfind("-")
        while cut > 0:
            if word[:cut] in mapping:
                return mapping[word[:cut]] + word[cut:]
            if word[:cut] in names:
                return word
            cut = word.rfind("-", 0, cut)
        return word

    return metrickeys.NAME.sub(swap, text)


def rename_many(doc, mapping: dict) -> dict:
    data = doc.need()
    mapping = {old: new for old, new in mapping.items() if old != new}
    if not mapping:
        return {}
    have = set(data["masters"][0]["glyphs"])
    for old, new in mapping.items():
        if old not in have:
            raise CommandError("There is no glyph %s." % old)
        model.check_glyph_name(new)
    after = [mapping.get(n, n) for n in have]
    if len(set(after)) != len(after):
        clash = sorted({n for n in after if after.count(n) > 1})
        raise CommandError("Renaming would give two glyphs the name %s; nothing was renamed." % ", ".join(clash[:8]))
    sub = lambda n: mapping.get(n, n)
    for i in _each_master(doc):
        master = data["masters"][i]
        fresh = {}
        for gname, g in master["glyphs"].items():
            if not (g.get("components") or g.get("metricsKeys") or (g.get("icon") or {}).get("layers")):
                if gname in mapping:
                    fresh[sub(gname)] = g
                continue
            fixed = copy.deepcopy(g)
            for c in fixed.get("components", []):
                c["base"] = sub(c["base"])
            keys = fixed.get("metricsKeys") or {}
            if keys:
                fixed["metricsKeys"] = {s: _key_text(v, mapping, have) if isinstance(v, str) else v for s, v in keys.items()}
            for l in (fixed.get("icon") or {}).get("layers") or []:
                if l.get("glyph") in mapping:
                    l["glyph"] = mapping[l["glyph"]]
            if gname in mapping or fixed != g:
                fresh[sub(gname)] = fixed
        for old in mapping:
            doc.delete(("masters", i, "glyphs", old))
        for gname, g in fresh.items():
            doc.set(("masters", i, "glyphs", gname), g)
        kerning = master.get("kerning", {})
        if any(l in mapping or any(r in mapping for r in rights) for l, rights in kerning.items()):
            doc.set(("masters", i, "kerning"), {sub(l): {sub(r): v for r, v in rights.items()} for l, rights in kerning.items()})
    doc.set(("glyphOrder",), [sub(n) for n in data["glyphOrder"]])
    if any(n in mapping for members in data.get("groups", {}).values() for n in members):
        doc.set(("groups",), {k: [sub(n) for n in v] for k, v in data["groups"].items()})
    sparse = data.get("sparse") or []
    if any(n in mapping for s in sparse for n in s.get("glyphs", {})):
        doc.set(("sparse",), [{**s, "glyphs": {sub(n): g for n, g in s["glyphs"].items()}} for s in sparse])
    rules = data.get("rules") or []
    if any(n in mapping for r in rules for pair in r.get("subs", []) for n in pair):
        doc.set(("rules",), [{**r, "subs": [[sub(a), sub(b)] for a, b in r["subs"]]} for r in rules])
    locks = (data.get("fea") or {}).get("kernLocks") or []
    if any(n in mapping for pair in locks for n in pair.split(" ")):
        doc.set(("fea",), {**data["fea"], "kernLocks": sorted(" ".join(sub(n) for n in pair.split(" ")) for pair in locks)})
    points = (data.get("icons") or {}).get("codepoints")
    if isinstance(points, dict) and any(n in mapping for n in points):
        doc.set(("icons",), {**data["icons"], "codepoints": {sub(n): v for n, v in points.items()}})
    from app.cmd.commands import selection

    selection.follow_rename(doc, mapping)
    return mapping


@command(
    "glyph.delete", "Delete Glyph",
    "Delete a glyph from every master. A glyph other glyphs use as a component is kept, and the command names them.",
    params=(NAME,),
    destructive=True, idempotent=False,
)
def delete(doc, name: str) -> dict:
    data = doc.need()
    _have(doc, name)
    users = sorted({g for m in data["masters"] for g, gl in m["glyphs"].items() if any(c["base"] == name for c in gl.get("components", []))})
    if users:
        raise CommandError("%s is a component of %s; change those glyphs first." % (name, ", ".join(users[:12])))
    for i in _each_master(doc):
        doc.delete(("masters", i, "glyphs", name))
        kerning = data["masters"][i].get("kerning", {})
        if name in kerning or any(name in r for r in kerning.values()):
            doc.set(("masters", i, "kerning"), {l: {r: v for r, v in rights.items() if r != name} for l, rights in kerning.items() if l != name})
    doc.set(("glyphOrder",), [n for n in data["glyphOrder"] if n != name])
    if any(name in members for members in data.get("groups", {}).values()):
        doc.set(("groups",), {k: [n for n in v if n != name] for k, v in data["groups"].items()})
    sparse = data.get("sparse") or []
    if any(name in s.get("glyphs", {}) for s in sparse):
        left = [{**s, "glyphs": {n: g for n, g in s["glyphs"].items() if n != name}} for s in sparse]
        doc.set(("sparse",), [s for s in left if s["glyphs"]])
    rules = data.get("rules") or []
    if any(name in pair for r in rules for pair in r.get("subs", [])):
        left = [{**r, "subs": [pair for pair in r["subs"] if name not in pair]} for r in rules]
        doc.set(("rules",), [r for r in left if r["subs"]])
    return {"deleted": name}


@command(
    "glyph.duplicate", "Duplicate Glyph",
    "Copy a glyph in every master under a new name, without its Unicode values, right after the original.",
    params=(NAME, Param("new_name", "string", "The copy's name; the name with .001, .002 and so on when left out.", False, 63)),
    destructive=False, idempotent=False,
)
def duplicate(doc, name: str, new_name: str = "") -> dict:
    data = doc.need()
    _have(doc, name)
    if new_name:
        new = model.check_glyph_name(new_name)
    else:
        n = 1
        while "%s.%03d" % (name, n) in data["masters"][0]["glyphs"]:
            n += 1
        new = "%s.%03d" % (name, n)
    if new in data["masters"][0]["glyphs"]:
        raise CommandError("There is already a glyph %s." % new)
    for i in _each_master(doc):
        g = copy.deepcopy(data["masters"][i]["glyphs"][name])
        g["unicodes"] = []
        doc.set(("masters", i, "glyphs", new), g)
    order = list(data["glyphOrder"])
    order.insert(order.index(name) + 1, new)
    doc.set(("glyphOrder",), order)
    return {"name": new}


@command(
    "glyph.set_unicodes", "Set Unicode Values",
    "Set a glyph's Unicode values in every master. An empty value clears them; a value another glyph has is refused.",
    params=(NAME, Param("unicodes", "string", "Unicode values in hex, separated by spaces; empty to clear.", True, UNICODES_MAX)),
    destructive=False, idempotent=True,
)
def set_unicodes(doc, name: str, unicodes: str) -> dict:
    data = doc.need()
    _have(doc, name)
    codes = model.parse_unicodes(unicodes)
    for code in codes:
        other = _owner_of(doc, code, but=name)
        if other:
            raise CommandError("U+%04X already belongs to %s." % (code, other))
    for i in _each_master(doc):
        g = copy.deepcopy(data["masters"][i]["glyphs"][name])
        g["unicodes"] = codes
        doc.set(("masters", i, "glyphs", name), g)
    return {"name": name, "unicodes": ["%04X" % c for c in codes]}


@command(
    "glyph.set_width", "Set Advance Width",
    "Set a glyph's advance width in units, in one master.",
    params=(NAME, Param("width", "integer", "The advance width, 0 to 100000.", True), MASTER),
    destructive=False, idempotent=True,
)
def set_width(doc, name: str, width: int, master: str = "") -> dict:
    data = doc.need()
    _have(doc, name)
    if not 0 <= width <= 100000:
        raise CommandError("A width is 0 to 100000 units.")
    i = model.master_index(data, master or None)
    g = copy.deepcopy(data["masters"][i]["glyphs"][name])
    g["width"] = width
    doc.set(("masters", i, "glyphs", name), g)
    return {"name": name, "width": width, "master": data["masters"][i]["name"]}


def _guides(text: str) -> list:
    try:
        given = json.loads(text)
    except ValueError:
        raise CommandError("guidelines is not valid JSON.") from None
    if not isinstance(given, list) or len(given) > 200:
        raise CommandError("guidelines is a list of at most 200.")
    clean = []
    for gl in given:
        if not isinstance(gl, dict):
            raise CommandError("Each guideline is an object {x, y, angle, name}.")
        try:
            clean.append({"x": outline._num(gl.get("x", 0)), "y": outline._num(gl.get("y", 0)), "angle": outline._num(gl.get("angle", 0)) % 360,
                          "name": str(gl.get("name") or "")[:63], **({"magnet": True} if gl.get("magnet") is True else {})})
        except (TypeError, ValueError):
            raise CommandError("A guideline's x, y and angle are numbers.") from None
    return clean


@command(
    "glyph.set_outline", "Set Glyph Outline",
    "Replace a glyph's contours in one master, from SVG path data (svg_path) or from a JSON list of contours (points), each a list of [x, y, type, smooth] where type is move, line, curve, qcurve or null for an off-curve point. Components are kept unless keep_components is false.",
    params=(
        NAME,
        Param("svg_path", "string", "SVG path data, like M100 0 L500 0 L300 700 Z.", False, OUTLINE_MAX),
        Param("points", "string", "Contours as JSON: [[[x, y, type, smooth], ...], ...], in font units with y up.", False, OUTLINE_MAX),
        Param("y_down", "boolean", "For svg_path: true (the default) reads y growing downward, as SVG does, and flips it about top.", False),
        Param("top", "number", "For svg_path with y_down: the font height that SVG's y 0 lands on; the ascender when left out.", False),
        Param("keep_components", "boolean", "false removes the glyph's components too; they are kept when left out.", False),
        Param("sidebearings", "boolean", "true keeps the glyph's left and right sidebearings: the width follows the new outline.", False),
        Param("guidelines", "string", "The glyph's guidelines as JSON, as in glyph.set_guidelines, set in the same undo step; they stay when left out.", False, 20000),
        Param("match_handles", "string", "Points of the old outline that gained curve handles, as contour:point pairs like 0:3: the same points get handles in every other master whose points matched, so the glyph still interpolates.", False, OUTLINE_MAX),
        MASTER,
    ),
    destructive=False, idempotent=True,
)
def set_outline(doc, name: str, svg_path: str = "", points: str = "", y_down: bool = True, top: float | None = None,
                keep_components: bool = True, sidebearings: bool = False, guidelines: str = "", match_handles: str = "", master: str = "") -> dict:
    data = doc.need()
    _have(doc, name)
    if bool(svg_path) == bool(points):
        raise CommandError("glyph.set_outline takes svg_path or points, one of the two.")
    i = model.master_index(data, master or None)
    info = data["masters"][i]["info"]
    if svg_path:
        contours = outline.from_svg(svg_path, (info.get("ascender", 0) if top is None else top) if y_down else None)
    else:
        try:
            given = json.loads(points)
        except ValueError:
            raise CommandError("points is not valid JSON.") from None
        contours = model.clean_contours(given)
    g = copy.deepcopy(data["masters"][i]["glyphs"][name])
    if g.get("skins"):
        from app.doc import skins

        g["skins"] = skins.remap(g["contours"], contours, g["skins"])
    g["contours"] = contours
    if not keep_components:
        g["components"] = []
    if guidelines:
        g["guidelines"] = _guides(guidelines)
    if sidebearings:
        from app.doc import variation

        glyphs = data["masters"][i]["glyphs"]
        g = variation.keep_sidebearings(glyphs[name], g, glyphs)
    others = _with_handles(data, i, name, contours, match_handles) if match_handles else {}
    doc.set(("masters", i, "glyphs", name), g)
    for k, fresh in others.items():
        doc.set(("masters", k, "glyphs", name), {**copy.deepcopy(data["masters"][k]["glyphs"][name]), "contours": fresh})
    return {"name": name, "master": data["masters"][i]["name"], "contours": len(contours), "points": sum(len(c) for c in contours), "width": g.get("width", 0),
            **({"masters": [data["masters"][k]["name"] for k in others]} if match_handles else {})}


def _with_handles(data: dict, i: int, name: str, contours: list, picks: str) -> dict:
    from app.cmd.commands.reshape import _pairs, _shape
    from app.doc import handles

    was = data["masters"][i]["glyphs"][name]["contours"]
    chosen = _pairs(picks, was)
    out = {}
    for k, m in enumerate(data["masters"]):
        own = m["glyphs"][name]["contours"]
        if k != i and _shape(own) == _shape(was):
            fresh = handles.add(own, chosen)[0]
            if _shape(fresh) == _shape(contours):
                out[k] = fresh
    return out


@command(
    "glyph.get", "Read Glyph",
    "Read one glyph in one master: Unicode values, width, contours as points, components, anchors, guidelines, its outline as SVG path data in font units (y up) and its bounds. A glyph with live booleans lists its stack in booleans, and svgPath and bounds are the result.",
    params=(NAME, MASTER),
    read_only=True, destructive=False, idempotent=True,
)
def get(doc, name: str, master: str = "") -> dict:
    data = doc.need()
    _have(doc, name)
    i = model.master_index(data, master or None)
    glyphs = data["masters"][i]["glyphs"]
    g = glyphs[name]
    out = copy.deepcopy(g)
    out.update(name=name, master=data["masters"][i]["name"], unicodes=["%04X" % u for u in g.get("unicodes", [])],
               svgPath=outline.svg_path(g, glyphs), bounds=outline.bounds(g, glyphs),
               componentsPath=outline.svg_path({"contours": [], "components": g.get("components", [])}, glyphs))
    out.pop("skinOutline", None)
    if g.get("skins"):
        out["skinPath"] = outline.svg_path({"contours": g.get("skinOutline") or []}, glyphs)
    for lm in out.get("localMasters") or []:
        lm["componentsPath"] = outline.svg_path({"contours": [], "components": lm.get("components", [])}, glyphs)
        if g.get("skins"):
            lm["skinPath"] = outline.svg_path({"contours": lm.get("skinOutline") or []}, glyphs)
        lm.pop("skinOutline", None)
    if g.get("booleans"):
        from app.cmd.commands.boolean import describe

        live = describe(data, name, i)
        out.update(booleanOperands=live["operands"], booleanNotes=live["notes"], booleanCompatible=live["compatible"])
    return out


@command(
    "glyph.decompose", "Decompose Components",
    "Replace a glyph's components with their outlines, in one master or every master, so they can be edited; nested components are drawn through.",
    params=(NAME, Param("all_masters", "boolean", "true decomposes in every master; the given or first master only when left out.", False), MASTER),
    destructive=False, idempotent=True,
)
def decompose(doc, name: str, all_masters: bool = False, master: str = "") -> dict:
    data = doc.need()
    _have(doc, name)
    targets = range(len(data["masters"])) if all_masters else [model.master_index(data, master or None)]
    added = 0
    for i in targets:
        glyphs = data["masters"][i]["glyphs"]
        g = copy.deepcopy(glyphs[name])
        if not g.get("components"):
            continue
        collect = outline.Collect()
        outline.draw({"contours": [], "components": g["components"]}, glyphs, SegmentToPointPen(collect))
        g["contours"] = g.get("contours", []) + collect.contours
        g["components"] = []
        added += len(collect.contours)
        doc.set(("masters", i, "glyphs", name), g)
    return {"name": name, "contours_added": added}


@command(
    "glyph.set_guidelines", "Set Glyph Guidelines",
    "Replace a glyph's guidelines in one master, from a JSON list of {x, y, angle, name}: angle 0 is horizontal through y, 90 vertical through x. magnet true makes the points that lie on a guide move with it on the canvas.",
    params=(NAME, Param("guidelines", "string", "The guidelines as JSON, [] to remove them all.", True, 20000), MASTER),
    destructive=False, idempotent=True,
)
def set_guidelines(doc, name: str, guidelines: str, master: str = "") -> dict:
    data = doc.need()
    _have(doc, name)
    clean = _guides(guidelines)
    i = model.master_index(data, master or None)
    g = copy.deepcopy(data["masters"][i]["glyphs"][name])
    g["guidelines"] = clean
    doc.set(("masters", i, "glyphs", name), g)
    return {"name": name, "guidelines": len(clean)}


@command(
    "glyph.paste_svg", "Paste SVG into Glyph",
    "Add the contours of SVG path data, or of a whole SVG document's paths, to a glyph in one master, keeping what is there. With fit true the drawing is scaled to the em height and set on the baseline.",
    params=(
        NAME,
        Param("svg", "string", "SVG path data (M ... Z) or an SVG document.", True, OUTLINE_MAX),
        Param("fit", "boolean", "true scales the drawing to fit from the descender to the ascender; it keeps its size when left out.", False),
        MASTER,
    ),
    destructive=False, idempotent=False,
)
def paste_svg(doc, name: str, svg: str, fit: bool = False, master: str = "") -> dict:
    data = doc.need()
    _have(doc, name)
    i = model.master_index(data, master or None)
    info = data["masters"][i]["info"]
    top = info.get("ascender", info.get("unitsPerEm", 1000))
    bottom = info.get("descender", 0)
    document = svg.lstrip().startswith("<")
    contours = outline.from_svg_document(svg) if document else outline.from_svg(svg, None)
    contours = outline.flip_and_place(contours, top, bottom, fit, outline.svg_view_box(svg) if document else None)
    g = copy.deepcopy(data["masters"][i]["glyphs"][name])
    g["contours"] = g.get("contours", []) + contours
    doc.set(("masters", i, "glyphs", name), g)
    return {"name": name, "added": len(contours), "points": sum(len(c) for c in contours)}


@command(
    "glyph.info", "Glyph Name Data",
    "Look up a glyph name in the Glyphs glyph data: its standard Unicode value, category, subcategory and production name. Works for names not in the project too.",
    params=(NAME,),
    read_only=True, destructive=False, idempotent=True,
)
def info(doc, name: str) -> dict:
    found = glyph_data(name)
    if not found:
        raise CommandError("Nothing is known about the name %s." % name)
    return {"name": name, **found}
