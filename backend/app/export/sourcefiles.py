import copy
import json
import re
from pathlib import Path

import ufoLib2
from fontTools.designspaceLib import AxisDescriptor, DesignSpaceDocument, InstanceDescriptor, RuleDescriptor, SourceDescriptor
from ufoLib2.objects import Anchor

from app.doc import booleans, fmark, model, outline, varc
from app.doc.model import ModelError

FORMATS = ("ufo", "glyphs", "vfj")
PROJECT_KEYS = {"format", "version", "kind", "name", "axes", "masters", "glyphOrder", "groups", "features", "fea", "icons", "instances", "rules", "sparse", "exportPresets"}
VFJ_VERSION = 8
GLYPH_FIELDS = ("unicodes", "width", "contours", "components", "anchors", "guidelines", "note", "mark", "export", "icon", "metricsKeys", "axes", "localMasters", "skins")
DERIVED = ("skinOutline",)
FIELD_WORDS = {
    "unicodes": "Unicode values", "width": "advance widths", "contours": "outlines", "components": "components", "anchors": "anchors",
    "guidelines": "glyph guides", "note": "glyph notes", "mark": "glyph mark colours", "export": "export flags",
    "icon": "icon data (strokes, colour layers, tags)", "metricsKeys": "metrics keys", "ttHints": "TrueType hints",
    "axes": "glyph axes", "localMasters": "glyph layers", "skins": "skins on skeleton paths", "image": "background images",
}
FONT_INFO = {
    "copyright": "copyright", "trademark": "trademark", "note": "note", "openTypeNameDesigner": "designer",
    "openTypeNameDesignerURL": "designerURL", "openTypeNameManufacturer": "manufacturer", "openTypeNameManufacturerURL": "manufacturerURL",
    "openTypeNameLicense": "license", "openTypeNameLicenseURL": "licenseURL", "openTypeNameDescription": "description",
    "versionMajor": "versionMajor", "versionMinor": "versionMinor",
}
MASTER_INFO = {
    "familyName": "ffn", "styleName": "sgn", "ascender": "ascender", "descender": "descender", "xHeight": "xHeight",
    "capHeight": "capsHeight", "italicAngle": "italicAngle", "postscriptUnderlinePosition": "underlinePosition",
    "postscriptUnderlineThickness": "underlineThickness", "styleMapFamilyName": "styleMapFamilyName", "styleMapStyleName": "styleMapStyleName",
    "openTypeOS2WeightClass": "weightClass", "openTypeOS2WidthClass": "widthClass",
    "openTypeOS2TypoAscender": "typoAscender", "openTypeOS2TypoDescender": "typoDescender", "openTypeOS2TypoLineGap": "typoLineGap",
    "openTypeOS2WinAscent": "winAscent", "openTypeOS2WinDescent": "winDescent",
    "openTypeHheaAscender": "hheaAscender", "openTypeHheaDescender": "hheaDescender", "openTypeHheaLineGap": "hheaLineGap",
    "postscriptStemSnapH": "stemSnapH", "postscriptStemSnapV": "stemSnapV",
}


def family(project: dict) -> str:
    master = project["masters"][fmark._default_index(project)]
    return master["info"].get("familyName") or project["name"]


def stem(project: dict) -> str:
    return fmark.safe_name(family(project))


def _sparse_layers(font, project: dict) -> list[str]:
    names = []
    for n, sparse in enumerate(project.get("sparse") or []):
        name = sparse.get("name") or "sparse.%d" % (n + 1)
        layer = font.layers.newLayer(name)
        for gname, data in sparse["glyphs"].items():
            g = layer.newGlyph(gname)
            g.width = data.get("width", 0)
            outline.draw_points(data, g.getPointPen())
            for a in data.get("anchors", []):
                g.anchors.append(Anchor(x=a["x"], y=a["y"], name=a.get("name") or None))
        names.append(name)
    return names


def _master_files(project: dict) -> list[str]:
    used, out = set(), []
    for master in project["masters"]:
        file = "%s-%s" % (stem(project), fmark.safe_name(master["name"]))
        while file.lower() in used:
            file += "_"
        used.add(file.lower())
        out.append(file)
    return out


def file_names(project: dict, kind: str) -> list[str]:
    if kind != "ufo":
        return ["%s.%s" % (stem(project), kind)]
    return ([stem(project) + ".designspace"] if project["axes"] else []) + [file + ".ufo" for file in _master_files(project)]


