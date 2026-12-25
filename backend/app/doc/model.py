import copy
import re

FORMAT = "formmark"
FORMAT_VERSION = 1
KINDS = ("icons", "font")
NAME_MAX = 63
GLYPH_NAME = re.compile(r"^[A-Za-z0-9_.\-]{1,63}$")
POINT_TYPES = ("move", "line", "curve", "qcurve", None)
FEATURE_TAG = re.compile(r"^[a-z0-9]{4}$")
LANGUAGE = re.compile(r"^[a-z]{4} [A-Z]{3} ?$")
FEA_LIB = "ai.formmark.features"

INFO_FIELDS = {
    "familyName": str, "styleName": str, "copyright": str, "trademark": str, "note": str,
    "openTypeNameDesigner": str, "openTypeNameDesignerURL": str, "openTypeNameManufacturer": str,
    "openTypeNameManufacturerURL": str, "openTypeNameLicense": str, "openTypeNameLicenseURL": str,
    "openTypeNameDescription": str,
    "unitsPerEm": int, "ascender": int, "descender": int, "xHeight": int, "capHeight": int,
    "versionMajor": int, "versionMinor": int, "italicAngle": float,
    "styleMapFamilyName": str, "styleMapStyleName": str, "openTypeOS2WeightClass": int, "openTypeOS2WidthClass": int,
    "openTypeOS2TypoAscender": int, "openTypeOS2TypoDescender": int, "openTypeOS2TypoLineGap": int,
    "openTypeOS2WinAscent": int, "openTypeOS2WinDescent": int,
    "openTypeHheaAscender": int, "openTypeHheaDescender": int, "openTypeHheaLineGap": int,
    "postscriptUnderlinePosition": int, "postscriptUnderlineThickness": int,
    "postscriptStemSnapH": list, "postscriptStemSnapV": list,
}
VERTICAL = ("openTypeOS2TypoAscender", "openTypeOS2TypoDescender", "openTypeOS2TypoLineGap", "openTypeOS2WinAscent", "openTypeOS2WinDescent",
            "openTypeHheaAscender", "openTypeHheaDescender", "openTypeHheaLineGap")
SHARED_INFO = ("familyName", "copyright", "trademark", "openTypeNameDesigner", "openTypeNameDesignerURL",
               "openTypeNameManufacturer", "openTypeNameManufacturerURL", "openTypeNameLicense",
               "openTypeNameLicenseURL", "openTypeNameDescription", "unitsPerEm", "versionMajor", "versionMinor")


class ModelError(ValueError):
    pass


def default_info(name: str, units_per_em: int, kind: str) -> dict:
    upm = int(units_per_em)
    return {
        "familyName": name, "styleName": "Regular", "unitsPerEm": upm,
        "ascender": round(upm * (1.0 if kind == "icons" else 0.75)), "descender": round(upm * (0.0 if kind == "icons" else -0.25)),
        "xHeight": round(upm * 0.5), "capHeight": round(upm * 0.7), "versionMajor": 1, "versionMinor": 0,
    }


ICON_CAPS = ("butt", "round", "square")
ICON_JOINS = ("miter", "round", "bevel")
GUIDE_IDS = ("keylines", "ios-grid", "ios-mask", "material", "play", "golden", "thirds", "diagonals")


def default_icons(grid: int) -> dict:
    return {"grid": int(grid), "keyline": 2, "padding": 2, "sets": [], "tags": {}, "licences": {}, "exports": [],
            "stroke": {"width": 2, "cap": "round", "join": "round"}, "cornerRadius": 0, "guides": ["keylines"],
            "palettes": [["#1f2937", "#e8b546", "#3b82f6", "#ef4444"]]}


def icons_settings(project: dict) -> dict:
    out = default_icons(project.get("icons", {}).get("grid", 24))
    out.update(copy.deepcopy(project.get("icons") or {}))
    return out


def cell(project: dict) -> float:
    upm = project["masters"][0]["info"].get("unitsPerEm", 1000)
    return upm / max(1, icons_settings(project)["grid"])


def new_glyph(width: int = 0, unicodes=None) -> dict:
    return {"unicodes": list(unicodes or []), "width": int(width), "contours": [], "components": [], "anchors": [], "guidelines": [], "note": ""}


def new_project(kind: str, name: str, units_per_em: int = 1000, grid: int = 24) -> dict:
    if kind not in KINDS:
        raise ModelError("A project is an icon set (icons) or a font (font).")
    name = check_name(name)
    if not 16 <= int(units_per_em) <= 16384:
        raise ModelError("Units per em is between 16 and 16384.")
    if not 4 <= int(grid) <= 512:
        raise ModelError("The icon grid is between 4 and 512 cells.")
    info = default_info(name, units_per_em, kind)
    master = {"name": "Regular", "location": {}, "info": info, "glyphs": {}, "kerning": {}}
    if kind == "font":
        master["glyphs"][".notdef"] = new_glyph(round(units_per_em * 0.5))
        master["glyphs"]["space"] = new_glyph(round(units_per_em * 0.25), [0x20])
    return {
        "format": FORMAT, "version": FORMAT_VERSION, "kind": kind, "name": name,
        "axes": [], "masters": [master], "glyphOrder": list(master["glyphs"]),
        "groups": {}, "features": "", "fea": default_fea(), "icons": default_icons(grid) if kind == "icons" else {},
    }


