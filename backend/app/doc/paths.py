import math

from fontTools.pens.pointPen import PointToSegmentPen, SegmentToPointPen

from app.core import config
from app.doc import outline
from app.doc.model import ModelError

try:
    import pathops
except ImportError:
    pathops = None

OPS = {"union": "UNION", "subtract": "DIFFERENCE", "intersect": "INTERSECTION", "exclude": "XOR"}
CAPS = {"butt": "BUTT_CAP", "round": "ROUND_CAP", "square": "SQUARE_CAP"}
JOINS = {"miter": "MITER_JOIN", "round": "ROUND_JOIN", "bevel": "BEVEL_JOIN"}
EPS = 1e-6
FINE = 100
SMOOTH_FILLET = 1.35


def available() -> bool:
    return pathops is not None


def _need(what: str) -> None:
    if pathops is None:
        raise ModelError(config.not_on_android(what, "Draw the shape with the pen and shape tools, or do this step in FormMark on a computer.")
                         if config.on_android() else "%s needs skia-pathops, which is missing from this install; run ./formmark install." % what)


def to_skia(contours: list[list[dict]]):
    path = pathops.Path()
    pen = PointToSegmentPen(path.getPen())
    for c in contours:
        pen.beginPath()
        for p in c:
            pen.addPoint((p["x"], p["y"]), segmentType=p.get("type"), smooth=bool(p.get("smooth")))
        pen.endPath()
    return path


def from_skia(path) -> list[list[dict]]:
    collect = outline.Collect()
    path.draw(SegmentToPointPen(collect))
    return [[{**p, "x": outline._num(round(p["x"], 2)), "y": outline._num(round(p["y"], 2))} for p in c] for c in collect.contours]


def _closed(contours):
    return [c for c in contours if c and c[0].get("type") != "move"]


def remove_overlap(contours):
    if not contours:
        return []
    _need("Removing overlaps")
    try:
        return mark_smooth(from_skia(pathops.simplify(to_skia(contours), fix_winding=True, keep_starting_points=True, clockwise=False)))
    except pathops.PathOpsError as exc:
        raise ModelError("The outline could not be cleaned: %s" % exc) from None


def _places(path) -> set:
    return {(round(x, 2), round(y, 2)) for x, y in path.points}


def _spelled_out(path, corners: set) -> list:
    collect = outline.Collect()
    pen = SegmentToPointPen(collect)
    for verb, pts in path:
        if verb == pathops.PathVerb.MOVE:
            pen.moveTo(pts[0])
        elif verb == pathops.PathVerb.LINE:
            pen.lineTo(pts[0])
        elif verb == pathops.PathVerb.QUAD:
            pen.qCurveTo(*pts)
        elif verb == pathops.PathVerb.CUBIC:
            pen.curveTo(*pts)
    pen.closePath()
    c = _round(collect.contours[0]) if collect.contours else []
    out = []
    for i, p in enumerate(c):
        a, b = c[i - 1], c[(i + 1) % len(c)]
        implied = (p.get("type") == "qcurve" and not a.get("type") and not b.get("type") and (p["x"], p["y"]) not in corners
                   and abs(a["x"] + b["x"] - 2 * p["x"]) < 0.02 and abs(a["y"] + b["y"] - 2 * p["y"]) < 0.02)
        if not implied:
            out.append(p)
    return out


def merge_overlaps(contours):
    _need("Removing overlaps")
    own = [(c, p, _places(p)) for c, p in ((c, to_skia([c])) for c in _closed(contours))]
    corners = {(round(p["x"], 2), round(p["y"], 2)) for c in contours for p in c if p.get("type")}
    try:
        merged = pathops.simplify(to_skia(contours), fix_winding=True, keep_starting_points=True, clockwise=False)
    except pathops.PathOpsError as exc:
        raise ModelError("The outline could not be cleaned: %s" % exc) from None
    out = []
    for part in merged.contours:
        places = _places(part)
        for c, p, had in own:
            if places <= had and abs(p.area - part.area) < 0.5:
                out.append(c if p.clockwise == part.clockwise else reverse(c))
                break
        else:
            out.append(_spelled_out(part, corners))
    return [c for c in out if c]