def designspace(project: dict, folder: Path) -> DesignSpaceDocument:
    ds = DesignSpaceDocument()
    for axis in project["axes"]:
        ds.addAxis(AxisDescriptor(name=axis["name"], tag=axis["tag"], minimum=axis["minimum"], default=axis["default"], maximum=axis["maximum"],
                                  map=[tuple(p) for p in axis.get("map", [])], hidden=bool(axis.get("hidden"))))
    fam = family(project)
    base = stem(project)
    default = fmark._default_index(project)
    default_source = None
    for index, (master, file) in enumerate(zip(project["masters"], _master_files(project))):
        font = fmark.ufo_from_master(master, project)
        source = SourceDescriptor(filename=file + ".ufo", path=str(folder / (file + ".ufo")), font=font, location=dict(master["location"]),
                                  styleName=master["info"].get("styleName") or master["name"], familyName=master["info"].get("familyName") or fam, name=master["name"])
        ds.addSource(source)
        if index == default:
            default_source = source
    if default_source is not None and project["axes"]:
        for n, layer in enumerate(_sparse_layers(default_source.font, project)):
            ds.addSource(SourceDescriptor(filename=default_source.filename, path=default_source.path, font=default_source.font, layerName=layer,
                                          location=dict(project["sparse"][n]["location"]), familyName=fam, name="sparse.%d" % (n + 1)))
    for inst in project.get("instances") or []:
        ds.addInstance(InstanceDescriptor(name=inst["name"], familyName=fam, styleName=inst["name"], designLocation=dict(inst["location"]),
                                          filename="instances/%s-%s.ufo" % (base, fmark.safe_name(inst["name"])),
                                          lib={"ai.formmark.export": {"static": inst.get("static", True), "variable": inst.get("variable", True)}}))
    for rule in project.get("rules") or []:
        ds.addRule(RuleDescriptor(name=rule["name"], conditionSets=[[{"name": c["axis"], "minimum": c["minimum"], "maximum": c["maximum"]} for c in rule["conditions"]]],
                                  subs=[tuple(s) for s in rule["subs"]]))
    skip = [n for n in project["glyphOrder"] if project["masters"][0]["glyphs"][n].get("export") is False]
    if skip:
        ds.lib["public.skipExportGlyphs"] = skip
    return ds


def _target(folder: Path, name: str) -> Path:
    path = Path(folder) / name
    if path.is_dir() and not (path / "metainfo.plist").is_file():
        raise ModelError("%s exists and is not a UFO, so it was left alone." % path)
    if path.exists() and not path.is_dir() and path.suffix == ".ufo":
        raise ModelError("%s exists and is not a UFO folder, so it was left alone." % path)
    return path


def write_ufo(project: dict, folder: Path) -> list[Path]:
    folder = Path(folder)
    ds = designspace(project, folder)
    files = []
    for source in ds.sources:
        if source.layerName:
            continue
        path = _target(folder, source.filename)
        source.font.save(path, overwrite=True)
        files.append(path)
    if project["axes"]:
        path = folder / (stem(project) + ".designspace")
        ds.write(str(path))
        files.insert(0, path)
    return files


def to_gsfont(project: dict, version: int = 3):
    try:
        import glyphsLib
    except ImportError:
        from app.core import config

        raise ModelError(config.not_on_android("Exporting .glyphs files", "Export UFO or VFJ instead.") if config.on_android()
                         else "Exporting .glyphs files needs glyphsLib, which is missing from this install; run ./formmark install.") from None
    ds = designspace(project, Path("."))
    source = ds if project["axes"] else [ds.sources[0].font]
    try:
        gs = glyphsLib.to_glyphs(source, ufo_module=ufoLib2, minimize_ufo_diffs=True)
    except Exception as exc:
        raise ModelError("The project could not be written as a .glyphs file: %s" % exc) from None
    tags = {a["tag"] for a in project["axes"]}
    for i in reversed(range(len(gs.axes))):
        if gs.axes[i].axisTag not in tags:
            del gs.axes[i]
            for holder in list(gs.masters) + list(gs.instances):
                values = list(holder.axes)
                if i < len(values):
                    del values[i]
                    holder.axes = values
    seen: set[str] = set()
    for cls in list(gs.classes):
        if cls.name in seen:
            gs.classes.remove(cls)
        seen.add(cls.name)
    metrics_keys(gs, project)
    gs.format_version = 2 if version == 2 else 3
    add_smart_components(gs, project)
    return gs


def smart_axes(g: dict):
    axes = varc.axes_of(g)
    if not axes:
        return None
    def ends(a, v):
        return float(v) in (float(a["minimum"]), float(a["maximum"]))

    if not all(ends(a, a["default"]) for a in axes):
        return None
    if not all(ends(a, (lm.get("location") or {}).get(a["name"], a["default"])) for lm in g.get("localMasters") or [] for a in axes):
        return None
    return axes


def _pole(a: dict, v) -> int:
    return 1 if float(v) == float(a["minimum"]) else 2


def add_smart_components(gs, project: dict) -> None:
    import uuid

    from glyphsLib.classes import GSAnchor, GSLayer, GSSmartComponentAxis

    first = project["masters"][0]["glyphs"]
    smart = {}
    for name in project["glyphOrder"]:
        axes = smart_axes(first[name])
        gg = gs.glyphs[name]
        if not axes or gg is None:
            continue
        defs = []
        for a in axes:
            x = GSSmartComponentAxis()
            x.name, x.bottomValue, x.topValue = a["name"], a["minimum"], a["maximum"]
            defs.append(x)
        gg.smartComponentAxes = defs
        smart[name] = {a["name"] for a in axes}
        for m, gm in zip(project["masters"], gs.masters):
            gg.layers[gm.id].smartComponentPoleMapping = {a["name"]: _pole(a, a["default"]) for a in axes}
            for lm in m["glyphs"][name].get("localMasters") or []:
                layer = GSLayer()
                layer.name = lm.get("name") or "layer"
                layer.associatedMasterId = gm.id
                layer.layerId = str(uuid.uuid4()).upper()
                gg.layers.append(layer)
                layer.width = lm.get("width", 0)
                outline.draw_points({"contours": lm.get("contours", []), "components": lm.get("components", [])}, layer.getPointPen())
                for an in lm.get("anchors", []):
                    layer.anchors.append(GSAnchor(an.get("name") or "", (an["x"], an["y"])))
                layer.smartComponentPoleMapping = {a["name"]: _pole(a, (lm.get("location") or {}).get(a["name"], a["default"])) for a in axes}
    if not smart:
        return
    for name in project["glyphOrder"]:
        gg = gs.glyphs[name]
        if gg is None:
            continue
        for m, gm in zip(project["masters"], gs.masters):
            layer = gg.layers[gm.id]
            comps = list(layer.components) if layer is not None else []
            for c, gc in zip(m["glyphs"][name].get("components", []), comps):
                values = {k: v for k, v in (c.get("location") or {}).items() if k in smart.get(c["base"], ())}
                if values and gc.name == c["base"]:
                    gc.smartComponentValues = values


