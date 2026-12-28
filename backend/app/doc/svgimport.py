import copy
import math
import re
import xml.etree.ElementTree as ET

from fontTools.pens.pointPen import SegmentToPointPen
from fontTools.pens.transformPen import TransformPen
from fontTools.svgLib.path import parse_path
from fontTools.svgLib.path.shapes import PathBuilder

from app.doc import outline, paths, svgstyle
from app.doc.model import ModelError

SVG_MAX = 2_000_000
IDENTITY = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
SHAPES = {"path", "rect", "circle", "ellipse", "line", "polyline", "polygon"}
SIZED = {"rect", "circle", "ellipse", "line"}
SKIP = {"metadata", "title", "desc", "defs", "clipPath", "mask", "style", "script", "symbol", "pattern", "linearGradient", "radialGradient", "filter", "marker", "foreignObject", "text"}
INHERITED = ("fill", "stroke", "stroke-width", "stroke-linecap", "stroke-linejoin", "display", "visibility", "opacity", "fill-opacity", "stroke-opacity", "fill-rule")
NUMBER = r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?"
CARRY_ON = re.compile(r"([Zz])(?=[\s,]*[AaCcHhLlQqSsTtVv])")
AXES = {"x": "x", "width": "x", "cx": "x", "rx": "x", "x1": "x", "x2": "x", "y": "y", "height": "y", "cy": "y", "ry": "y", "y1": "y", "y2": "y", "r": "r"}
UNITS = {"": 1, "px": 1, "pt": 4 / 3, "pc": 16, "in": 96, "cm": 96 / 2.54, "mm": 96 / 25.4, "em": 16, "rem": 16, "ex": 8}
WHITE = re.compile(r"white|#f{3,4}|#f{6}|#f{8}|rgba?\(\s*(?:255|100%)[\s,]+(?:255|100%)[\s,]+(?:255|100%)\s*(?:[,/].*)?\)")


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
    for k, v, _ in svgstyle.declarations(el.attrib.get("style")):
        if k in INHERITED:
            out[k] = v
    return {k: parent[k] if v == "inherit" else v for k, v in out.items() if v != "inherit" or k in parent}


def _length(text, default=1.0) -> float:
    found = re.match(NUMBER, str(text or "").strip())
    return float(found.group(0)) if found else default


def _seen(paint: str, opacity) -> bool:
    if paint in ("none", "transparent") or _length(opacity) == 0 or re.fullmatch(r"#(?:[0-9a-f]{3}0|[0-9a-f]{6}00)", paint):
        return False
    parts = re.split(r"[\s,/]+", paint.partition("(")[2].rstrip(") ")) if paint.startswith(("rgb", "hsl")) else []
    return len(parts) != 4 or _length(parts[3]) != 0


def _sizes(el, view) -> dict:
    out = dict(el.attrib)
    for k in [k for k in out if k in AXES]:
        text = out[k].strip().lower()
        if text == "auto":
            del out[k]
            continue
        m = re.fullmatch("(%s)([a-z]*|%%)" % NUMBER, text)
        units = dict(UNITS)
        if view:
            units["%"] = {"x": view[2], "y": view[3], "r": math.hypot(view[2], view[3]) / math.sqrt(2)}[AXES[k]] / 100
        if not m or m.group(2) not in units:
            raise ValueError("%s=%s" % (k, out[k]))
        out[k] = repr(float(m.group(1)) * units[m.group(2)])
    if _tag(el) == "rect" and (out.get("rx") or out.get("ry")):
        rx, ry = float(out.get("rx") or out["ry"]), float(out.get("ry") or out["rx"])
        out["rx"], out["ry"] = repr(min(rx, float(out["width"]) / 2)), repr(min(ry, float(out["height"]) / 2))
    return out


def _cancel(shapes: list) -> bool:
    if len(shapes) < 2:
        return False
    boxes = []
    for i, shape in enumerate(shapes):
        for c in shape:
            xs, ys = [p["x"] for p in c], [p["y"] for p in c]
            boxes.append((min(xs), min(ys), max(xs), max(ys), i, paths.signed_area(paths.flatten(c)) < 0))
    near: list = []
    for b in sorted(boxes):
        near = [a for a in near if b[0] < a[2]]
        if any(a[4] != b[4] and a[5] != b[5] and a[0] < b[2] and a[1] < b[3] and b[1] < a[3] for a in near):
            return True
        near.append(b)
    return False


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
    styled = svgstyle.inline(root)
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
    fills, strokes, dropped, paints = [], [], set() if styled else {"style"}, set()

    def walk(el, m, style, depth):
        if depth > 40:
            return
        tag = _tag(el)
        if tag in SKIP:
            if tag in ("clipPath", "mask", "text", "pattern", "filter", "linearGradient", "radialGradient"):
                dropped.add(tag)
            return
        st = _style(el, style)
        if st.get("display") == "none" or st.get("visibility") == "hidden" or _length(st.get("opacity")) == 0:
            return
        if el.attrib.get("mask", "none") != "none":
            dropped.add("mask")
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
        try:
            bare = ET.Element(el.tag, {k: v for k, v in (_sizes(el, view) if _tag(el) in SIZED else el.attrib).items() if k != "transform"})
            if not pb.add_path_from_element(bare) or not pb.paths:
                return
        except (KeyError, TypeError, ValueError):
            dropped.add("broken shape")
            return
        collect = outline.Collect()
        pen = TransformPen(SegmentToPointPen(collect), m)
        try:
            for d in pb.paths:
                parse_path(CARRY_ON.sub(r"\1m0 0", d), pen)
            if not all(math.isfinite(p["x"]) and math.isfinite(p["y"]) for c in collect.contours for p in c):
                raise ValueError(el.tag)
        except Exception:
            dropped.add("broken path")
            return
        contours = [c for c in collect.contours if len(c) > 1]
        if not contours:
            return
        fill = st.get("fill", "black").lower()
        stroke = st.get("stroke", "none").lower()
        scale = math.sqrt(abs(m[0] * m[3] - m[1] * m[2])) or 1.0
        if _seen(fill, st.get("fill-opacity")) and _tag(el) not in ("line", "polyline"):
            closed = [[{**c[0], "type": "line"}] + c[1:] if c[0].get("type") == "move" else c for c in contours if len(c) > 2]
            if closed:
                fills.append(paths.settle_winding(closed, True) if st.get("fill-rule") == "evenodd" else closed)
                paints.add(bool(WHITE.fullmatch(fill)))
        if _seen(stroke, st.get("stroke-opacity")) and _length(st.get("stroke-width")) > 0:
            paints.add(bool(WHITE.fullmatch(stroke)))
            strokes.append({"contours": contours, "width": _length(st.get("stroke-width"), 1.0) * scale,
                            "cap": {"round": "round", "square": "square"}.get(st.get("stroke-linecap", "butt"), "butt"),
                            "join": {"round": "round", "bevel": "bevel"}.get(st.get("stroke-linejoin", "miter"), "miter")})

    walk(root, IDENTITY, {"fill": "black"}, 0)
    if not any(fills) and not strokes:
        raise ModelError("The SVG has no shapes FormMark can read.")
    if len(paints) > 1:
        dropped.add("white shapes")
    if _cancel(fills):
        fills = [paths.settle_winding(shape) for shape in fills]
    return {"title": title, "view": view, "fills": [c for shape in fills for c in shape], "strokes": strokes, "dropped": sorted(dropped)}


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
