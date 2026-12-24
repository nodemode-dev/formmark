import math

from app.doc import fitcurve, paths
from app.doc import handles as hd

STEPS = 40
JOIN_DEGREES = 35.0


def _nearest(contour: list, at: tuple):
    best = None
    for k, span in enumerate(hd.spans(contour)):
        p = hd.cubic(contour, span)
        if p is None:
            return None
        i = min(range(STEPS + 1), key=lambda s: math.dist(paths._bez(p, s / STEPS), at))
        lo, hi = max(0, i - 1) / STEPS, min(STEPS, i + 1) / STEPS
        for _ in range(20):
            a, b = lo + (hi - lo) / 3, hi - (hi - lo) / 3
            if math.dist(paths._bez(p, a), at) < math.dist(paths._bez(p, b), at):
                hi = b
            else:
                lo = a
        t = (lo + hi) / 2
        d = math.dist(paths._bez(p, t), at)
        if best is None or d < best[2]:
            best = (k, t, d)
    return best


def _pinned(contour: list, spots: list, reach: float) -> list:
    out = [dict(p) for p in contour]
    parts = hd.spans(out)
    cuts = []
    for mark, (k, t, _) in enumerate(spots):
        s, _, e = parts[k]
        p = hd.cubic(out, parts[k])
        here = paths._bez(p, t)
        near = next((i for i in (s, e) if math.dist(hd.xy(out[i]), here) <= reach / 2 and "mark" not in out[i]), None)
        if near is not None:
            out[near]["mark"] = mark
        else:
            cuts.append((k, t, mark))
    for k, t, mark in sorted(cuts, reverse=True):
        rest = [c for c in cuts if c[0] == k and c[1] > t]
        out = _marked(out, k, t / min((c[1] for c in rest), default=1.0), mark)
    return out


def _marked(contour: list, k: int, t: float, mark: int) -> list:
    p = paths._bez(hd.cubic(contour, hd.spans(contour)[k]), t)
    out = hd.split_at(contour, k, t)
    i = min((i for i, q in enumerate(out) if q.get("type") and "mark" not in q), key=lambda i: math.dist(hd.xy(out[i]), p))
    out[i]["mark"] = mark
    return out


