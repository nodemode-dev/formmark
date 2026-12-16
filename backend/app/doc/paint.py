import copy
import math

from fontTools.ttLib.tables import otTables as ot

from app.doc.model import ModelError

TYPES = ("solid", "linear", "radial", "sweep")
EXTENDS = ("pad", "repeat", "reflect")
COMPOSITES = tuple(m.name.lower() for m in ot.CompositeMode)
STOPS_MAX = 32
COORD = 32767


def _num(v, low: float, high: float, what: str) -> float:
    try:
        x = float(v)
    except (TypeError, ValueError):
        raise ModelError("%s is a number." % what) from None
    if not math.isfinite(x) or not low <= x <= high:
        raise ModelError("%s is between %g and %g." % (what, low, high))
    return x


def _int(v, low: int, high: int, what: str) -> int:
    return int(round(_num(v, low, high, what)))


def _point(v, what: str) -> list:
    if not isinstance(v, (list, tuple)) or len(v) != 2:
        raise ModelError("%s is a point [x, y] in font units." % what)
    return [_int(v[0], -COORD, COORD, what), _int(v[1], -COORD, COORD, what)]


def _short(x: float):
    r = round(x, 4)
    return int(r) if r == int(r) else r


def clean(paint, colours: int) -> dict | None:
    if paint in (None, "", {}):
        return None
    if not isinstance(paint, dict):
        raise ModelError("A paint is an object with a type: solid, linear, radial or sweep.")
    kind = paint.get("type")
    if kind not in TYPES:
        raise ModelError("A paint's type is solid, linear, radial or sweep.")
    out: dict = {"type": kind}
    top = max(0, colours - 1)
    if kind == "solid":
        out["palette"] = _int(paint.get("palette", 0), 0, top, "palette")
        out["alpha"] = _short(_num(paint.get("alpha", 1), 0, 1, "alpha"))
    else:
        stops = paint.get("stops")
        if not isinstance(stops, list) or not 2 <= len(stops) <= STOPS_MAX:
            raise ModelError("A gradient has 2 to %d stops." % STOPS_MAX)
        clean_stops = []
        for s in stops:
            if not isinstance(s, dict):
                raise ModelError("A stop is {offset, palette, alpha}.")
            clean_stops.append({"offset": _short(_num(s.get("offset", 0), 0, 1, "A stop's offset")),
                                "palette": _int(s.get("palette", 0), 0, top, "A stop's palette"),
                                "alpha": _short(_num(s.get("alpha", 1), 0, 1, "A stop's alpha"))})
        out["stops"] = sorted(clean_stops, key=lambda s: s["offset"])
        extend = paint.get("extend", "pad")
        if extend not in EXTENDS:
            raise ModelError("extend is pad, repeat or reflect.")
        out["extend"] = extend
        if kind == "linear":
            out["start"] = _point(paint.get("start"), "start")
            out["end"] = _point(paint.get("end"), "end")
            if out["start"] == out["end"]:
                raise ModelError("A linear gradient's start and end are different points.")
        elif kind == "radial":
            out["start"] = _point(paint.get("start"), "start")
            out["startRadius"] = _int(paint.get("startRadius", 0), 0, 65535, "startRadius")
            out["end"] = _point(paint.get("end", paint.get("start")), "end")
            out["endRadius"] = _int(paint.get("endRadius", 0), 0, 65535, "endRadius")
            if out["startRadius"] == out["endRadius"] == 0:
                raise ModelError("A radial gradient needs a radius above 0.")
        else:
            out["centre"] = _point(paint.get("centre"), "centre")
            out["startAngle"] = _short(_num(paint.get("startAngle", 0), -360, 360, "startAngle"))
            out["endAngle"] = _short(_num(paint.get("endAngle", 360), -360, 360, "endAngle"))
    tr = paint.get("transform")
    if tr not in (None, [], [1, 0, 0, 1, 0, 0]):
        if not isinstance(tr, (list, tuple)) or len(tr) != 6:
            raise ModelError("transform is [xx, yx, xy, yy, dx, dy].")
        out["transform"] = [_short(_num(v, -COORD, COORD, "transform")) for v in tr]
    mode = paint.get("composite", "src_over")
    if mode not in COMPOSITES:
        raise ModelError("composite is one of %s." % ", ".join(COMPOSITES))
    if mode != "src_over":
        out["composite"] = mode
    return out


def shape(paint: dict | None) -> tuple:
    if not paint:
        return ("none",)
    return (paint["type"], len(paint.get("stops", [])), paint.get("extend"), paint.get("composite"), "transform" in paint)


def _flat_one(paint: dict | None) -> bool:
    return not paint or (paint["type"] == "solid" and paint["alpha"] == 1 and "transform" not in paint and "composite" not in paint)


def flat(project: dict, base: str) -> bool:
    for m in project["masters"]:
        g = m["glyphs"].get(base) or {}
        for lay in (g.get("icon") or {}).get("layers") or []:
            if not _flat_one(lay.get("paint")):
                return False
    return True


