import math

from fontTools.misc.transform import DecomposedTransform, Transform

from app.doc import outline

FLIPS = {"": (1, 1), "horizontal": (-1, 1), "vertical": (1, -1)}
PIVOTS = ("centre", "bottom", "baseline", "origin")


def _r2(v: float):
    return outline._num(math.floor(v * 100 + 0.5) / 100)


def box_of(points: list):
    if not points:
        return None
    xs, ys = [p["x"] for p in points], [p["y"] for p in points]
    return min(xs), min(ys), max(xs), max(ys)


def matrix(box, flip: str = "", scale_x: float = 100, scale_y: float = 100, slant: float = 0, rotate: float = 0, origin: str = "centre") -> Transform:
    fx, fy = FLIPS[flip]
    px = 0.0 if origin == "origin" else (box[0] + box[2]) / 2
    py = {"centre": (box[1] + box[3]) / 2, "bottom": box[1]}.get(origin, 0.0)
    return (Transform().translate(px, py).rotate(math.radians(rotate)).skew(math.radians(slant), 0)
            .scale(fx * scale_x / 100, fy * scale_y / 100).translate(-px, -py))


def mirrors(m) -> bool:
    return m[0] * m[3] - m[1] * m[2] < 0


def closed(contour: list) -> bool:
    return bool(contour) and contour[0].get("type") != "move"


def turned(contour: list) -> list:
    n = len(contour)
    first = next((i for i, p in enumerate(contour) if p.get("type")), 0)
    out = []
    for k in range(n):
        i = (first - k) % n
        point = dict(contour[i])
        if point.get("type"):
            j = (i + 1) % n
            while not contour[j].get("type"):
                j = (j + 1) % n
            point["type"] = contour[j]["type"]
        out.append(point)
    return out


def with_handles(contours: list, picks: set) -> set:
    out = set(picks)
    for c, i in picks:
        contour = contours[c]
        if not contour[i].get("type"):
            continue
        n = len(contour)
        for j in (i - 1, i + 1):
            if not closed(contour) and not 0 <= j < n:
                continue
            if not contour[j % n].get("type"):
                out.add((c, j % n))
    return out


def reshape(contours: list, picks: set, m) -> tuple[list, int]:
    moved = with_handles(contours, picks)
    out, reversed_count = [], 0
    for c, contour in enumerate(contours):
        fresh = []
        for i, p in enumerate(contour):
            q = dict(p)
            if (c, i) in moved:
                x, y = m.transformPoint((p["x"], p["y"]))
                q["x"], q["y"] = _r2(x), _r2(y)
            fresh.append(q)
        ends = [i for i, p in enumerate(contour) if p.get("type")] or list(range(len(contour)))
        if mirrors(m) and closed(contour) and all((c, i) in picks for i in ends):
            fresh = turned(fresh)
            reversed_count += 1
        out.append(fresh)
    return out, reversed_count


def _placed(parts: dict) -> Transform:
    return DecomposedTransform(translateX=parts["x"], translateY=parts["y"], rotation=parts["rotation"], scaleX=parts["scaleX"], scaleY=parts["scaleY"],
                               skewX=parts["skewX"], skewY=parts["skewY"], tCenterX=parts["centerX"], tCenterY=parts["centerY"]).toTransform()


def components(items: list, m) -> list:
    from app.doc import varc

    out = []
    for c in items:
        t = m.transform(tuple(c.get("transform") or outline.IDENTITY))
        fresh = {**c, "transform": [outline._num(v) for v in t]}
        if c.get("parts"):
            fresh["parts"] = varc.clean_parts(varc.parts_of({"transform": m.transform(_placed(varc.parts_of(c)))}))
            fresh["transform"] = varc.matrix(fresh["parts"])
        out.append(fresh)
    return out


def anchors(items: list, m) -> list:
    out = []
    for a in items:
        x, y = m.transformPoint((a["x"], a["y"]))
        out.append({**a, "x": _r2(x), "y": _r2(y)})
    return out