def boolean(a, b, op: str):
    if op not in OPS:
        raise ModelError("The operation is union, subtract, intersect or exclude.")
    _need("Combining paths (union, subtract, intersect, exclude)")
    try:
        return mark_smooth(from_skia(pathops.op(to_skia(_closed(a)), to_skia(_closed(b)), getattr(pathops.PathOp, OPS[op]), fix_winding=True, keep_starting_points=True, clockwise=False)))
    except pathops.PathOpsError as exc:
        raise ModelError("The operation failed: %s" % exc) from None


def flatten(c, steps=12):
    out = []
    n = len(c)
    if not n:
        return out
    on = [i for i, p in enumerate(c) if p.get("type")]
    if not on:
        return [(p["x"], p["y"]) for p in c]
    start = on[0]
    order = c[start + 1:] + c[:start + 1] if c[0].get("type") != "move" else c[1:]
    cur = c[start] if c[0].get("type") != "move" else c[0]
    out.append((cur["x"], cur["y"]))
    offs = []
    for p in order:
        if not p.get("type"):
            offs.append(p)
            continue
        if p["type"] == "curve" and len(offs) == 2:
            for k in range(1, steps + 1):
                t = k / steps
                u = 1 - t
                out.append((u ** 3 * cur["x"] + 3 * u * u * t * offs[0]["x"] + 3 * u * t * t * offs[1]["x"] + t ** 3 * p["x"],
                            u ** 3 * cur["y"] + 3 * u * u * t * offs[0]["y"] + 3 * u * t * t * offs[1]["y"] + t ** 3 * p["y"]))
        else:
            for o in offs:
                out.append((o["x"], o["y"]))
            out.append((p["x"], p["y"]))
        offs = []
        cur = p
    return out


def signed_area(poly):
    a = 0.0
    for i in range(len(poly)):
        x0, y0 = poly[i]
        x1, y1 = poly[(i + 1) % len(poly)]
        a += x0 * y1 - x1 * y0
    return a / 2


def inside(pt, poly):
    x, y = pt
    hit = False
    for i in range(len(poly)):
        x0, y0 = poly[i]
        x1, y1 = poly[(i + 1) % len(poly)]
        if (y0 > y) != (y1 > y) and x < (x1 - x0) * (y - y0) / (y1 - y0 + 1e-300) + x0:
            hit = not hit
    return hit


def reverse(c):
    from fontTools.pens.reverseContourPen import ReverseContourPen

    collect = outline.Collect()
    pen = PointToSegmentPen(ReverseContourPen(SegmentToPointPen(collect)))
    pen.beginPath()
    for p in c:
        pen.addPoint((p["x"], p["y"]), segmentType=p.get("type"), smooth=bool(p.get("smooth")))
    pen.endPath()
    return collect.contours[0] if collect.contours else c


def _wholly_inside(poly, other):
    probes = poly + [((a[0] + b[0]) / 2, (a[1] + b[1]) / 2) for a, b in zip(poly, poly[1:] + poly[:1])]
    return inside(poly[0], other) and sum(1 for p in probes if inside(p, other)) >= 0.95 * len(probes)


def correct_direction(contours):
    polys = [flatten(c) for c in contours]
    out = []
    changed = 0
    for i, c in enumerate(contours):
        if not c or c[0].get("type") == "move" or len(polys[i]) < 3:
            out.append(c)
            continue
        depth = sum(1 for j, q in enumerate(polys) if j != i and len(q) > 2 and contours[j][0].get("type") != "move"
                    and abs(signed_area(q)) > abs(signed_area(polys[i])) and _wholly_inside(polys[i], q))
        want_ccw = depth % 2 == 0
        is_ccw = signed_area(polys[i]) > 0
        if want_ccw != is_ccw:
            out.append(reverse(c))
            changed += 1
        else:
            out.append(c)
    return out, changed


def _scaled(contours, k):
    return [[{**p, "x": outline._num(p["x"] * k), "y": outline._num(p["y"] * k)} for p in c] for c in contours]


