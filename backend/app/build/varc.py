from fontTools.designspaceLib import AxisDescriptor, SourceDescriptor
from fontTools.misc.fixedTools import floatToFixed as fl2fi
from fontTools.misc.vector import Vector
from fontTools.ttLib import newTable
from fontTools.ttLib.tables import otTables as ot
from fontTools.varLib.models import VariationModel, normalizeValue
from fontTools.varLib.multiVarStore import OnlineMultiVarStoreBuilder
from ufoLib2.objects import Anchor

from app.doc import interp, outline, varc

FIELDS = (("x", "translateX"), ("y", "translateY"), ("rotation", "rotation"), ("scaleX", "scaleX"), ("scaleY", "scaleY"),
          ("skewX", "skewX"), ("skewY", "skewY"), ("centerX", "tCenterX"), ("centerY", "tCenterY"))


def hidden_axes(project: dict) -> dict:
    first = project["masters"][0]["glyphs"]
    keys: dict = {}
    names: dict = {}
    taken = {a["name"] for a in project["axes"]} | {a["tag"] for a in project["axes"]}
    for gname in project["glyphOrder"]:
        for a in varc.axes_of(first.get(gname) or {}):
            key = (a["name"], float(a["minimum"]), float(a["default"]), float(a["maximum"]))
            if key in keys:
                continue
            n = len(keys)
            tag = "V%03d" % n
            while tag in taken:
                n += 1
                tag = "V%03d" % n
            taken.add(tag)
            label = a["name"]
            k = 2
            while label in taken or label in names:
                label = "%s %d" % (a["name"], k)
                k += 1
            names[label] = key
            keys[key] = {"tag": tag, "name": label, "minimum": key[1], "default": key[2], "maximum": key[3]}
    return keys


def tag_of(keys: dict, g: dict, axis: str):
    for a in varc.axes_of(g):
        if a["name"] == axis:
            return keys[(a["name"], float(a["minimum"]), float(a["default"]), float(a["maximum"]))]
    return None


def candidates(project: dict) -> list:
    first = project["masters"][0]["glyphs"]
    sparse = {n for s in project.get("sparse") or [] for n in s["glyphs"]}
    out = []
    for name in project["glyphOrder"]:
        g = first[name]
        if name in sparse or g.get("export") is False or g.get("contours") or g.get("skins") or not g.get("components"):
            continue
        if g.get("axes") or g.get("localMasters"):
            continue
        if not any(varc.is_variable(c, first) for c in g["components"]):
            continue
        if any(first.get(c["base"], {}).get("export") is False or c["base"] not in first for c in g["components"]):
            continue
        out.append(name)
    return out


def add_sources(ds, project: dict, keys: dict) -> list:
    for info in keys.values():
        ds.addAxis(AxisDescriptor(name=info["name"], tag=info["tag"], minimum=info["minimum"], default=info["default"], maximum=info["maximum"], hidden=True))
    defaults = {info["name"]: info["default"] for info in keys.values()}
    mains = [s for s in ds.sources if not s.layerName]
    for s in ds.sources:
        s.location = {**defaults, **dict(s.location)}
    names = [m["name"] for m in project["masters"]]
    groups: dict = {}
    for source in mains:
        if source.name not in names:
            continue
        mi = names.index(source.name)
        master = project["masters"][mi]
        for gname in project["glyphOrder"]:
            g = master["glyphs"][gname]
            for lm in g.get("localMasters") or []:
                loc = dict(source.location)
                for axis, value in (lm.get("location") or {}).items():
                    info = tag_of(keys, g, axis)
                    if info:
                        loc[info["name"]] = float(value)
                groups.setdefault((mi, tuple(sorted(loc.items()))), (source, loc, []))[2].append((gname, lm))
    added = []
    for n, ((mi, _), (source, loc, items)) in enumerate(sorted(groups.items(), key=lambda kv: (kv[0][0], kv[0][1]))):
        layer_name = "formmark.varc.%d" % (n + 1)
        layer = source.font.layers.newLayer(layer_name)
        master = project["masters"][mi]
        for gname, lm in items:
            data = dict(lm, skins=master["glyphs"][gname].get("skins"))
            with varc.using(project, dict(master["location"])):
                drawn = varc.flatten_glyph(data, master["glyphs"])
            g = layer.newGlyph(gname)
            g.width = drawn.get("width", 0)
            outline.draw_points(drawn, g.getPointPen())
            for a in drawn.get("anchors", []):
                g.anchors.append(Anchor(x=a["x"], y=a["y"], name=a.get("name") or None))
        ds.addSource(SourceDescriptor(filename=source.filename, path=source.path, font=source.font, layerName=layer_name, location=loc,
                                      familyName=source.familyName, name="formmark.varc.%d" % (n + 1)))
        added.append(layer_name)
    return added