def default_fea() -> dict:
    return {"off": [], "names": {}, "languages": [], "kernLocks": []}


def clean_fea(value) -> dict:
    out = default_fea()
    if isinstance(value, dict):
        out["off"] = sorted({str(t)[:4] for t in value.get("off", []) if isinstance(t, str) and FEATURE_TAG.match(t)})
        out["names"] = {k: str(v)[:120] for k, v in (value.get("names") or {}).items() if isinstance(k, str) and FEATURE_TAG.match(k) and str(v).strip()}
        out["languages"] = [str(x)[:12] for x in value.get("languages", []) if isinstance(x, str) and LANGUAGE.match(x)][:64]
        out["kernLocks"] = sorted({str(x)[:300] for x in value.get("kernLocks", []) if isinstance(x, str) and len(x.split(" ")) == 2})
    return out


def check_name(name) -> str:
    text = str(name or "").strip()
    if not text or len(text) > NAME_MAX or any(ord(c) < 32 for c in text):
        raise ModelError("A project name is 1 to %d characters on one line." % NAME_MAX)
    return text


def check_glyph_name(name) -> str:
    text = str(name or "").strip()
    if not GLYPH_NAME.match(text):
        raise ModelError("A glyph name is 1 to 63 letters, digits, periods, hyphens or underscores, like A, a.sc or uni2318.")
    return text


def parse_unicodes(text) -> list[int]:
    out: list[int] = []
    for word in re.split(r"[\s,]+", str(text or "").strip()):
        if not word:
            continue
        value = word.upper().removeprefix("U+").removeprefix("0X")
        try:
            code = int(value, 16)
        except ValueError:
            raise ModelError("%s is not a Unicode value; write them in hex, like 0041 or U+1F600." % word) from None
        if not 0 <= code <= 0x10FFFF or 0xD800 <= code <= 0xDFFF:
            raise ModelError("U+%04X is outside Unicode." % code)
        if code not in out:
            out.append(code)
    return out


def clean_point(p) -> dict:
    if isinstance(p, (list, tuple)):
        p = {"x": p[0], "y": p[1], "type": p[2] if len(p) > 2 else None, "smooth": bool(p[3]) if len(p) > 3 else False}
    if not isinstance(p, dict):
        raise ModelError("A point is {x, y, type, smooth} or [x, y, type, smooth].")
    try:
        x, y = float(p["x"]), float(p["y"])
    except (KeyError, TypeError, ValueError):
        raise ModelError("A point needs numbers x and y.") from None
    kind = p.get("type")
    if kind not in POINT_TYPES:
        raise ModelError("A point's type is move, line, curve, qcurve or none for an off-curve point.")
    out = {"x": int(x) if x.is_integer() else round(x, 3), "y": int(y) if y.is_integer() else round(y, 3)}
    if kind:
        out["type"] = kind
    if p.get("smooth") and kind:
        out["smooth"] = True
    return out


def clean_contours(contours) -> list[list[dict]]:
    if not isinstance(contours, list):
        raise ModelError("Contours are a list of point lists.")
    out = []
    for contour in contours:
        if not isinstance(contour, list) or not contour:
            raise ModelError("Each contour is a list of at least one point.")
        points = [clean_point(p) for p in contour]
        if not any(p.get("type") for p in points) and len(points) < 2:
            raise ModelError("A contour of off-curve points needs at least two.")
        out.append(points)
    return out


def master_index(project: dict, master) -> int:
    masters = project["masters"]
    if master is None or master == "":
        return 0
    if isinstance(master, int) and 0 <= master < len(masters):
        return master
    for i, m in enumerate(masters):
        if m["name"] == str(master):
            return i
    raise ModelError("There is no master %s; the project has %s." % (master, ", ".join(m["name"] for m in masters)))


def glyph_summary(name: str, glyph: dict) -> dict:
    return {
        "name": name, "unicodes": ["%04X" % u for u in glyph.get("unicodes", [])], "width": glyph.get("width", 0),
        "contours": len(glyph.get("contours", [])), "points": sum(len(c) for c in glyph.get("contours", [])),
        "components": [c["base"] for c in glyph.get("components", [])],
        **({"mark": glyph["mark"]} if glyph.get("mark") else {}), **({"export": False} if glyph.get("export") is False else {}),
        **({"booleans": len(glyph["booleans"])} if glyph.get("booleans") else {}),
    }


