import copy
import json
import unicodedata

from app.cmd.commands.glyph import MASTER, NAME, _have, _owner_of, name_for
from app.cmd.registry import CommandError, Param, command
from app.doc import model, outline, varc

ALL = Param("all_masters", "boolean", "false changes only the given or first master; every master when left out.", False)
MARK_ANCHOR = {230: "top", 232: "top", 234: "top", 220: "bottom", 202: "bottom", 218: "bottom", 233: "bottom"}


def _targets(data, all_masters: bool, master: str):
    return range(len(data["masters"])) if all_masters and not master else [model.master_index(data, master or None)]


def _transform(c) -> list:
    return list(c.get("transform") or outline.IDENTITY)


def _anchor(g: dict, name: str):
    for a in g.get("anchors", []):
        if a.get("name") == name:
            return a["x"], a["y"]
    return None


def _clean_components(given, glyphs: dict, owner: str, font_axes=None) -> list:
    if not isinstance(given, list) or len(given) > 100:
        raise CommandError("components is a list of at most 100.")
    out = []
    for c in given:
        if not isinstance(c, dict) or not isinstance(c.get("base"), str):
            raise CommandError("Each component is an object {base, transform} or {base, x, y}.")
        if c["base"] not in glyphs:
            raise CommandError("There is no glyph %s to use as a component." % c["base"])
        if c["base"] == owner or _uses(glyphs, c["base"], owner):
            raise CommandError("%s cannot contain itself, directly or through %s." % (owner, c["base"]))
        t = c.get("transform")
        try:
            t = [outline._num(v) for v in t] if t else [1, 0, 0, 1, outline._num(c.get("x", 0)), outline._num(c.get("y", 0))]
        except (TypeError, ValueError):
            raise CommandError("A component's transform is six numbers, and x and y are numbers.") from None
        if len(t) != 6:
            raise CommandError("A component's transform is six numbers: xx xy yx yy dx dy.")
        item = {"base": c["base"], "transform": t}
        if isinstance(c.get("parts"), dict):
            try:
                item["parts"] = varc.clean_parts(c["parts"])
            except (TypeError, ValueError) as exc:
                raise CommandError("A component's parts are numbers: %s" % exc) from None
            item["transform"] = varc.matrix(item["parts"])
        if c.get("location"):
            item["location"] = clean_location(c["location"], glyphs[c["base"]], font_axes)
        out.append(item)
    return out


def clean_location(given, base: dict, font_axes) -> dict:
    if not isinstance(given, dict):
        raise CommandError("A component's location is an object of axis names and values, like {\"length\": 80}.")
    own = varc.triples(base)
    known = {a["name"]: a for a in font_axes or []}
    out = {}
    for k, v in given.items():
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            raise CommandError("The location value for %s is a number." % k)
        if k in own:
            lo, _, hi = own[k]
            out[k] = outline._num(round(min(max(float(v), lo), hi), 4))
        elif k in known:
            a = known[k]
            out[k] = outline._num(round(min(max(float(v), a["minimum"]), a["maximum"]), 4))
        else:
            raise CommandError("%s is neither an axis of the glyph it uses nor a font axis." % k)
    return out


def _uses(glyphs: dict, name: str, target: str, depth: int = 0) -> bool:
    if depth > 30:
        return True
    for c in glyphs.get(name, {}).get("components", []):
        if c["base"] == target or _uses(glyphs, c["base"], target, depth + 1):
            return True
    return False


def users_of(glyphs: dict, name: str) -> list[str]:
    return [n for n, g in glyphs.items() if n != name and _uses(glyphs, n, name)]


def _mark_kind(glyphs: dict, mark: str) -> str:
    for code in glyphs[mark].get("unicodes", []):
        cls = unicodedata.combining(chr(code))
        if cls:
            return MARK_ANCHOR.get(cls, "top")
    return "bottom" if any(w in mark for w in ("below", "cedilla", "ogonek", "dotbelow")) else "top"


def _place(glyphs: dict, info: dict, base: str, base_t: list, mark: str, kind: str):
    want = _anchor(glyphs[base], kind)
    have = _anchor(glyphs[mark], "_" + kind)
    if want and have:
        return base_t[4] + want[0] - have[0], base_t[5] + want[1] - have[1]
    bb = outline.bounds(glyphs[base], glyphs)
    mb = outline.bounds(glyphs[mark], glyphs)
    if not bb or not mb:
        return base_t[4], base_t[5]
    dx = base_t[4] + (bb[0] + bb[2]) / 2 - (mb[0] + mb[2]) / 2
    if want:
        dx = base_t[4] + want[0] - (mb[0] + mb[2]) / 2
    if kind == "bottom":
        return dx, base_t[5]
    x_height = info.get("xHeight") or 0
    lift = max(0, bb[3] - x_height) if x_height else 0
    return dx, base_t[5] + lift


