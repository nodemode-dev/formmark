import copy
import math
import re
import xml.etree.ElementTree as ET

from fontTools.pens.pointPen import SegmentToPointPen
from fontTools.pens.transformPen import TransformPen
from fontTools.svgLib.path import parse_path
from fontTools.svgLib.path.shapes import PathBuilder

from app.doc import outline, paths
from app.doc.model import ModelError

SVG_MAX = 2_000_000
IDENTITY = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
SHAPES = {"path", "rect", "circle", "ellipse", "line", "polyline", "polygon"}
SKIP = {"metadata", "title", "desc", "defs", "clipPath", "mask", "style", "script", "symbol", "pattern", "linearGradient", "radialGradient", "filter", "marker", "foreignObject", "text"}
INHERITED = ("fill", "stroke", "stroke-width", "stroke-linecap", "stroke-linejoin", "display", "visibility", "opacity", "fill-opacity", "stroke-opacity", "fill-rule")
NUMBER = r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?"


def _tag(el) -> str:
    return el.tag.split("}", 1)[1] if isinstance(el.tag, str) and "}" in el.tag else str(el.tag)


def mul(a, b):
    return (a[0] * b[0] + a[2] * b[1], a[1] * b[0] + a[3] * b[1], a[0] * b[2] + a[2] * b[3], a[1] * b[2] + a[3] * b[3],
            a[0] * b[4] + a[2] * b[5] + a[4], a[1] * b[4] + a[3] * b[5] + a[5])


def parse_transform(text: str):
    m = IDENTITY
    for name, args in re.findall(r"(matrix|translate|scale|rotate|skewX|skewY)\s*\(([^)]*)\)", text or ""):
        v = [float(x) for x in re.findall(NUMBER, args)]
        if name == "matrix" and len(v) == 6:
            t = tuple(v)
        elif name == "translate" and v:
            t = (1, 0, 0, 1, v[0], v[1] if len(v) > 1 else 0)
        elif name == "scale" and v:
            t = (v[0], 0, 0, v[1] if len(v) > 1 else v[0], 0, 0)
        elif name == "rotate" and v:
            a = math.radians(v[0])
            t = (math.cos(a), math.sin(a), -math.sin(a), math.cos(a), 0, 0)
            if len(v) == 3:
                t = mul(mul((1, 0, 0, 1, v[1], v[2]), t), (1, 0, 0, 1, -v[1], -v[2]))
        elif name == "skewX" and v:
            t = (1, 0, math.tan(math.radians(v[0])), 1, 0, 0)
        elif name == "skewY" and v:
            t = (1, math.tan(math.radians(v[0])), 0, 1, 0, 0)
        else:
            continue
        m = mul(m, t)
    return m


def _style(el, parent: dict) -> dict:
    out = dict(parent)
    out.pop("opacity", None)
    for k in INHERITED:
        if k in el.attrib:
            out[k] = el.attrib[k].strip()
    for part in (el.attrib.get("style") or "").split(";"):
        if ":" in part:
            k, v = part.split(":", 1)
            if k.strip() in INHERITED:
                out[k.strip()] = v.strip()
    return out


def _length(text, default=1.0) -> float:
    found = re.match(NUMBER, str(text or "").strip())
    return float(found.group(0)) if found else default


