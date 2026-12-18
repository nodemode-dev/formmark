import copy
import re

from app.doc import outline
from app.doc.model import ModelError

GLYPH_LIB = "ai.formmark.ttHints"
FONT_LIB = "ai.formmark.ttHinting"
COMMANDS = ("align", "link", "double", "interpolate", "shift", "anchor", "round", "delta")
POINTS = {"align": ("pt",), "link": ("from", "to"), "double": ("a", "b"), "interpolate": ("pt", "a", "b"),
          "shift": ("pt", "ref"), "anchor": ("pt",), "round": ("pt",), "delta": ("pt",)}
NAME = re.compile(r"^[A-Za-z0-9_.\-]{1,31}$")
MAX_HINTS = 2000
MAX_ZONES = 24
MAX_STEMS = 24
ZONE_ROUND = ("o", "O", "e", "c", "s", "zero", "C", "G", "S", "Q")


def point_ref(value) -> list:
    if isinstance(value, str):
        parts = re.split(r"[:,\s]+", value.strip())
        try:
            value = [int(p) for p in parts if p != ""]
        except ValueError:
            raise ModelError("A point is written contour:index, like 0:3.") from None
    if not isinstance(value, (list, tuple)) or len(value) != 2 or not all(isinstance(v, int) and not isinstance(v, bool) for v in value):
        raise ModelError("A point is [contour, index] or contour:index, like 0:3.")
    return [int(value[0]), int(value[1])]


def point_at(glyph: dict, ref: list):
    cs = glyph.get("contours") or []
    c, i = ref
    if 0 <= c < len(cs) and 0 <= i < len(cs[c]):
        return cs[c][i]
    return None


def _flag(h: dict, key: str, default: bool) -> bool:
    v = h.get(key, default)
    if not isinstance(v, bool):
        raise ModelError("%s is true or false." % key)
    return v


def clean_hint(h, glyph: dict | None = None, settings: dict | None = None) -> dict:
    if not isinstance(h, dict):
        raise ModelError("A hint is an object with cmd, axis and its points.")
    cmd = h.get("cmd")
    if cmd not in COMMANDS:
        raise ModelError("A hint's cmd is one of %s." % ", ".join(COMMANDS))
    axis = h.get("axis", "y")
    if axis not in ("x", "y"):
        raise ModelError("A hint's axis is x or y.")
    out = {"cmd": cmd, "axis": axis}
    for k in POINTS[cmd]:
        if k not in h:
            raise ModelError("A %s hint needs %s." % (cmd, k))
        ref = point_ref(h[k])
        if glyph is not None and point_at(glyph, ref) is None:
            raise ModelError("The glyph has no point %d:%d." % tuple(ref))
        out[k] = ref
    refs = [tuple(out[k]) for k in POINTS[cmd]]
    if len(set(refs)) != len(refs):
        raise ModelError("A %s hint needs different points." % cmd)
    if cmd == "align":
        zone = str(h.get("zone", ""))
        if not zone:
            raise ModelError("An align hint needs a zone.")
        if settings is not None:
            z = next((z for z in settings["zones"] if z["name"] == zone), None)
            if z is None:
                raise ModelError("There is no zone %s; the zones are %s." % (zone, ", ".join(z["name"] for z in settings["zones"]) or "none"))
            if z["axis"] != axis:
                raise ModelError("Zone %s is on the %s axis." % (zone, z["axis"]))
        out["zone"] = zone
    if cmd in ("link", "double"):
        stem = str(h.get("stem", "") or "")
        if stem and settings is not None:
            s = next((s for s in settings["stems"] if s["name"] == stem), None)
            if s is None:
                raise ModelError("There is no stem %s; the stems are %s." % (stem, ", ".join(s["name"] for s in settings["stems"]) or "none"))
            if s["axis"] != axis:
                raise ModelError("Stem %s is on the %s axis." % (stem, s["axis"]))
        if stem:
            out["stem"] = stem
    if cmd == "link":
        out["round"] = _flag(h, "round", True)
        out["min"] = _flag(h, "min", True)
    if cmd == "delta":
        ppem = h.get("ppem")
        if isinstance(ppem, int) and not isinstance(ppem, bool):
            ppem = [ppem, ppem]
        if isinstance(ppem, str):
            try:
                ppem = [int(v) for v in re.split(r"\s*(?:-|to|\.\.|,)\s*", ppem.strip()) if v]
            except ValueError:
                ppem = None
            if ppem and len(ppem) == 1:
                ppem = ppem * 2
        if not isinstance(ppem, (list, tuple)) or len(ppem) != 2 or not all(isinstance(v, int) for v in ppem) or not 1 <= ppem[0] <= ppem[1] <= 255:
            raise ModelError("A delta's ppem is a size from 1 to 255 or a range like [12, 16].")
        out["ppem"] = [int(ppem[0]), int(ppem[1])]
        try:
            shift = float(h.get("shift"))
        except (TypeError, ValueError):
            raise ModelError("A delta's shift is in pixels, a multiple of 1/8 from -1 to 1, like 0.25.") from None
        eighths = round(shift * 8)
        if abs(shift * 8 - eighths) > 1e-6 or not 1 <= abs(eighths) <= 8:
            raise ModelError("A delta's shift is in pixels, a multiple of 1/8 from -1 to 1 and not 0, like 0.25.")
        out["shift"] = eighths / 8
        phase = h.get("phase", "middle")
        if phase not in ("middle", "final"):
            raise ModelError("A delta's phase is middle (before the outline is smoothed) or final (after).")
        out["phase"] = phase
    return out