def _align(glyphs: dict, info: dict, g: dict) -> int:
    comps = g.get("components", [])
    if len(comps) < 2:
        return 0
    moved = 0
    base, base_t = comps[0]["base"], _transform(comps[0])
    for c in comps[1:]:
        kind = _mark_kind(glyphs, c["base"])
        x, y = _place(glyphs, info, base, base_t, c["base"], kind)
        t = _transform(c)
        if (round(t[4], 2), round(t[5], 2)) != (round(x, 2), round(y, 2)):
            if c.get("parts"):
                c["parts"] = dict(c["parts"], x=outline._num(round(c["parts"]["x"] + round(x, 2) - t[4], 4)), y=outline._num(round(c["parts"]["y"] + round(y, 2) - t[5], 4)))
            t[4], t[5] = round(x, 2), round(y, 2)
            c["transform"] = t
            moved += 1
        if kind == "top" and _anchor(glyphs[c["base"]], "top"):
            base, base_t = c["base"], t
    return moved


@command("glyph.add_component", "Add Component",
         "Add another glyph to a glyph as a component, a live reference that follows every edit to the original, at an offset.",
         params=(NAME, Param("base", "string", "The glyph to use.", True, 63), Param("x", "number", "Horizontal offset in units.", False),
                 Param("y", "number", "Vertical offset in units.", False), ALL, MASTER), destructive=False, idempotent=False)
def add_component(doc, name: str, base: str, x: float = 0, y: float = 0, all_masters: bool = True, master: str = "") -> dict:
    data = doc.need()
    _have(doc, name)
    for i in _targets(data, all_masters, master):
        glyphs = data["masters"][i]["glyphs"]
        g = copy.deepcopy(glyphs[name])
        g["components"] = g.get("components", []) + _clean_components([{"base": base, "x": x, "y": y}], glyphs, name)
        doc.set(("masters", i, "glyphs", name), g)
    return {"name": name, "components": [c["base"] for c in doc.data["masters"][0]["glyphs"][name]["components"]]}


@command("glyph.set_components", "Set Components",
         "Replace a glyph's components in one master from a JSON list of {base, transform} (six numbers) or {base, x, y}; [] removes them. A component may also carry parts ({x, y, scaleX, scaleY, rotation, skewX, skewY, centerX, centerY}, which then set its transform) and a location ({axis: value} for the base glyph's own axes or the font's axes), which makes it a variable component.",
         params=(NAME, Param("components", "string", "The components as JSON.", True, 20000), MASTER), destructive=False, idempotent=True)
def set_components(doc, name: str, components: str, master: str = "") -> dict:
    data = doc.need()
    _have(doc, name)
    try:
        given = json.loads(components)
    except ValueError:
        raise CommandError("components is not valid JSON.") from None
    i = model.master_index(data, master or None)
    glyphs = data["masters"][i]["glyphs"]
    g = copy.deepcopy(glyphs[name])
    g["components"] = _clean_components(given, glyphs, name, data["axes"])
    doc.set(("masters", i, "glyphs", name), g)
    return {"name": name, "components": len(g["components"])}


@command("glyph.users", "Glyphs Using This Glyph",
         "List the glyphs that use a glyph as a component, directly or through other components, so they change when it does.",
         params=(NAME,), read_only=True, destructive=False, idempotent=True)
def users(doc, name: str) -> dict:
    data = doc.need()
    _have(doc, name)
    return {"name": name, "users": users_of(data["masters"][0]["glyphs"], name)}


@command("glyph.set_anchors", "Set Anchors",
         "Replace a glyph's anchors in one master from a JSON list of {name, x, y}. Bases carry anchors like top and bottom, marks carry _top and _bottom.",
         params=(NAME, Param("anchors", "string", "The anchors as JSON, [] to remove them all.", True, 20000), MASTER), destructive=False, idempotent=True)
def set_anchors(doc, name: str, anchors: str, master: str = "") -> dict:
    data = doc.need()
    _have(doc, name)
    try:
        given = json.loads(anchors)
    except ValueError:
        raise CommandError("anchors is not valid JSON.") from None
    if not isinstance(given, list) or len(given) > 200:
        raise CommandError("anchors is a list of at most 200.")
    clean = []
    for a in given:
        if not isinstance(a, dict) or not str(a.get("name") or "").strip():
            raise CommandError("Each anchor is an object {name, x, y} with a name.")
        try:
            clean.append({"name": str(a["name"]).strip()[:63], "x": outline._num(a.get("x", 0)), "y": outline._num(a.get("y", 0))})
        except (TypeError, ValueError):
            raise CommandError("An anchor's x and y are numbers.") from None
    if len({a["name"] for a in clean}) != len(clean):
        raise CommandError("Two anchors share a name.")
    i = model.master_index(data, master or None)
    g = copy.deepcopy(data["masters"][i]["glyphs"][name])
    g["anchors"] = clean
    doc.set(("masters", i, "glyphs", name), g)
    return {"name": name, "anchors": len(clean)}