def settle_winding(contours, even_odd=False):
    turned = correct_direction(contours)[0]
    if pathops is None:
        if even_odd:
            return turned
        return [reverse(c) for c in contours] if sum(signed_area(flatten(c)) for c in contours) < 0 else contours
    path = to_skia(_scaled(contours, FINE))
    if even_odd:
        path.fillType = pathops.FillType.EVEN_ODD
    try:
        want = pathops.simplify(path, fix_winding=True, keep_starting_points=True, clockwise=False)
        for same in (contours, turned) if even_odd else (turned,):
            if abs(pathops.simplify(to_skia(_scaled(same, FINE)), fix_winding=True, clockwise=False).area - want.area) <= 1e-5 * abs(want.area):
                return same
    except pathops.PathOpsError:
        return turned
    return _scaled(mark_smooth(from_skia(want)), 1 / FINE)


def _cubic_roots(a, b, c):
    roots = []
    if abs(a) < EPS:
        if abs(b) > EPS:
            roots.append(-c / b)
        return roots
    d = b * b - 4 * a * c
    if d < 0:
        return roots
    s = math.sqrt(d)
    roots += [(-b + s) / (2 * a), (-b - s) / (2 * a)]
    return roots


def _split(p0, p1, p2, p3, t):
    lerp = lambda a, b: (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
    a, b, c = lerp(p0, p1), lerp(p1, p2), lerp(p2, p3)
    d, e = lerp(a, b), lerp(b, c)
    m = lerp(d, e)
    return (p0, a, d, m), (m, e, c, p3)


def _segments(c):
    on = [i for i, p in enumerate(c) if p.get("type")]
    closed = c[0].get("type") != "move"
    segs = []
    if not on:
        return segs, closed
    order = on if not closed else on[1:] + on[:1]
    prev = on[0] if closed else 0
    for idx in order if closed else on[1:]:
        offs = []
        j = (prev + 1) % len(c)
        while j != idx:
            offs.append(c[j])
            j = (j + 1) % len(c)
        segs.append((c[prev], offs, c[idx]))
        prev = idx
    return segs, closed


def _rebuild(start, segs, closed):
    out = [] if closed else [dict(start, type="move")]
    for (s, offs, e) in segs:
        out += [{"x": o["x"], "y": o["y"]} for o in offs]
        out.append(dict(e))
    return out


def add_extremes(contours):
    result = []
    added = 0
    for c in contours:
        if not c:
            continue
        segs, closed = _segments(c)
        new = []
        for (s, offs, e) in segs:
            if e.get("type") != "curve" or len(offs) != 2:
                new.append((s, offs, e))
                continue
            p = [(s["x"], s["y"]), (offs[0]["x"], offs[0]["y"]), (offs[1]["x"], offs[1]["y"]), (e["x"], e["y"])]
            ts = []
            for k in (0, 1):
                a = -p[0][k] + 3 * p[1][k] - 3 * p[2][k] + p[3][k]
                b = 2 * (p[0][k] - 2 * p[1][k] + p[2][k])
                cc = p[1][k] - p[0][k]
                ts += [t for t in _cubic_roots(a, b, cc) if 0.02 < t < 0.98]
            ts = sorted(set(round(t, 6) for t in ts))
            if not ts:
                new.append((s, offs, e))
                continue
            rest, last = p, 0.0
            pieces = []
            for t in ts:
                local = (t - last) / (1 - last)
                left, rest = _split(*rest, local)
                pieces.append(left)
                last = t
            pieces.append(rest)
            prev = s
            for k, (a0, a1, a2, a3) in enumerate(pieces):
                end = dict(e) if k == len(pieces) - 1 else {"x": a3[0], "y": a3[1], "type": "curve", "smooth": True}
                new.append((prev, [{"x": a1[0], "y": a1[1]}, {"x": a2[0], "y": a2[1]}], end))
                prev = end
                added += 0 if k == len(pieces) - 1 else 1
        start = segs[-1][2] if closed and segs else c[0]
        result.append(_round(_rebuild(start, new, closed)) if segs else c)
    return result, added


def _round(c):
    return [{**p, "x": outline._num(round(p["x"], 2)), "y": outline._num(round(p["y"], 2))} for p in c]


def remove_redundant(contours, tolerance=0.5):
    out = []
    removed = 0
    for c in contours:
        pts = [dict(p) for p in c]
        changed = True
        while changed and len(pts) > 3:
            changed = False
            for i in range(len(pts)):
                p = pts[i]
                prev, nxt = pts[i - 1], pts[(i + 1) % len(pts)]
                if not p.get("type") or p.get("type") == "move":
                    continue
                if math.hypot(p["x"] - prev["x"], p["y"] - prev["y"]) < tolerance and prev.get("type") and p["type"] == "line":
                    del pts[i]; removed += 1; changed = True; break
                if p["type"] == "line" and prev.get("type") and nxt.get("type") == "line":
                    cross = (p["x"] - prev["x"]) * (nxt["y"] - p["y"]) - (p["y"] - prev["y"]) * (nxt["x"] - p["x"])
                    length = math.hypot(nxt["x"] - prev["x"], nxt["y"] - prev["y"]) or 1
                    if abs(cross) / length < tolerance and (p["x"] - prev["x"]) * (nxt["x"] - p["x"]) + (p["y"] - prev["y"]) * (nxt["y"] - p["y"]) >= 0:
                        del pts[i]; removed += 1; changed = True; break
        out.append(pts)
    return out, removed


def _bez(p, t):
    u = 1 - t
    return (u ** 3 * p[0][0] + 3 * u * u * t * p[1][0] + 3 * u * t * t * p[2][0] + t ** 3 * p[3][0],
            u ** 3 * p[0][1] + 3 * u * u * t * p[1][1] + 3 * u * t * t * p[2][1] + t ** 3 * p[3][1])


def _fit(samples, p0, p3, t0, t1):
    n = len(samples)
    ts = [i / (n - 1) for i in range(n)]
    c = [[0.0, 0.0], [0.0, 0.0]]
    x = [0.0, 0.0]
    for t, s in zip(ts, samples):
        u = 1 - t
        b0, b1, b2, b3 = u ** 3, 3 * u * u * t, 3 * u * t * t, t ** 3
        a1 = (t0[0] * b1, t0[1] * b1)
        a2 = (t1[0] * b2, t1[1] * b2)
        c[0][0] += a1[0] * a1[0] + a1[1] * a1[1]
        c[0][1] += a1[0] * a2[0] + a1[1] * a2[1]
        c[1][1] += a2[0] * a2[0] + a2[1] * a2[1]
        tmp = (s[0] - (p0[0] * (b0 + b1) + p3[0] * (b2 + b3)), s[1] - (p0[1] * (b0 + b1) + p3[1] * (b2 + b3)))
        x[0] += a1[0] * tmp[0] + a1[1] * tmp[1]
        x[1] += a2[0] * tmp[0] + a2[1] * tmp[1]
    c[1][0] = c[0][1]
    det = c[0][0] * c[1][1] - c[0][1] * c[1][0]
    if abs(det) < 1e-12:
        d = math.dist(p0, p3) / 3
        return d, d
    return (x[0] * c[1][1] - x[1] * c[0][1]) / det, (c[0][0] * x[1] - c[1][0] * x[0]) / det


def _within(samples, cand, tolerance):
    limit = tolerance * tolerance
    n = len(samples) - 1
    for i, s in enumerate(samples):
        t = i / n
        q = _bez(cand, t)
        if (s[0] - q[0]) ** 2 + (s[1] - q[1]) ** 2 <= limit:
            continue
        near = min((s[0] - q[0]) ** 2 + (s[1] - q[1]) ** 2 for q in (_bez(cand, min(1, max(0, t + d / 200))) for d in range(-20, 21)))
        if near > limit:
            return False
    return True


def _merge(a, b, tolerance):
    if a[2].get("type") != "curve" or b[2].get("type") != "curve" or len(a[1]) != 2 or len(b[1]) != 2 or not b[0].get("smooth"):
        return None
    pa = [(a[0]["x"], a[0]["y"]), (a[1][0]["x"], a[1][0]["y"]), (a[1][1]["x"], a[1][1]["y"]), (a[2]["x"], a[2]["y"])]
    pb = [(b[0]["x"], b[0]["y"]), (b[1][0]["x"], b[1][0]["y"]), (b[1][1]["x"], b[1][1]["y"]), (b[2]["x"], b[2]["y"])]
    t0 = (pa[1][0] - pa[0][0], pa[1][1] - pa[0][1])
    t1 = (pb[2][0] - pb[3][0], pb[2][1] - pb[3][1])
    l0, l1 = math.hypot(*t0), math.hypot(*t1)
    if l0 < EPS or l1 < EPS:
        return None
    t0 = (t0[0] / l0, t0[1] / l0)
    t1 = (t1[0] / l1, t1[1] / l1)
    samples = [_bez(pa, k / 12) for k in range(13)] + [_bez(pb, k / 12) for k in range(1, 13)]
    al, be = _fit(samples, pa[0], pb[3], t0, t1)
    cand = [pa[0], (pa[0][0] + t0[0] * al, pa[0][1] + t0[1] * al), (pb[3][0] + t1[0] * be, pb[3][1] + t1[1] * be), pb[3]]
    if al <= 0 or be <= 0 or not _within(samples, cand, tolerance):
        return None
    return (a[0], [{"x": cand[1][0], "y": cand[1][1]}, {"x": cand[2][0], "y": cand[2][1]}], b[2])


def simplify(contours, tolerance=2.0):
    out = []
    merged = 0
    for c in contours:
        segs, closed = _segments(c)
        if len(segs) < 2:
            out.append(c)
            continue
        i = 0
        while len(segs) > (2 if closed else 1) and i < len(segs) - (0 if closed else 1):
            new = _merge(segs[i], segs[(i + 1) % len(segs)], tolerance)
            if new is None:
                i += 1
            elif closed and i == len(segs) - 1:
                segs = [new] + segs[1:-1]
                i = 0
                merged += 1
            else:
                segs = segs[:i] + [new] + segs[i + 2:]
                merged += 1
        start = segs[-1][2] if closed else c[0]
        out.append(_round(_rebuild(start, segs, closed)))
    return out, merged


def stroke(contours, width, cap="butt", join="miter", miter=4.0, dash=None):
    if width <= 0:
        raise ModelError("A stroke is wider than 0 units.")
    if cap not in CAPS or join not in JOINS:
        raise ModelError("Caps are butt, round or square; joins are miter, round or bevel.")
    _need("Turning strokes into outlines")
    path = to_skia(contours)
    try:
        path.stroke(width, getattr(pathops.LineCap, CAPS[cap]), getattr(pathops.LineJoin, JOINS[join]), miter, dash_array=dash or None)
        path.convertConicsToQuads()
        return mark_smooth(from_skia(pathops.simplify(path, fix_winding=True, keep_starting_points=False, clockwise=False)))
    except pathops.PathOpsError as exc:
        raise ModelError("The stroke failed: %s" % exc) from None


def offset(contours, distance, join="round"):
    closed = _closed(contours)
    if not distance:
        return closed
    band = stroke(closed, abs(distance) * 2, "butt", join, 4.0)
    return boolean(closed, band, "union" if distance > 0 else "subtract")


def mark_smooth(contours, degrees=3.0):
    out = []
    for c in contours:
        n = len(c)
        new = [dict(p) for p in c]
        for i, p in enumerate(new):
            if p.get("type") not in ("curve", "qcurve", "line"):
                continue
            a, b = c[(i - 1) % n], c[(i + 1) % n]
            if a.get("type") and b.get("type"):
                continue
            v1 = (p["x"] - a["x"], p["y"] - a["y"])
            v2 = (b["x"] - p["x"], b["y"] - p["y"])
            l1, l2 = math.hypot(*v1), math.hypot(*v2)
            if l1 < EPS or l2 < EPS:
                continue
            cos = (v1[0] * v2[0] + v1[1] * v2[1]) / (l1 * l2)
            if cos > math.cos(math.radians(degrees)):
                p["smooth"] = True
            else:
                p.pop("smooth", None)
        out.append(new)
    return out


def _dir(a, b):
    d = math.hypot(b[0] - a[0], b[1] - a[1])
    return ((b[0] - a[0]) / d, (b[1] - a[1]) / d) if d > EPS else None


def round_corners(contours, radius, picks=None, smooth=False):
    if radius <= 0:
        raise ModelError("A corner radius is more than 0 units.")
    out = []
    count = 0
    for ci, c in enumerate(contours):
        if not c or c[0].get("type") == "move":
            out.append(c)
            continue
        n = len(c)
        new = []
        for i, p in enumerate(c):
            want = picks is None or (ci, i) in picks
            prev, nxt = c[(i - 1) % n], c[(i + 1) % n]
            if not (want and p.get("type") == "line" and not p.get("smooth") and prev.get("type") and nxt.get("type") in ("line",)):
                new.append(dict(p))
                continue
            here = (p["x"], p["y"])
            d_in, d_out = _dir(here, (prev["x"], prev["y"])), _dir(here, (nxt["x"], nxt["y"]))
            if not d_in or not d_out:
                new.append(dict(p))
                continue
            angle = math.acos(max(-1, min(1, d_in[0] * d_out[0] + d_in[1] * d_out[1])))
            if angle < 0.05 or angle > math.pi - 0.05:
                new.append(dict(p))
                continue
            cut = min(radius / math.tan(angle / 2), math.dist(here, (prev["x"], prev["y"])) / 2, math.dist(here, (nxt["x"], nxt["y"])) / 2)
            a = (here[0] + d_in[0] * cut, here[1] + d_in[1] * cut)
            b = (here[0] + d_out[0] * cut, here[1] + d_out[1] * cut)
            h = (4 / 3) * math.tan((math.pi - angle) / 4) * cut * math.tan(angle / 2)
            if smooth:
                h = min(cut, h * SMOOTH_FILLET)
            new += [{"x": a[0], "y": a[1], "type": "line"}, {"x": a[0] - d_in[0] * h, "y": a[1] - d_in[1] * h},
                    {"x": b[0] - d_out[0] * h, "y": b[1] - d_out[1] * h}, {"x": b[0], "y": b[1], "type": "curve", "smooth": True}]
            new[-4]["smooth"] = True
            count += 1
        out.append(_round(new))
    return out, count


def ink_trap(contours, picks, depth, width):
    out = []
    count = 0
    for ci, c in enumerate(contours):
        n = len(c)
        new = []
        for i, p in enumerate(c):
            prev, nxt = c[(i - 1) % n], c[(i + 1) % n]
            if (ci, i) not in picks or not p.get("type") or not prev.get("type") or not nxt.get("type"):
                new.append(dict(p))
                continue
            here = (p["x"], p["y"])
            d_in, d_out = _dir(here, (prev["x"], prev["y"])), _dir(here, (nxt["x"], nxt["y"]))
            if not d_in or not d_out:
                new.append(dict(p))
                continue
            bis = _dir((0, 0), (-(d_in[0] + d_out[0]), -(d_in[1] + d_out[1])))
            if not bis:
                new.append(dict(p))
                continue
            w = min(width, math.dist(here, (prev["x"], prev["y"])) / 2, math.dist(here, (nxt["x"], nxt["y"])) / 2)
            new += [{"x": here[0] + d_in[0] * w, "y": here[1] + d_in[1] * w, "type": "line"},
                    {"x": here[0] + bis[0] * depth, "y": here[1] + bis[1] * depth, "type": "line"},
                    {"x": here[0] + d_out[0] * w, "y": here[1] + d_out[1] * w, "type": "line"}]
            count += 1
        out.append(_round(new))
    return out, count


def slant_matrix(angle, correct=False):
    a = math.radians(angle)
    if not correct:
        return (1, 0, math.tan(a), 1, 0, 0)
    f = a / 2
    tb = (math.tan(a) - math.sin(f)) * math.cos(f)
    r = (math.cos(f), -math.sin(f), math.sin(f), math.cos(f))
    def mul(m, n):
        return (m[0] * n[0] + m[2] * n[1], m[1] * n[0] + m[3] * n[1], m[0] * n[2] + m[2] * n[3], m[1] * n[2] + m[3] * n[3])
    m = mul((1, math.tan(f), 0, 1), r)
    m = mul((1, 0, tb, 1), m)
    m = mul((1 / math.cos(f), 0, 0, 1), m)
    return (m[0], m[1], m[2], m[3], 0, 0)


def transform(contours, m):
    return [[{**p, "x": outline._num(round(m[0] * p["x"] + m[2] * p["y"] + m[4], 2)), "y": outline._num(round(m[1] * p["x"] + m[3] * p["y"] + m[5], 2))} for p in c] for c in contours]


def _neighbour(c, i, step):
    n = len(c)
    j = (i + step) % n
    while j != i and not c[j].get("type") and abs(j - i) < n:
        j = (j + step) % n
    return c[j]


def corner(contours, shape, picks, mode="add", scale=1.0):
    if not shape:
        raise ModelError("The corner glyph has no contours.")
    if mode not in ("add", "cut"):
        raise ModelError("A corner component is added or cut.")
    closed = _closed(contours)
    placed = []
    for ci, c in enumerate(contours):
        if not c or c[0].get("type") == "move":
            continue
        for i, p in enumerate(c):
            if not p.get("type") or (picks is not None and (ci, i) not in picks):
                continue
            prev, nxt = _neighbour(c, i, -1), _neighbour(c, i, 1)
            out = _dir((p["x"], p["y"]), (nxt["x"], nxt["y"]))
            back = _dir((p["x"], p["y"]), (prev["x"], prev["y"]))
            if not out or not back or abs(out[0] * back[0] + out[1] * back[1]) > 0.996:
                continue
            ux, uy = out
            vx, vy = -uy, ux
            m = (ux * scale, uy * scale, vx * scale, vy * scale, p["x"], p["y"])
            placed += transform(shape, m)
    if not placed:
        raise ModelError("Pick corner points between two segments for the corner component.")
    return boolean(closed, placed, "union" if mode == "add" else "subtract") + [c for c in contours if c and c[0].get("type") == "move"], len(placed)


def _winding(pt, polys):
    x, y = pt
    w = 0
    for poly in polys:
        for i in range(len(poly)):
            x0, y0 = poly[i]
            x1, y1 = poly[(i + 1) % len(poly)]
            side = (x1 - x0) * (y - y0) - (x - x0) * (y1 - y0)
            if y0 <= y < y1 and side > 0:
                w += 1
            elif y1 <= y < y0 and side < 0:
                w -= 1
    return w


KNIFE_SLIT = 0.05


def knife(contours, a, b):
    closed = _closed(contours)
    rest = [c for c in contours if c and c[0].get("type") == "move"]
    dx, dy = b[0] - a[0], b[1] - a[1]
    length = math.hypot(dx, dy)
    if length < 1:
        raise ModelError("Drag the knife across the outline.")
    polys = [flatten(c) for c in closed]
    if _winding(a, polys) or _winding(b, polys):
        raise ModelError("Start and end the cut outside the filled shape.")
    ux, uy = dx / length, dy / length
    nx, ny = -uy * KNIFE_SLIT, ux * KNIFE_SLIT
    slit = [[{"x": a[0] + nx, "y": a[1] + ny, "type": "line"}, {"x": b[0] + nx, "y": b[1] + ny, "type": "line"},
             {"x": b[0] - nx, "y": b[1] - ny, "type": "line"}, {"x": a[0] - nx, "y": a[1] - ny, "type": "line"}]]
    cut = boolean(closed, slit, "subtract")
    out = []
    seam = 0
    for c in cut:
        row = []
        for p in c:
            t = (p["x"] - a[0]) * ux + (p["y"] - a[1]) * uy
            off = -(p["x"] - a[0]) * uy + (p["y"] - a[1]) * ux
            if p.get("type") and abs(off) <= KNIFE_SLIT * 1.5 and -0.01 <= t <= length + 0.01:
                p = {**p, "x": outline._num(round(a[0] + ux * t, 2)), "y": outline._num(round(a[1] + uy * t, 2)), "smooth": False}
                seam += 1
            row.append(p)
        out.append(row)
    if not seam:
        return contours, 0
    return rest + out, seam // 2