def clean_hints(hints, glyph: dict | None = None, settings: dict | None = None) -> list:
    if not isinstance(hints, list):
        raise ModelError("Hints are a list.")
    if len(hints) > MAX_HINTS:
        raise ModelError("A glyph takes at most %d hints." % MAX_HINTS)
    return [clean_hint(h, glyph, settings) for h in hints]


def loose_hints(value) -> list:
    out = []
    for h in value if isinstance(value, list) else []:
        try:
            out.append(clean_hint(h))
        except ModelError:
            continue
    return out


def clean_settings(s) -> dict:
    if not isinstance(s, dict):
        raise ModelError("Hinting settings are an object with zones and stems.")
    zones, stems = [], []
    for z in s.get("zones") or []:
        if not isinstance(z, dict):
            raise ModelError("A zone is {name, axis, pos, overshoot}.")
        name = str(z.get("name", ""))
        if not NAME.match(name):
            raise ModelError("A zone's name is up to 31 letters, digits, dots, hyphens or underscores: %s" % name)
        if any(x["name"] == name for x in zones):
            raise ModelError("Two zones are named %s." % name)
        axis = z.get("axis", "y")
        if axis not in ("x", "y"):
            raise ModelError("Zone %s's axis is x or y." % name)
        try:
            pos, over = float(z.get("pos")), float(z.get("overshoot", 0))
        except (TypeError, ValueError):
            raise ModelError("Zone %s needs a number pos and overshoot." % name) from None
        if abs(pos) > 32000 or abs(over) > 2000:
            raise ModelError("Zone %s is out of range." % name)
        zones.append({"name": name, "axis": axis, "pos": outline._num(round(pos, 2)), "overshoot": outline._num(round(over, 2))})
    for st in s.get("stems") or []:
        if not isinstance(st, dict):
            raise ModelError("A stem is {name, axis, width}.")
        name = str(st.get("name", ""))
        if not NAME.match(name):
            raise ModelError("A stem's name is up to 31 letters, digits, dots, hyphens or underscores: %s" % name)
        if any(x["name"] == name for x in stems):
            raise ModelError("Two stems are named %s." % name)
        axis = st.get("axis", "x")
        if axis not in ("x", "y"):
            raise ModelError("Stem %s's axis is x or y." % name)
        try:
            width = float(st.get("width"))
        except (TypeError, ValueError):
            raise ModelError("Stem %s needs a number width." % name) from None
        if not 0 < width <= 4000:
            raise ModelError("Stem %s's width is above 0." % name)
        stems.append({"name": name, "axis": axis, "width": outline._num(round(width, 2))})
    if len(zones) > MAX_ZONES or len(stems) > MAX_STEMS:
        raise ModelError("A master takes at most %d zones and %d stems." % (MAX_ZONES, MAX_STEMS))
    if "zones" not in s:
        return {"stems": stems}
    return {"zones": zones, "stems": stems}


def loose_settings(value):
    try:
        return clean_settings(value) if isinstance(value, dict) else None
    except ModelError:
        return None


def _extent(glyph: dict, glyphs: dict):
    from app.doc.kerning import _Flat

    pen = _Flat()
    try:
        outline.draw(glyph, glyphs, pen)
    except ValueError:
        return None
    ys = [p[1] for s in pen.segments for p in s]
    return (min(ys), max(ys)) if ys else None


def _measure(glyphs: dict, names, top: bool):
    vals = []
    for n in names:
        g = glyphs.get(n)
        if g and (g.get("contours") or g.get("components")):
            e = _extent(g, glyphs)
            if e:
                vals.append(e[1] if top else e[0])
    return vals