@command("glyph.add_anchor", "Add Anchor",
         "Add an anchor to a glyph, or move it if the glyph has one by that name.",
         params=(NAME, Param("anchor", "string", "The anchor's name, like top or _top.", True, 63), Param("x", "number", "Units from the left.", True),
                 Param("y", "number", "Units above the baseline.", True), ALL, MASTER), destructive=False, idempotent=True)
def add_anchor(doc, name: str, anchor: str, x: float, y: float, all_masters: bool = True, master: str = "") -> dict:
    data = doc.need()
    _have(doc, name)
    anchor = anchor.strip()
    if not anchor:
        raise CommandError("An anchor needs a name.")
    for i in _targets(data, all_masters, master):
        g = copy.deepcopy(data["masters"][i]["glyphs"][name])
        rest = [a for a in g.get("anchors", []) if a.get("name") != anchor]
        g["anchors"] = rest + [{"name": anchor[:63], "x": outline._num(x), "y": outline._num(y)}]
        doc.set(("masters", i, "glyphs", name), g)
    return {"name": name, "anchor": anchor}


@command("glyph.align_components", "Align Components",
         "Move a glyph's marks onto its first component by their anchors (top onto _top, bottom onto _bottom), or centre them above or below where anchors are missing.",
         params=(NAME, ALL, MASTER), destructive=False, idempotent=True)
def align_components(doc, name: str, all_masters: bool = True, master: str = "") -> dict:
    data = doc.need()
    _have(doc, name)
    moved = 0
    for i in _targets(data, all_masters, master):
        glyphs = data["masters"][i]["glyphs"]
        g = copy.deepcopy(glyphs[name])
        n = _align(glyphs, data["masters"][i]["info"], g)
        if n:
            doc.set(("masters", i, "glyphs", name), g)
            moved += n
    return {"name": name, "moved": moved}


def _parts(doc, code: int) -> list[str]:
    glyphs = doc.data["masters"][0]["glyphs"]
    raw = unicodedata.decomposition(chr(code))
    if not raw or raw.startswith("<"):
        raise CommandError("U+%04X does not break down into other characters." % code)
    names = []
    for word in raw.split():
        part = int(word, 16)
        found = _owner_of(doc, part) or (name_for(part) if name_for(part) in glyphs else None)
        if not found:
            raise CommandError("Add a glyph for U+%04X (%s) first; %s is built from it." % (part, name_for(part), name_for(code)))
        names.append(found)
    upper = unicodedata.category(chr(code)) == "Lu"
    return [names[0]] + [n + ".case" if upper and n + ".case" in glyphs else n for n in names[1:]]


@command("glyph.build", "Build Composite",
         "Build an accented or composed glyph from its parts by Unicode decomposition, as components aligned by anchors, adding the glyph if it is missing. Aacute becomes A plus acutecomb, and follows every later edit to A.",
         params=(Param("name", "string", "The glyph to build, like Aacute; or give unicodes.", False, 63),
                 Param("unicodes", "string", "Its Unicode value in hex, like 00C1.", False, 10)),
         destructive=False, idempotent=True)
def build(doc, name: str = "", unicodes: str = "") -> dict:
    data = doc.need()
    glyphs = data["masters"][0]["glyphs"]
    code = None
    if unicodes.strip():
        try:
            code = int(unicodes.strip().upper().replace("U+", ""), 16)
        except ValueError:
            raise CommandError("unicodes is a hex value like 00C1.") from None
    elif name in glyphs and glyphs[name].get("unicodes"):
        code = glyphs[name]["unicodes"][0]
    elif name:
        from fontTools import agl
        text = agl.toUnicode(name)
        code = ord(text) if len(text) == 1 else None
    if code is None:
        raise CommandError("Give a glyph name with a Unicode value, like Aacute, or unicodes.")
    name = name or (_owner_of(doc, code) or name_for(code))
    parts = _parts(doc, code)
    if name in parts:
        raise CommandError("%s cannot be built from itself." % name)
    if name not in glyphs:
        from app.cmd.commands.glyph import add
        add(doc, name=name, unicodes="%04X" % code)
    for i in range(len(data["masters"])):
        mg = data["masters"][i]["glyphs"]
        g = copy.deepcopy(mg[name])
        g["contours"] = []
        g["components"] = [{"base": p, "transform": [1, 0, 0, 1, 0, 0]} for p in parts]
        g["width"] = mg[parts[0]].get("width", g.get("width", 0))
        _align(mg, data["masters"][i]["info"], g)
        doc.set(("masters", i, "glyphs", name), g)
    return {"name": name, "unicode": "%04X" % code, "components": parts}