def restore_smart(gs, sources: list) -> None:
    for master, source in zip(gs.masters, sources):
        font = source.font
        for glyph in gs.glyphs:
            if glyph.name not in font:
                continue
            ufo = font[glyph.name]
            layer = glyph.layers[master.id]
            if layer is None:
                continue
            comps = list(layer.components)
            if any(c.smartComponentValues for c in comps):
                ufo.clearContours()
                ufo.clearComponents()
                layer.drawPoints(ufo.getPointPen())
                if fmark.COMPONENTS_LIB not in ufo.lib:
                    ufo.lib[fmark.COMPONENTS_LIB] = [{"location": {k: outline._num(v) for k, v in c.smartComponentValues.items()}} if c.smartComponentValues else {} for c in comps]
            if not glyph.smartComponentAxes or fmark.AXES_LIB in ufo.lib:
                continue
            poles = layer.smartComponentPoleMapping or {}
            axes = []
            for ax in glyph.smartComponentAxes:
                lo, hi = sorted((float(ax.bottomValue), float(ax.topValue)))
                axes.append({"name": ax.name, "minimum": outline._num(lo), "default": outline._num(float(ax.bottomValue if poles.get(ax.name, 2) == 1 else ax.topValue)), "maximum": outline._num(hi)})
            ufo.lib[fmark.AXES_LIB] = axes
            local = []
            for other in glyph.layers:
                if other.associatedMasterId != master.id or other.layerId == master.id or not other.smartComponentPoleMapping:
                    continue
                collect = outline.Collect()
                other.drawPoints(collect)
                where = {ax.name: outline._num(float(ax.bottomValue if other.smartComponentPoleMapping.get(ax.name, poles.get(ax.name, 2)) == 1 else ax.topValue))
                         for ax in glyph.smartComponentAxes}
                local.append({"name": other.name or "layer", "location": where, "width": outline._num(other.width or 0), "contours": collect.contours,
                              "components": collect.components, "anchors": [{"name": a.name or "", "x": outline._num(a.position.x), "y": outline._num(a.position.y)} for a in other.anchors]})
            if local:
                ufo.lib[fmark.LOCAL_LIB] = local


KEY_ATTRS = (("left", "leftMetricsKey"), ("right", "rightMetricsKey"), ("width", "widthMetricsKey"))


def metrics_keys(gs, project: dict) -> None:
    ids = [m.id for m in gs.masters]
    for glyph in gs.glyphs:
        per = [(m["glyphs"].get(glyph.name) or {}).get("metricsKeys") or {} for m in project["masters"]]
        if not any(per):
            continue
        first = per[0]
        for side, attr in KEY_ATTRS:
            setattr(glyph, attr, first.get(side) or None)
        for mid, keys in zip(ids, per):
            layer = glyph.layers[mid]
            if layer is None:
                continue
            if fmark.KEYS_LIB in layer.userData:
                del layer.userData[fmark.KEYS_LIB]
            if keys != first:
                for side, attr in KEY_ATTRS:
                    setattr(layer, attr, keys.get(side) or None)


def read_metrics_keys(glyph, layer) -> dict:
    out = {}
    for side, attr in KEY_ATTRS:
        value = getattr(layer, attr, None) or getattr(glyph, attr, None)
        if isinstance(value, str) and value.strip():
            text = value.strip()
            out[side] = text if text.startswith("=") else "=" + text
    return out


def write_glyphs(project: dict, folder: Path, version: int = 3) -> list[Path]:
    gs = to_gsfont(project, version)
    path = Path(folder) / (stem(project) + ".glyphs")
    gs.save(str(path))
    return [path]