def derive(project: dict, i: int) -> dict:
    from app.doc import stems as stemlib

    m = project["masters"][i]
    info, glyphs = m["info"], m["glyphs"]
    upm = float(info.get("unitsPerEm", 1000))
    over = max(1, round(upm * 0.012))
    reach = upm * 0.04
    zones = []

    def add(name, pos, measured, sign):
        if pos is None or any(abs(z["pos"] - pos) < 1 for z in zones):
            return
        o = sign * over
        found = [v - pos for v in measured if 0 < sign * (v - pos) <= reach]
        if found:
            o = round(max(found, key=abs) if sign > 0 else min(found))
        zones.append({"name": name, "axis": "y", "pos": outline._num(round(pos)), "overshoot": outline._num(o)})

    add("baseline", 0, _measure(glyphs, ZONE_ROUND, False), -1)
    flat_desc = _measure(glyphs, ("p", "q"), False)
    desc = round(min(flat_desc)) if flat_desc else info.get("descender")
    if desc is not None and desc < 0:
        add("descender", desc, _measure(glyphs, ("g", "j", "y"), False), -1)
    xh = info.get("xHeight")
    flat_x = _measure(glyphs, ("x", "z", "v", "w", "u"), True)
    if flat_x:
        xh = round(max(flat_x))
    if xh:
        add("x-height", xh, _measure(glyphs, ("o", "e", "c", "s"), True), 1)
    cap = info.get("capHeight")
    flat_cap = _measure(glyphs, ("H", "E", "I", "T", "F"), True)
    if flat_cap:
        cap = round(max(flat_cap))
    if cap:
        add("cap-height", cap, _measure(glyphs, ("O", "C", "G", "S", "Q"), True), 1)
    asc_flat = _measure(glyphs, ("l", "h", "k", "b", "d"), True)
    asc = round(max(asc_flat)) if asc_flat else info.get("ascender")
    if asc and asc > (cap or 0) + 1:
        add("ascender", asc, _measure(glyphs, ("f",), True), 1)
    zones.sort(key=lambda z: z["pos"])
    widths: dict = {"v": [], "h": []}
    for n in ("l", "I", "n", "H", "i", "m", "u", "o", "O", "e", "E", "T", "t", "f", "z", "x", "L"):
        g = glyphs.get(n)
        if g and g.get("contours"):
            for s in stemlib.glyph_stems(g, glyphs, upm):
                widths[s["dir"]].append(s["width"])
    stems = []
    for d, axis in (("v", "x"), ("h", "y")):
        for k, dom in enumerate(stemlib.dominant(widths[d], upm, 2)):
            stems.append({"name": "%s%d" % ("X" if axis == "x" else "Y", k + 1), "axis": axis, "width": outline._num(round(dom["width"]))})
    return {"zones": zones, "stems": stems}


_derived: dict = {}


def effective(project: dict, i: int, revision=None) -> tuple:
    own = loose_settings(project["masters"][i].get("ttHinting"))
    if own is not None and "zones" in own:
        return own, False
    key = (id(project), revision, i)
    if revision is None or key not in _derived:
        if len(_derived) > 16:
            _derived.clear()
        value = derive(project, i)
        if revision is None:
            return ({"zones": value["zones"], "stems": own["stems"]} if own is not None else value), True
        _derived[key] = value
    value = copy.deepcopy(_derived[key])
    if own is not None:
        value["stems"] = own["stems"]
    return value, True


def standard_stems(project: dict, i: int, revision=None) -> tuple:
    own = loose_settings(project["masters"][i].get("ttHinting"))
    if own is not None:
        return own["stems"], False
    return effective(project, i, revision)[0]["stems"], True


def set_stems(master: dict, stems: list) -> dict:
    own = loose_settings(master.get("ttHinting"))
    base = {"stems": stems} if own is None else {**own, "stems": stems}
    return clean_settings(base)


def blend(project: dict, scalars: list):
    own = [loose_settings(m.get("ttHinting")) for m in project["masters"]]
    if not any(own):
        return None
    first = next(s for s in own if s)
    if not all(s and [(z["name"], z["axis"]) for z in s.get("zones", [])] == [(z["name"], z["axis"]) for z in first.get("zones", [])]
               and ("zones" in s) == ("zones" in first)
               and [(t["name"], t["axis"]) for t in s["stems"]] == [(t["name"], t["axis"]) for t in first["stems"]] for s in own):
        return None
    out = copy.deepcopy(first)
    for k, z in enumerate(out.get("zones", [])):
        z["pos"] = outline._num(round(sum(sc * s["zones"][k]["pos"] for sc, s in zip(scalars, own)), 2))
        z["overshoot"] = outline._num(round(sum(sc * s["zones"][k]["overshoot"] for sc, s in zip(scalars, own)), 2))
    for k, t in enumerate(out["stems"]):
        t["width"] = outline._num(round(sum(sc * s["stems"][k]["width"] for sc, s in zip(scalars, own)), 2))
    return out