def _normal_font(project: dict, loc: dict) -> dict:
    tri = interp.triples(project)
    return {a["tag"]: normalizeValue(float(loc.get(a["name"], tri[a["name"]][1])), tri[a["name"]], extrapolate=True) for a in project["axes"]}


def _transform_values(parts: dict, flags: int) -> list:
    out = []
    for key, attr in FIELDS:
        m = ot.VAR_TRANSFORM_MAPPING[attr]
        if flags & m.flag:
            out.append(fl2fi(float(parts[key]) / m.scale, m.fractionalBits))
    return out


def add_table(font, project: dict, keys: dict, names: list) -> list:
    if not names:
        return []
    tags = [a.axisTag for a in font["fvar"].axes]
    index = {t: i for i, t in enumerate(tags)}
    masters = project["masters"]
    locs = [{k: v for k, v in _normal_font(project, m["location"]).items() if v} for m in masters]
    model = VariationModel(locs, axisOrder=tags)
    builder = OnlineMultiVarStoreBuilder(tags)
    builder.setModel(model)
    tri = interp.triples(project)
    axis_lists: list = []
    glyphs = []
    done = []
    for name in sorted(names, key=font.getGlyphID):
        per = [m["glyphs"][name]["components"] for m in masters]
        comps = []
        for ki, c0 in enumerate(per[0]):
            first = masters[0]["glyphs"]
            base = first[c0["base"]]
            vc = ot.VarComponent()
            vc.glyphName = c0["base"]
            axes, values = [], []
            for k in sorted({k for comps_m in per for k in (comps_m[ki].get("location") or {})}):
                info = tag_of(keys, base, k)
                if info:
                    axes.append(index[info["tag"]])
                    values.append([normalizeValue(float((cm[ki].get("location") or {}).get(k, info["default"])), (info["minimum"], info["default"], info["maximum"])) for cm in per])
                    continue
                axis = next((a for a in project["axes"] if a["name"] == k), None)
                if axis is None:
                    continue
                axes.append(index[axis["tag"]])
                values.append([normalizeValue(interp.design(axis, float((cm[ki].get("location") or {}).get(k, axis["default"]))), tri[axis["name"]], extrapolate=True) for cm in per])
            if axes:
                key = tuple(axes)
                if key not in axis_lists:
                    axis_lists.append(key)
                vc.axisIndicesIndex = axis_lists.index(key)
                masters_v = [Vector([fl2fi(v[mi], 14) for v in values]) for mi in range(len(masters))]
                base_v, idx = builder.storeMasters(masters_v)
                vc.axisValues = tuple(float(v) / (1 << 14) for v in base_v)
                vc.axisValuesVarIndex = idx
            parts = [varc.parts_of(cm[ki]) for cm in per]
            flags = 0
            for key_, attr in FIELDS:
                m = ot.VAR_TRANSFORM_MAPPING[attr]
                if any(abs(float(p[key_]) - m.defaultValue) > 1e-9 for p in parts):
                    flags |= m.flag
            if flags & ot.VarComponentFlags.HAVE_SCALE_X:
                flags |= ot.VarComponentFlags.HAVE_SCALE_Y
            vc.flags = flags
            masters_t = [Vector(_transform_values(p, flags)) for p in parts]
            if masters_t[0]:
                base_t, tidx = builder.storeMasters(masters_t)
                vc.transformVarIndex = tidx
                i = 0
                for key_, attr in FIELDS:
                    m = ot.VAR_TRANSFORM_MAPPING[attr]
                    if flags & m.flag:
                        setattr(vc.transform, attr, float(base_t[i]) / (1 << m.fractionalBits) * m.scale)
                        i += 1
            comps.append(vc)
        glyphs.append(ot.VarCompositeGlyph(comps))
        done.append(name)
    table = ot.VARC()
    table.Version = 0x00010000
    cov = ot.Coverage()
    cov.glyphs = done
    table.Coverage = cov
    store = builder.finish()
    table.MultiVarStore = store if store.MultiVarData else None
    table.ConditionList = None
    if axis_lists:
        al = ot.AxisIndicesList()
        al.Item = [list(x) for x in axis_lists]
        table.AxisIndicesList = al
    else:
        table.AxisIndicesList = None
    vcg = ot.VarCompositeGlyphs()
    vcg.VarCompositeGlyph = glyphs
    table.VarCompositeGlyphs = vcg
    t = newTable("VARC")
    t.table = table
    font["VARC"] = t
    return done