def parse(text: str) -> dict:
    if len(text) > SVG_MAX:
        raise ModelError("The SVG is larger than 2 MB.")
    if re.search(r"<!ENTITY|<!DOCTYPE[^>]*\[", text, re.I):
        raise ModelError("The SVG declares entities, which FormMark does not read.")
    try:
        root = ET.fromstring(text.encode("utf-8"))
    except ET.ParseError as exc:
        raise ModelError("The SVG could not be read: %s" % exc) from None
    if _tag(root) != "svg":
        raise ModelError("The file is not an SVG document.")
    ids = {el.attrib["id"]: el for el in root.iter() if "id" in el.attrib}
    title = ""
    for el in root.iter():
        if _tag(el) == "title" and (el.text or "").strip():
            title = el.text.strip()
            break
    view = outline.svg_view_box(text)
    if view is None:
        w, h = _length(root.attrib.get("width"), 0), _length(root.attrib.get("height"), 0)
        view = (0.0, 0.0, w, h) if w > 0 and h > 0 else None
    fills, strokes, dropped = [], [], set()

    def walk(el, m, style, depth):
        if depth > 40:
            return
        tag = _tag(el)
        if tag in SKIP:
            if tag in ("clipPath", "mask", "text", "pattern", "filter", "linearGradient", "radialGradient"):
                dropped.add(tag)
            return
        st = _style(el, style)
        if st.get("display") == "none" or st.get("visibility") == "hidden" or _length(el.attrib.get("opacity"), 1) == 0:
            return
        here = mul(m, parse_transform(el.attrib.get("transform", "")))
        if tag == "use":
            ref = el.attrib.get("{http://www.w3.org/1999/xlink}href") or el.attrib.get("href") or ""
            target = ids.get(ref.lstrip("#"))
            if target is not None and target is not el:
                shift = mul(here, (1, 0, 0, 1, _length(el.attrib.get("x"), 0), _length(el.attrib.get("y"), 0)))
                if _tag(target) == "symbol":
                    for child in target:
                        walk(child, shift, st, depth + 1)
                else:
                    walk(copy.deepcopy(target), shift, st, depth + 1)
            return
        if tag in SHAPES:
            draw(el, here, st)
            return
        for child in el:
            walk(child, here, st, depth + 1)

    def draw(el, m, st):
        pb = PathBuilder()
        bare = copy.copy(el)
        bare.attrib = {k: v for k, v in el.attrib.items() if k != "transform"}
        if not pb.add_path_from_element(bare) or not pb.paths:
            return
        collect = outline.Collect()
        pen = TransformPen(SegmentToPointPen(collect), m)
        try:
            for d in pb.paths:
                parse_path(d, pen)
        except Exception:
            dropped.add("broken path")
            return
        contours = [c for c in collect.contours if len(c) > 1]
        if not contours:
            return
        fill = st.get("fill", "black").lower()
        stroke = st.get("stroke", "none").lower()
        scale = math.sqrt(abs(m[0] * m[3] - m[1] * m[2])) or 1.0
        if fill != "none" and _tag(el) not in ("line", "polyline"):
            fills.extend([{**c[0], "type": "line"}] + c[1:] if c[0].get("type") == "move" else c for c in contours if len(c) > 2)
        if stroke != "none":
            strokes.append({"contours": contours, "width": _length(st.get("stroke-width"), 1.0) * scale,
                            "cap": {"round": "round", "square": "square"}.get(st.get("stroke-linecap", "butt"), "butt"),
                            "join": {"round": "round", "bevel": "bevel"}.get(st.get("stroke-linejoin", "miter"), "miter")})

    walk(root, IDENTITY, {"fill": "black"}, 0)
    if not fills and not strokes:
        raise ModelError("The SVG has no shapes FormMark can read.")
    return {"title": title, "view": view, "fills": fills, "strokes": strokes, "dropped": sorted(dropped)}


def _place(contours, k, dx, dy, top):
    return [[{**p, "x": outline._num(round((p["x"] - dx) * k, 2)), "y": outline._num(round(top - (p["y"] - dy) * k, 2))} for p in c] for c in contours]


def to_icon(art: dict, upm: float, cell: float, fit: bool, live: bool = True) -> dict:
    view = art["view"]
    pts = [p for c in art["fills"] for p in c] + [p for s in art["strokes"] for c in s["contours"] for p in c]
    if fit and view:
        k = upm / max(view[2], view[3])
        dx, dy = view[0] - (max(view[2], view[3]) - view[2]) / 2, view[1] - (max(view[2], view[3]) - view[3]) / 2
    elif fit:
        x0, y0 = min(p["x"] for p in pts), min(p["y"] for p in pts)
        size = max(max(p["x"] for p in pts) - x0, max(p["y"] for p in pts) - y0) or 1
        k, dx, dy = upm / size, x0, y0
    else:
        k, dx, dy = 1.0, (view[0] if view else 0), (view[1] if view else 0)
    fills = [outline.reversed_direction(c) for c in _place(art["fills"], k, dx, dy, upm)]
    strokes = [{**s, "contours": _place(s["contours"], k, dx, dy, upm), "width": s["width"] * k} for s in art["strokes"]]
    widths = {round(s["width"], 2) for s in strokes}
    shape = {(s["cap"], s["join"]) for s in strokes}
    if live and strokes and not fills and len(widths) == 1 and len(shape) == 1:
        cap, join = shape.pop()
        source = [c for s in strokes for c in s["contours"]]
        return {"stroke": {"source": source, "width": round(strokes[0]["width"] / cell, 3), "cap": cap, "join": join}, "contours": None}
    made = list(fills)
    for s in strokes:
        made += paths.stroke(s["contours"], s["width"], s["cap"], s["join"], 4.0)
    if strokes and fills:
        made = paths.remove_overlap(made)
    return {"stroke": None, "contours": made}