def summary(project: dict | None) -> dict:
    if project is None:
        return {"open": False}
    first = project["masters"][0]
    return {
        "open": True, "kind": project["kind"], "name": project["name"], "unitsPerEm": first["info"].get("unitsPerEm", 1000),
        "ascender": first["info"].get("ascender", 0), "descender": first["info"].get("descender", 0),
        "xHeight": first["info"].get("xHeight"), "capHeight": first["info"].get("capHeight"),
        "italicAngle": first["info"].get("italicAngle"),
        "masters": [{"name": m["name"], "location": m["location"]} for m in project["masters"]],
        "axes": copy.deepcopy(project["axes"]), "glyphCount": len(project["glyphOrder"]),
        "instances": copy.deepcopy(project.get("instances") or []),
        "glyphs": [glyph_summary(n, first["glyphs"][n]) for n in project["glyphOrder"] if n in first["glyphs"]],
        "grid": project.get("icons", {}).get("grid"),
        "iconStyle": ({k: v for k, v in icons_settings(project).items() if k in ("grid", "padding", "keyline", "stroke", "cornerRadius", "guides", "palettes")}
                      | {"cell": cell(project)}) if project["kind"] == "icons" else None,
    }


def check_project(project) -> dict:
    if not isinstance(project, dict) or project.get("format") != FORMAT:
        raise ModelError("This is not a FormMark project.")
    if project.get("kind") not in KINDS:
        raise ModelError("The project's kind is missing.")
    masters = project.get("masters")
    if not isinstance(masters, list) or not masters:
        raise ModelError("The project has no master.")
    order = project.get("glyphOrder")
    if not isinstance(order, list):
        raise ModelError("The project has no glyph order.")
    names = set(masters[0].get("glyphs", {}))
    for m in masters:
        if set(m.get("glyphs", {})) != names:
            raise ModelError("Master %s does not have the same glyphs as %s." % (m.get("name"), masters[0].get("name")))
    missing = names - set(order)
    if missing:
        order.extend(sorted(missing))
    project["glyphOrder"] = [n for n in order if n in names]
    project["fea"] = clean_fea(project.get("fea"))
    project["axes"] = [clean_axis(a) for a in project.get("axes") or []]
    axis_names = {a["name"] for a in project["axes"]}
    project["instances"] = [i for i in (clean_instance(x, axis_names) for x in project.get("instances") or []) if i]
    project["rules"] = [r for r in (clean_rule(x, axis_names, names) for x in project.get("rules") or []) if r]
    project["sparse"] = [s if set(s["glyphs"]) <= names else {**s, "glyphs": {n: g for n, g in s["glyphs"].items() if n in names}}
                         for s in (project.get("sparse") or []) if isinstance(s, dict) and isinstance(s.get("glyphs"), dict) and names & set(s["glyphs"])]
    if project.get("skins"):
        from app.doc.skins import clean_skin

        project["skins"] = [s for s in (clean_skin(x) for x in project["skins"]) if s]
    else:
        project.pop("skins", None)
    return project


AXIS_TAG = re.compile(r"^[A-Za-z0-9 ]{4}$")


def clean_axis(a: dict) -> dict:
    out = {"name": str(a["name"])[:63], "tag": str(a["tag"])[:4], "minimum": float(a["minimum"]), "default": float(a["default"]), "maximum": float(a["maximum"])}
    if not out["minimum"] <= out["default"] <= out["maximum"]:
        raise ModelError("Axis %s needs minimum <= default <= maximum." % out["name"])
    pairs = [[float(u), float(d)] for u, d in (a.get("map") or [])]
    if pairs:
        out["map"] = sorted(pairs)
    if a.get("hidden"):
        out["hidden"] = True
    for key in ("minimum", "default", "maximum"):
        if out[key] == int(out[key]):
            out[key] = int(out[key])
    return out


def clean_location(loc, axis_names: set) -> dict:
    if not isinstance(loc, dict):
        return {}
    return {k: float(v) for k, v in loc.items() if k in axis_names and isinstance(v, (int, float))}


def clean_instance(x, axis_names: set) -> dict | None:
    if not isinstance(x, dict) or not str(x.get("name") or "").strip():
        return None
    return {"name": str(x["name"]).strip()[:63], "location": clean_location(x.get("location"), axis_names),
            "static": x.get("static", True) is not False, "variable": x.get("variable", True) is not False}


def clean_rule(x, axis_names: set, glyphs: set) -> dict | None:
    if not isinstance(x, dict):
        return None
    conds = [{"axis": c["axis"], "minimum": float(c["minimum"]), "maximum": float(c["maximum"])} for c in x.get("conditions") or []
             if isinstance(c, dict) and c.get("axis") in axis_names]
    subs = [[a, b] for a, b in x.get("subs") or [] if a in glyphs and b in glyphs]
    if not conds or not subs:
        return None
    return {"name": str(x.get("name") or "alternate")[:63], "conditions": conds, "subs": subs}