def glyphs_extras(gs, ds) -> None:
    from glyphsLib.builder.constants import GLYPHS_COLORS
    from ufoLib2.objects import Guideline

    sources = [s for s in ds.sources if not s.layerName and s.font is not None]
    for master, source in zip(gs.masters, sources):
        font = source.font
        for glyph in gs.glyphs:
            if glyph.name not in font:
                continue
            ufo = font[glyph.name]
            if glyph.note and not ufo.note:
                ufo.note = glyph.note
            colour = glyph.color
            if "public.markColor" not in ufo.lib:
                if isinstance(colour, list) and len(colour) == 4:
                    ufo.lib["public.markColor"] = ",".join("%g" % round(v / 255, 3) for v in colour)
                elif isinstance(colour, int) and 0 <= colour < len(GLYPHS_COLORS):
                    ufo.lib["public.markColor"] = GLYPHS_COLORS[colour]
            layer = glyph.layers[master.id]
            if layer is None:
                continue
            keys = read_metrics_keys(glyph, layer)
            if keys and fmark.KEYS_LIB not in ufo.lib:
                ufo.lib[fmark.KEYS_LIB] = keys
            if not ufo.guidelines:
                for guide in layer.guides or []:
                    pos = guide.position
                    ufo.guidelines.append(Guideline(x=pos.x, y=pos.y, angle=guide.angle or 0, name=guide.name or None))
            for key, value in dict(layer.userData).items():
                if key.startswith("ai.formmark.") and key not in ufo.lib:
                    ufo.lib[key] = copy.deepcopy(value)
    restore_smart(gs, sources)
    if len(sources) == 1 and ds.axes and all(a.minimum == a.maximum for a in ds.axes):
        ds.axes = []
        for source in ds.sources:
            source.location = {}
        for inst in ds.instances:
            inst.location = {}
            inst.designLocation = {}


def _n(v) -> str:
    return str(outline._num(v))


def _node(points: list[dict], inferred: str, kind: str, smooth: bool) -> str:
    text = "  ".join("%s %s" % (_n(p["x"]), _n(p["y"])) for p in points)
    flags = []
    if kind != inferred:
        flags.append({"move": "m", "line": "l", "curve": "c", "qcurve": "q", None: "off"}[kind])
    if smooth:
        flags.append("s")
    return " ".join([text] + flags)


def vfj_contour(points: list[dict]) -> dict:
    if not any(p.get("type") for p in points):
        return {"nodes": [_node(points, "curve", None, False)]}
    open_ = points[0].get("type") == "move"
    if open_:
        seq, nodes = points[1:], [_node(points[:1], "move", "move", bool(points[0].get("smooth")))]
    else:
        k = next(i for i, p in enumerate(points) if p.get("type"))
        seq, nodes = points[k + 1:] + points[:k + 1], []
    groups, offs = [], []
    for p in seq:
        offs.append(p)
        if p.get("type"):
            groups.append(offs)
            offs = []
    if not open_:
        groups = groups[-1:] + groups[:-1]
    for g in groups:
        nodes.append(_node(g, "line" if len(g) == 1 else "curve", g[-1]["type"], bool(g[-1].get("smooth"))))
    out = {"nodes": nodes}
    if open_:
        out["open"] = True
    return out


def _transform(t) -> dict:
    xx, xy, yx, yy, dx, dy = (outline._num(v) for v in (t or outline.IDENTITY))
    out = {}
    for key, value, plain in (("xOffset", dx, 0), ("yOffset", dy, 0), ("xScale", xx, 1), ("yScale", yy, 1), ("xy", xy, 0), ("yx", yx, 0)):
        if value != plain:
            out[key] = value
    return out


def vfj_layer(name: str, data: dict, location: dict | None = None) -> dict:
    elements = []
    if data.get("contours"):
        elements.append({"elementData": {"contours": [vfj_contour(c) for c in data["contours"]]}})
    for c in data.get("components", []):
        el = {"component": {"glyphName": c["base"]}}
        tr = _transform(c.get("transform"))
        if tr:
            el["transform"] = tr
        elements.append(el)
    layer = {"name": name, "advanceWidth": outline._num(data.get("width", 0))}
    if elements:
        layer["elements"] = elements
    if data.get("anchors"):
        layer["anchors"] = [{"name": a.get("name", ""), "point": "%s %s" % (_n(a["x"]), _n(a["y"]))} for a in data["anchors"]]
    if data.get("guidelines"):
        layer["guidelines"] = [{"name": g.get("name", ""), "point": "%s %s" % (_n(g.get("x", 0)), _n(g.get("y", 0))), "angle": outline._num(g.get("angle", 0))}
                               for g in data["guidelines"]]
    if location is not None:
        layer["location"] = dict(location)
    return layer


def _class_name(group: str) -> tuple[str, list[str]]:
    for prefix, tag in (("public.kern1.", "kerning:1st"), ("public.kern2.", "kerning:2nd")):
        if group.startswith(prefix):
            return group[len(prefix):], [tag]
    return group, []


def _side(name: str, prefix: str) -> str:
    return "@" + name[len(prefix):] if name.startswith(prefix) else name