def fallback(layer: dict) -> int:
    p = layer.get("paint")
    if p and p["type"] == "solid":
        return p["palette"]
    if p and p.get("stops"):
        return p["stops"][0]["palette"]
    return int(layer.get("palette", 0))


def indices(layer: dict) -> list:
    p = layer.get("paint") or {}
    return [int(layer.get("palette", 0))] + ([p["palette"]] if p.get("type") == "solid" else []) + [s["palette"] for s in p.get("stops", [])]


def _line(paint: dict) -> dict:
    return {"Extend": paint["extend"], "ColorStop": [{"StopOffset": s["offset"], "PaletteIndex": s["palette"], "Alpha": s["alpha"]} for s in paint["stops"]]}


def fill(paint: dict | None, palette: int) -> dict:
    if not paint:
        return {"Format": ot.PaintFormat.PaintSolid, "PaletteIndex": palette, "Alpha": 1.0}
    kind = paint["type"]
    if kind == "solid":
        inner = {"Format": ot.PaintFormat.PaintSolid, "PaletteIndex": paint["palette"], "Alpha": paint["alpha"]}
    elif kind == "linear":
        (x0, y0), (x1, y1) = paint["start"], paint["end"]
        inner = {"Format": ot.PaintFormat.PaintLinearGradient, "ColorLine": _line(paint), "x0": x0, "y0": y0, "x1": x1, "y1": y1,
                 "x2": x0 - (y1 - y0), "y2": y0 + (x1 - x0)}
    elif kind == "radial":
        inner = {"Format": ot.PaintFormat.PaintRadialGradient, "ColorLine": _line(paint), "x0": paint["start"][0], "y0": paint["start"][1],
                 "r0": paint["startRadius"], "x1": paint["end"][0], "y1": paint["end"][1], "r1": paint["endRadius"]}
    else:
        inner = {"Format": ot.PaintFormat.PaintSweepGradient, "ColorLine": _line(paint), "centerX": paint["centre"][0], "centerY": paint["centre"][1],
                 "startAngle": paint["startAngle"], "endAngle": paint["endAngle"]}
    if "transform" in paint:
        xx, yx, xy, yy, dx, dy = paint["transform"]
        inner = {"Format": ot.PaintFormat.PaintTransform, "Paint": inner, "Transform": {"xx": xx, "yx": yx, "xy": xy, "yy": yy, "dx": dx, "dy": dy}}
    return inner


def glyph_paint(layers: list) -> dict:
    parts = [({"Format": ot.PaintFormat.PaintGlyph, "Glyph": lay["glyph"], "Paint": fill(lay.get("paint"), int(lay.get("palette", 0)))},
              (lay.get("paint") or {}).get("composite", "src_over")) for lay in layers]
    if all(mode == "src_over" for _, mode in parts[1:]):
        return {"Format": ot.PaintFormat.PaintColrLayers, "Layers": [p for p, _ in parts]}
    acc = parts[0][0]
    for p, mode in parts[1:]:
        acc = {"Format": ot.PaintFormat.PaintComposite, "SourcePaint": p, "CompositeMode": mode, "BackdropPaint": acc}
    return acc


def colour_glyphs(project: dict, master_index: int, version: int, order: set) -> dict:
    glyphs = project["masters"][master_index]["glyphs"]
    out = {}
    for base in project["glyphOrder"]:
        if base not in order:
            continue
        layers = [lay for lay in (glyphs[base].get("icon") or {}).get("layers") or [] if lay.get("glyph") in order]
        if not layers:
            continue
        if version == 0 or flat(project, base):
            out[base] = [(lay["glyph"], fallback(lay)) for lay in layers]
        else:
            out[base] = glyph_paint(layers)
    return out


def _mix(values: list, scalars: list):
    return sum(s * v for s, v in zip(scalars, values))


def _blend(ref, others: list, scalars: list):
    if isinstance(ref, bool) or isinstance(ref, str) or ref is None:
        return copy.deepcopy(ref)
    if isinstance(ref, (int, float)):
        return _short(_mix([ref] + others, scalars))
    if isinstance(ref, list):
        return [_blend(r, [o[i] for o in others], scalars) for i, r in enumerate(ref)]
    if isinstance(ref, dict):
        return {k: (_blend(v, [o[k] for o in others], scalars) if k not in ("type", "extend", "composite", "palette") else copy.deepcopy(v)) for k, v in ref.items()}
    return copy.deepcopy(ref)


def blend_layers(ref_layers: list, source_layers: list, scalars: list) -> list:
    out = copy.deepcopy(ref_layers)
    for k, lay in enumerate(out):
        paints = []
        for layers in source_layers:
            match = next((x for x in layers if x.get("glyph") == lay.get("glyph")), None)
            paints.append((match or {}).get("paint"))
        if not paints or not paints[0] or any(shape(p) != shape(paints[0]) for p in paints):
            continue
        blended = _blend(paints[0], paints[1:], scalars)
        for key in ("start", "end", "centre"):
            if key in blended:
                blended[key] = [round(v) for v in blended[key]]
        for key in ("startRadius", "endRadius"):
            if key in blended:
                blended[key] = round(blended[key])
        out[k]["paint"] = blended
    return out