def _away(arc: list, stroke: list) -> float:
    pts = []
    for span in hd.spans([{**arc[0], "type": "move"}, *arc[1:]]):
        p = hd.cubic(arc, span)
        if p:
            pts += [paths._bez(p, i / 12) for i in range(13)]
    thin = stroke[::max(1, len(stroke) // 80)] + [stroke[-1]]
    return sum(min(math.dist(q, s) for s in thin) for q in pts) / max(1, len(pts))


def _fitted(stroke: list, a: tuple, b: tuple, tolerance: float, corner: float) -> list:
    pts = [a, *[q for q in stroke[1:-1] if math.dist(q, a) > tolerance and math.dist(q, b) > tolerance], b]
    c = fitcurve.fit_polyline(pts, closed=False, tolerance=tolerance, corner_deg=corner, smooth=1, split_extremes=True, hand=True)
    c = fitcurve.finish([c], "cubic", True, tolerance)[0] if c else []
    if len(c) < 2:
        return [hd.point(*a, type="move"), hd.point(*b, type="line")]
    c[0].update(x=hd._r(a[0]), y=hd._r(a[1]))
    c[-1].update(x=hd._r(b[0]), y=hd._r(b[1]))
    return c


def _join(points: list, i: int, loop: bool) -> None:
    n = len(points)
    if not loop and i in (0, n - 1):
        return
    a, p, b = points[i - 1], points[i], points[(i + 1) % n]
    at = hd.xy(p)
    u, v = hd._dir(hd.xy(a), at), hd._dir(at, hd.xy(b))
    turn = math.degrees(abs(math.atan2(u[0] * v[1] - u[1] * v[0], u[0] * v[0] + u[1] * v[1])))
    if turn > JOIN_DEGREES or a.get("type") and b.get("type"):
        p["smooth"] = False
        return
    way = u if a.get("type") else v if b.get("type") else hd._dir((0.0, 0.0), (u[0] + v[0], u[1] + v[1]))
    if not a.get("type"):
        d = math.dist(hd.xy(a), at)
        a.update(x=hd._r(at[0] - way[0] * d), y=hd._r(at[1] - way[1] * d))
    if not b.get("type"):
        d = math.dist(at, hd.xy(b))
        b.update(x=hd._r(at[0] + way[0] * d), y=hd._r(at[1] + way[1] * d))
    p["smooth"] = True


def _closed_up(points: list) -> list:
    out = [dict(p) for p in points]
    for p in out:
        if p.get("type") == "move":
            p["type"] = "line"
    out = hd.typed(out, True)
    for i, p in enumerate(out):
        if "mark" in p:
            _join(out, i, True)
    for p in out:
        p.pop("mark", None)
    return out


def _opened(points: list) -> list:
    out = [dict(p) for p in points]
    for k, p in enumerate(out):
        if p.get("type"):
            p["type"] = "move" if k == 0 else "line"
    out = hd.typed(out, False)
    for i, p in enumerate(out):
        if "mark" in p:
            _join(out, i, False)
    for p in out:
        p.pop("mark", None)
    return out


def _restarted(points: list, contour: list) -> list:
    was = next((hd.xy(p) for p in contour if p.get("type")), None)
    i = next((i for i, p in enumerate(points) if p.get("type") and hd.xy(p) == was), 0)
    return points[i:] + points[:i]


def _between(contour: list, spots: list, stroke: list, reach: float, tolerance: float, corner: float):
    c = _pinned(contour, spots, reach)
    at = {p["mark"]: i for i, p in enumerate(c) if "mark" in p}
    if len(at) < 2:
        return None
    if hd.closed(contour):
        ring = c[at[0]:] + c[:at[0]]
        turn = next(i for i, p in enumerate(ring) if p.get("mark") == 1)
        ahead, behind = ring[:turn + 1], ring[turn:] + ring[:1]
        if _away(ahead, stroke) <= _away(behind, stroke):
            new = _fitted(stroke, hd.xy(ahead[0]), hd.xy(ahead[-1]), tolerance, corner)
            return _restarted(_closed_up(behind + new[1:-1]), contour)
        new = _fitted(stroke[::-1], hd.xy(ahead[-1]), hd.xy(ahead[0]), tolerance, corner)
        return _restarted(_closed_up(ahead + new[1:-1]), contour)
    first, last = sorted(at.values())
    line = stroke if at[0] < at[1] else stroke[::-1]
    new = _fitted(line, hd.xy(c[first]), hd.xy(c[last]), tolerance, corner)
    return _opened(c[:first + 1] + new[1:-1] + c[last:])


def _ends(contours: list, at: tuple, reach: float):
    found = [(math.dist(hd.xy(c[i]), at), ci, i) for ci, c in enumerate(contours) if c and not hd.closed(c) for i in {0, len(c) - 1}]
    near = min(found, default=None)
    return (near[1], near[2]) if near and near[0] <= reach else None


def _backwards(c: list) -> list:
    return _opened([dict(p) for p in reversed(c)])


def redraw(contours: list, stroke: list, reach: float, tolerance: float, corner: float = 60.0):
    if len(stroke) < 2:
        return None
    a, b = _ends(contours, stroke[0], reach), _ends(contours, stroke[-1], reach)
    rest = lambda *gone: [[dict(p) for p in c] for k, c in enumerate(contours) if k not in gone]
    if a and b and a != b:
        first = contours[a[0]] if a[1] else _backwards(contours[a[0]])
        new = _fitted(stroke, hd.xy(first[-1]), hd.xy(contours[b[0]][b[1]]), tolerance, corner)
        joint = {**first[-1], "mark": 0}
        if a[0] == b[0]:
            return "closed", a[0], [*contours[:a[0]], _closed_up([{**first[0], "mark": 1}, *first[1:-1], joint, *new[1:-1]]), *contours[a[0] + 1:]]
        second = _backwards(contours[b[0]]) if b[1] else contours[b[0]]
        return "joined", len(contours) - 2, [*rest(a[0], b[0]), _opened([*first[:-1], joint, *new[1:-1], {**second[0], "mark": 1}, *second[1:]])]
    best = None
    for ci, c in enumerate(contours):
        spots = [_nearest(c, stroke[0]), _nearest(c, stroke[-1])] if len(c) > 1 else [None]
        if None in spots:
            continue
        far = max(s[2] for s in spots)
        if far <= reach and (best is None or far < best[0]):
            best = (far, ci, spots)
    if best:
        made = _between(contours[best[1]], best[2], stroke, reach, tolerance, corner)
        if made:
            return "replaced", best[1], [*contours[:best[1]], made, *contours[best[1] + 1:]]
    if a or b:
        ci, i = a or b
        line = stroke if a else stroke[::-1]
        first = contours[ci] if i else _backwards(contours[ci])
        new = _fitted(line, hd.xy(first[-1]), line[-1], tolerance, corner)
        return "continued", ci, [*contours[:ci], _opened([*first[:-1], {**first[-1], "mark": 0}, *new[1:]]), *contours[ci + 1:]]
    return None