def vfj_doc(project: dict) -> dict:
    default = fmark._default_index(project)
    dm = project["masters"][default]
    info = dm["info"]
    font = {"familyName": family(project), "version": "%d.%03d" % (info.get("versionMajor", 1) or 0, info.get("versionMinor", 0) or 0),
            "upm": info.get("unitsPerEm", 1000), "glyphsCount": len(project["glyphOrder"]), "defaultMaster": dm["name"]}
    for field, key in FONT_INFO.items():
        if info.get(field) is not None:
            font[key] = info[field]
    masters = []
    for m in project["masters"]:
        fm = {"name": m["name"], "location": dict(m["location"])}
        for field, key in MASTER_INFO.items():
            if m["info"].get(field) is not None:
                fm[key] = copy.deepcopy(m["info"][field])
        pairs = {}
        for left, rights in m.get("kerning", {}).items():
            row = pairs.setdefault(_side(left, "public.kern1."), {})
            for right, value in rights.items():
                row[_side(right, "public.kern2.")] = outline._num(value)
        if pairs:
            fm["kerning"] = {"pairs": pairs}
        masters.append({"fontMaster": fm})
    font["masters"] = masters
    if project["axes"]:
        font["axes"] = [dict({"name": a["name"], "tag": a["tag"], "shortName": a["tag"], "minimum": a["minimum"], "default": a["default"], "maximum": a["maximum"]},
                             **({"map": a["map"]} if a.get("map") else {}), **({"hidden": True} if a.get("hidden") else {})) for a in project["axes"]]
    if project.get("instances"):
        font["instances"] = [{"name": i["name"], "tsn": i["name"], "location": dict(i["location"]), "static": i.get("static", True), "variable": i.get("variable", True)}
                             for i in project["instances"]]
    classes = []
    for group, members in project.get("groups", {}).items():
        name, tags = _class_name(group)
        entry = {"name": name, "names": list(members)}
        if tags:
            entry["tags"] = tags
        classes.append(entry)
    if classes:
        font["classes"] = classes
    if project.get("features"):
        font["openTypeFeatures"] = {"code": project["features"]}
    glyphs = []
    for name in project["glyphOrder"]:
        first = dm["glyphs"][name]
        g = {"name": name}
        if first.get("unicodes"):
            g["unicode"] = ",".join("%04X" % u for u in first["unicodes"])
        if first.get("mark"):
            g["color"] = first["mark"]
        if first.get("note"):
            g["note"] = first["note"]
        if first.get("export") is False:
            g["export"] = False
        g["layers"] = [vfj_layer(m["name"], m["glyphs"][name]) for m in project["masters"]]
        for n, sparse in enumerate(project.get("sparse") or []):
            if name in sparse["glyphs"]:
                g["layers"].append(vfj_layer(sparse.get("name") or "sparse.%d" % (n + 1), sparse["glyphs"][name], sparse["location"]))
        glyphs.append(g)
    font["glyphs"] = glyphs
    return {"version": VFJ_VERSION, "font": font}


def write_vfj(project: dict, folder: Path) -> list[Path]:
    path = Path(folder) / (stem(project) + ".vfj")
    path.write_text(json.dumps(vfj_doc(project), indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return [path]


NUMBER = re.compile(r"^-?\d+(\.\d+)?([eE]-?\d+)?$")
FLAG_TYPES = {"m": "move", "l": "line", "c": "curve", "q": "qcurve", "off": None}


def _xy(text) -> tuple:
    try:
        x, y = str(text).split()[:2]
        return outline._num(x), outline._num(y)
    except ValueError:
        raise ModelError("A point in the VFJ file is not two numbers: %s" % text) from None


def _parse_node(text: str, first_open: bool) -> tuple[list[dict], str | None, bool]:
    words = str(text).split()
    nums = [w for w in words if NUMBER.match(w)]
    flags = [w for w in words if not NUMBER.match(w)]
    if not nums or len(nums) % 2:
        raise ModelError("A node in the VFJ file is not a list of points: %s" % text)
    pts = [{"x": outline._num(nums[i]), "y": outline._num(nums[i + 1])} for i in range(0, len(nums), 2)]
    kind = "move" if first_open else "line" if len(pts) == 1 else "curve"
    for f in flags:
        if f in FLAG_TYPES:
            kind = FLAG_TYPES[f]
    return pts, kind, "s" in flags


def contour_of(c: dict) -> list[dict]:
    nodes = c.get("nodes") or []
    open_ = bool(c.get("open"))
    groups = []
    for i, text in enumerate(nodes):
        pts, kind, smooth = _parse_node(text, open_ and i == 0)
        if kind:
            pts[-1]["type"] = kind
            if smooth:
                pts[-1]["smooth"] = True
        groups.append(pts)
    if not groups:
        return []
    if open_ or groups[0][-1].get("type") is None:
        return [p for g in groups for p in g]
    head = groups[0]
    return head[-1:] + [p for g in groups[1:] for p in g] + head[:-1]


def _matrix(tr: dict) -> list:
    tr = tr or {}
    return [outline._num(tr.get(k, d)) for k, d in (("xScale", 1), ("xy", 0), ("yx", 0), ("yScale", 1), ("xOffset", 0), ("yOffset", 0))]


def glyph_of_layer(layer: dict) -> dict:
    g = model.new_glyph()
    g["width"] = outline._num(layer.get("advanceWidth", 0) or 0)
    for el in layer.get("elements") or []:
        if not isinstance(el, dict):
            continue
        if isinstance(el.get("component"), dict) and el["component"].get("glyphName"):
            g["components"].append({"base": str(el["component"]["glyphName"]), "transform": _matrix(el.get("transform"))})
        for c in (el.get("elementData") or {}).get("contours") or []:
            pts = contour_of(c)
            if pts:
                g["contours"].append(pts)
    for a in layer.get("anchors") or []:
        x, y = _xy(a.get("point", "0 0"))
        g["anchors"].append({"name": str(a.get("name") or ""), "x": x, "y": y})
    for gl in layer.get("guidelines") or []:
        x, y = _xy(gl.get("point", "0 0"))
        g["guidelines"].append({"name": str(gl.get("name") or ""), "x": x, "y": y, "angle": outline._num(gl.get("angle", 0) or 0)})
    return g


def import_vfj(path: Path) -> dict:
    try:
        doc = json.loads(Path(path).read_text(encoding="utf-8"))
        font = doc["font"]
        raw_masters = [m.get("fontMaster", m) for m in font.get("masters") or []]
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        raise ModelError("%s could not be read as a VFJ file." % Path(path).name) from None
    if not raw_masters:
        raise ModelError("%s holds no master." % Path(path).name)
    axes = [model.clean_axis({"name": a["name"], "tag": a.get("tag") or a.get("shortName") or a["name"][:4], "minimum": a["minimum"], "default": a["default"],
                              "maximum": a["maximum"], "map": a.get("map") or [], "hidden": a.get("hidden")}) for a in font.get("axes") or []]
    shared = {}
    for field, key in FONT_INFO.items():
        if font.get(key) is not None:
            shared[field] = font[key]
    shared["familyName"] = font.get("familyName") or Path(path).stem
    shared["unitsPerEm"] = int(font.get("upm") or 1000)
    groups, kern1, kern2 = {}, {}, {}
    for c in font.get("classes") or []:
        tags = c.get("tags") or []
        name = str(c.get("name") or "")
        if not name:
            continue
        full = "public.kern1." + name if "kerning:1st" in tags else "public.kern2." + name if "kerning:2nd" in tags else name
        groups[full] = [str(n) for n in c.get("names") or []]
        if "kerning:1st" in tags:
            kern1[name] = full
        if "kerning:2nd" in tags:
            kern2[name] = full
    masters, by_name = [], {}
    for raw in raw_masters:
        info = dict(shared)
        for field, key in MASTER_INFO.items():
            if raw.get(key) is not None:
                info[field] = raw[key]
        kerning = {}
        for left, rights in ((raw.get("kerning") or {}).get("pairs") or {}).items():
            lname = kern1.get(left[1:], "public.kern1." + left[1:]) if left.startswith("@") else left
            for right, value in (rights or {}).items():
                rname = kern2.get(right[1:], "public.kern2." + right[1:]) if right.startswith("@") else right
                kerning.setdefault(lname, {})[rname] = outline._num(value)
        m = {"name": str(raw.get("name") or "Master"), "location": {k: float(v) for k, v in (raw.get("location") or {}).items()}, "info": info, "glyphs": {}, "kerning": kerning}
        masters.append(m)
        by_name[m["name"]] = m
    order, sparse = [], {}
    for g in font.get("glyphs") or []:
        name = model.check_glyph_name(g.get("name"))
        order.append(name)
        unicodes = [int(u, 16) for u in str(g.get("unicode") or "").replace(" ", "").split(",") if u]
        for layer in g.get("layers") or []:
            data = glyph_of_layer(layer)
            data["unicodes"] = list(unicodes)
            if g.get("color"):
                data["mark"] = str(g["color"])
            if g.get("note"):
                data["note"] = str(g["note"])
            if g.get("export") is False:
                data["export"] = False
            target = by_name.get(layer.get("name"))
            if target is not None and "location" not in layer:
                target["glyphs"][name] = data
            elif isinstance(layer.get("location"), dict):
                entry = sparse.setdefault(str(layer.get("name")), {"name": str(layer.get("name")), "location": {k: float(v) for k, v in layer["location"].items()}, "glyphs": {}})
                entry["glyphs"][name] = {k: data[k] for k in ("width", "contours", "components", "anchors")}
        for m in masters:
            if name not in m["glyphs"]:
                blank = model.new_glyph(unicodes=unicodes)
                m["glyphs"][name] = blank
    project = {
        "format": model.FORMAT, "version": model.FORMAT_VERSION, "kind": "font", "name": model.check_name(str(shared["familyName"])[:model.NAME_MAX]),
        "axes": axes, "masters": masters, "glyphOrder": order, "groups": groups, "features": str((font.get("openTypeFeatures") or {}).get("code") or ""),
        "fea": model.default_fea(), "icons": {},
        "instances": [{"name": i.get("name") or i.get("tsn") or "Instance", "location": i.get("location") or {}, "static": i.get("static", True), "variable": i.get("variable", True)}
                      for i in font.get("instances") or []],
        "sparse": list(sparse.values()),
    }
    return model.check_project(project)


def reread(kind: str, files: list[Path]) -> dict:
    main = files[0]
    if kind == "ufo":
        return fmark.import_designspace(main) if main.suffix == ".designspace" else fmark.import_ufo(main)
    if kind == "glyphs":
        return fmark.import_glyphs(main)
    return import_vfj(main)


def _fea_text(text: str) -> str:
    return "\n".join(" ".join(line.split()) for line in (text or "").splitlines() if line.strip() and not line.strip().startswith("#"))


def _fea_statements(text: str, glyphs) -> list[str] | None:
    import io

    from fontTools.feaLib.parser import Parser

    try:
        doc = Parser(io.StringIO(text or ""), glyphNames=set(glyphs)).parse()
    except Exception:
        return None
    return sorted(" ".join(s.asFea().split()) for s in doc.statements if type(s).__name__ != "Comment")


def features_match(a: str, b: str, glyphs) -> str:
    if _fea_text(a) == _fea_text(b):
        return "same"
    sa, sb = _fea_statements(a, glyphs), _fea_statements(b, glyphs)
    if sa is not None and sa == sb:
        return "reordered"
    return "different"


WHY = {
    ("glyphs", "rules"): "a .glyphs file keeps alternates as bracket layers inside one glyph, so a rule that swaps two separate glyphs has no record there",
    ("vfj", "rules"): "the VFJ export has no record for designspace substitution rules",
    ("vfj", "fea"): "they are FormMark's own settings beside the feature code, which is carried",
    ("glyphs", "anchors"): "made of components read back with anchors taken from those components, as the format's programs expect; nothing was dropped",
    ("vfj", "components"): "a VFJ component has a transform but no place on axes, so variable components read back as plain components drawn at the base glyph's default",
    ("vfj", "axes"): "the VFJ export has no record for a glyph's own axes",
    ("vfj", "localMasters"): "the VFJ export has no record for glyph layers on a glyph's own axes",
    ("vfj", "skins"): "the VFJ export has no record for skins, so the skeleton paths are written as open paths",
    ("vfj", "skindefs"): "the VFJ export has no record for them",
}


def _some(names: list[str]) -> str:
    return ", ".join(names[:6]) + (" and %d more" % (len(names) - 6) if len(names) > 6 else "")


def _plain(v):
    if isinstance(v, bool):
        return int(v)
    if isinstance(v, float) and v.is_integer():
        return int(v)
    if isinstance(v, dict):
        return {str(k): _plain(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_plain(x) for x in v]
    return v


def _same(a, b) -> bool:
    return json.dumps(_plain(a), sort_keys=True, default=str) == json.dumps(_plain(b), sort_keys=True, default=str)


def _rotations(a: list, b: list) -> bool:
    if len(a) != len(b):
        return False
    for ca, cb in zip(a, b):
        if _same(ca, cb):
            continue
        if len(ca) != len(cb) or not any(_same(ca[i:] + ca[:i], cb) for i in range(1, len(ca))):
            return False
    return True


def _glyphs(n: int) -> str:
    return "1 glyph" if n == 1 else "%d glyphs" % n


def _why(kind: str, topic: str) -> str:
    return " (%s)" % WHY[(kind, topic)] if (kind, topic) in WHY else ""


def compare(a: dict, b: dict, kind: str = "") -> list[str]:
    notes = []
    names_a, names_b = set(a["glyphOrder"]), set(b["glyphOrder"])
    if names_a - names_b:
        notes.append("Glyphs missing after reading the file back: %s." % _some(sorted(names_a - names_b)))
    if names_b - names_a:
        notes.append("Glyphs added on reading the file back: %s." % _some(sorted(names_b - names_a)))
    if a["kind"] != b["kind"]:
        notes.append("The project kind (%s) is not carried; the file reads back as a %s project." % (a["kind"], b["kind"]))
    ma = [(m["name"], {k: float(v) for k, v in m["location"].items()}) for m in a["masters"]]
    mb = [(m["name"], {k: float(v) for k, v in m["location"].items()}) for m in b["masters"]]
    if ma != mb:
        notes.append("Masters read back as %s, not %s." % ("; ".join("%s %s" % m for m in mb), "; ".join("%s %s" % m for m in ma)))
    if not _same(a["axes"], b["axes"]):
        notes.append("Axes differ after reading the file back.")
    for name, label in (("instances", "Instances"), ("rules", "Substitution rules"), ("sparse", "Sparse (intermediate) layers")):
        if not _same(a.get(name) or [], b.get(name) or []):
            notes.append("%s differ after reading the file back: %d written, %d read%s." % (label, len(a.get(name) or []), len(b.get(name) or []), _why(kind, name)))
    if not _same(a.get("groups") or {}, b.get("groups") or {}):
        lost = sorted(set(a.get("groups") or {}) - set(b.get("groups") or {}))
        notes.append("Glyph groups differ after reading the file back%s." % (": %s are missing" % _some(lost) if lost else ""))
    fea = features_match(a.get("features") or "", b.get("features") or "", a["glyphOrder"])
    if fea == "reordered":
        notes.append("The feature code reads back with the same statements in a different layout: glyph classes move into the format's class records and come back at the top.")
    elif fea == "different":
        notes.append("The feature code reads back with different statements; check it in Feature Code.")
    if not _same(model.clean_fea(a.get("fea")), model.clean_fea(b.get("fea"))):
        notes.append("FormMark's feature settings (features switched off, feature names, languages and kerning locks) are not carried%s." % _why(kind, "fea"))
    if (a.get("icons") or {}) and not _same(a.get("icons") or {}, b.get("icons") or {}):
        notes.append("The icon set settings (grid, sets, tags, licences, palettes, codepoints) live only in the .fmark project and are not carried.")
    if (a.get("exportPresets") or {}) and not _same(a.get("exportPresets") or {}, b.get("exportPresets") or {}):
        notes.append("Export presets live only in the .fmark project and are not carried.")
    if a.get("skins") and not _same(a["skins"], b.get("skins") or []):
        notes.append("The font's skins (%s) are not carried%s." % (_some([s["name"] for s in a["skins"]]), _why(kind, "skindefs")))
    other = sorted(k for k in a if k not in PROJECT_KEYS and k != "skins" and a[k] and not _same(a[k], b.get(k)))
    if other:
        notes.append("Project data that lives only in the .fmark project is not carried: %s." % ", ".join(other))
    pairs = {m["name"]: m for m in b["masters"]}
    info_diff: set[str] = set()
    kern_diff = 0
    fields: dict[str, list[str]] = {}
    for m in a["masters"]:
        other = pairs.get(m["name"])
        if other is None:
            continue
        for field, value in m["info"].items():
            if not _same(value, other["info"].get(field)):
                info_diff.add(field)
        flat_a = {(l, r): v for l, row in m.get("kerning", {}).items() for r, v in row.items()}
        flat_b = {(l, r): v for l, row in other.get("kerning", {}).items() for r, v in row.items()}
        kern_diff += sum(1 for k in set(flat_a) | set(flat_b) if flat_a.get(k) != flat_b.get(k))
        for name in a["glyphOrder"]:
            ga, gb = m["glyphs"].get(name), other["glyphs"].get(name)
            if ga is None or gb is None:
                continue
            for field in (set(GLYPH_FIELDS) | set(ga) | set(gb)) - set(DERIVED):
                va, vb = ga.get(field), gb.get(field)
                if field == "export":
                    va, vb = va is not False, vb is not False
                if not va and not vb:
                    continue
                if not _same(va, vb):
                    key = "propagated" if field == "anchors" and kind == "glyphs" and not va and ga.get("components") else field
                    if field == "contours" and _rotations(va or [], vb or []):
                        key = "rotated"
                    fields.setdefault(key, [])
                    if name not in fields[key]:
                        fields[key].append(name)
    if info_diff:
        notes.append("Font info fields that read back differently: %s." % ", ".join(sorted(info_diff)))
    if kern_diff:
        notes.append("%d kerning pairs read back differently." % kern_diff)
    for field, names in sorted(fields.items()):
        if field == "rotated":
            notes.append("%s read back with a closed contour that starts on its first on-curve point; the outline and point count are the same: %s." % (_glyphs(len(names)), _some(names)))
            continue
        if field == "propagated":
            notes.append("%s %s: %s." % (_glyphs(len(names)), WHY[("glyphs", "anchors")], _some(names)))
            continue
        notes.append("%s differ in %s after reading the file back%s: %s." % (FIELD_WORDS.get(field, field).capitalize(), _glyphs(len(names)), _why(kind, field), _some(names)))
    return notes


def carry_notes(project: dict, kind: str) -> list:
    if kind == "vfj" or not varc.has_variation(project):
        return []
    first = project["masters"][0]["glyphs"]
    order = project["glyphOrder"]
    with_axes = [n for n in order if first[n].get("axes")]
    font_axes = {a["name"] for a in project["axes"]}
    placed_on_font = [n for n in order if any(set(c.get("location") or {}) & font_axes for m in project["masters"] for c in m["glyphs"][n].get("components", []))]
    skinned = [n for n in order if first[n].get("skins")]
    if kind == "ufo":
        return ["Variable components, glyph axes, glyph layers and skins are kept in FormMark's glyph lib keys (%s, %s, %s, %s); other programs draw variable components at the base glyph's default drawing and see skeleton paths as open paths."
                % (fmark.COMPONENTS_LIB, fmark.AXES_LIB, fmark.LOCAL_LIB, fmark.SKINS_LIB)]
    notes = []
    mapped = [n for n in with_axes if smart_axes(first[n])]
    if mapped:
        notes.append("The glyph axes and glyph layers of %s are written as smart component axes and layers, and the places of the components that use them as smart component values, which programs that read .glyphs files interpolate." % _some(mapped))
    odd = [n for n in with_axes if n not in mapped]
    if odd:
        notes.append("%s %s a default or glyph layers away from the ends of their axes, which smart components cannot express; FormMark keeps them in the file's user data and other programs see only the glyph's own drawing." % (_some(odd), "has" if len(odd) == 1 else "have"))
    if placed_on_font:
        notes.append("Components placed on the font's axes have no smart component record (%s); FormMark keeps those places in user data and other programs draw them at the master's own drawing of the base glyph." % _some(placed_on_font))
    if skinned:
        notes.append("Skins have no record in a .glyphs file; FormMark keeps them in user data and other programs see the skeleton paths of %s as open paths." % _some(skinned))
    return notes


def export(project: dict, kind: str, folder: Path, version: int = 3) -> dict:
    if kind not in FORMATS:
        raise ModelError("The interchange formats are %s." % ", ".join(FORMATS))
    live = booleans.has_any(project)
    if kind != "ufo":
        project = booleans.flat_project(project)
    project = model.check_project(copy.deepcopy(project))
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    if kind == "ufo":
        files = write_ufo(project, folder)
    elif kind == "glyphs":
        files = write_glyphs(project, folder, version)
    else:
        files = write_vfj(project, folder)
    notes = []
    if live:
        notes.append("Live booleans were kept as operands with their stack in each glyph's lib (%s), so FormMark reopens them live." % booleans.LIB if kind == "ufo"
                     else "Live booleans were written as their results, since the format has no record for them.")
    if kind == "ufo" and len(project["masters"]) > 1 and not project["axes"]:
        notes.append("The project has masters but no axes, so no .designspace was written; each master is its own UFO.")
    notes += carry_notes(project, kind)
    try:
        back = reread(kind, files)
        carried = compare(project, back, kind)
    except ModelError as exc:
        back, carried = None, ["The written file could not be read back to check it: %s" % exc]
    return {"files": [str(f) for f in files], "format": kind, "notCarried": notes + carried, "checked": back is not None,
            "glyphs": len(project["glyphOrder"]), "masters": len(project["masters"])}
