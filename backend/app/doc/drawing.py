import math

from app.doc import fitcurve, outline, paths
from app.doc.model import ModelError

NIB_SIDES = 20
SQRT2 = math.sqrt(2)
SQRT5 = math.sqrt(5)


def _unit(v):
    d = math.hypot(v[0], v[1])
    return (0.0, 0.0) if d < 1e-9 else (v[0] / d, v[1] / d)


def hobby(theta, phi):
    st, sp, ct, cp = math.sin(theta), math.sin(phi), math.cos(theta), math.cos(phi)
    num = 2 + SQRT2 * (st - sp / 16) * (sp - st / 16) * (ct - cp)
    den = 3 * (1 + 0.5 * (SQRT5 - 1) * ct + 0.5 * (3 - SQRT5) * cp)
    return max(0.05, min(1.2, num / den)) if den > 1e-9 else 1 / 3


def _angle(a, b):
    return math.atan2(a[0] * b[1] - a[1] * b[0], a[0] * b[0] + a[1] * b[1])


def polygon_contour(points, closed=False):
    pts = []
    for p in points:
        if not isinstance(p, (list, tuple)) or len(p) < 2:
            raise ModelError("A polygon point is [x, y] for a corner or [x, y, true] for a smooth point, with an optional tangent [x, y, true, dx, dy].")
        tangent = _unit((float(p[3]), float(p[4]))) if len(p) >= 5 else None
        pts.append({"x": float(p[0]), "y": float(p[1]), "smooth": bool(p[2]) if len(p) > 2 else False, "t": tangent if tangent != (0.0, 0.0) else None})
    n = len(pts)
    if n < 2:
        return []

    def at(i):
        return pts[i % n] if closed else pts[max(0, min(n - 1, i))]

    def tangent(i):
        p = pts[i]
        if p["t"]:
            return p["t"]
        if not closed and i == 0:
            return _unit((pts[1]["x"] - p["x"], pts[1]["y"] - p["y"]))
        if not closed and i == n - 1:
            return _unit((p["x"] - pts[n - 2]["x"], p["y"] - pts[n - 2]["y"]))
        a, b = at(i - 1), at(i + 1)
        return _unit((b["x"] - a["x"], b["y"] - a["y"]))

    out = [] if closed else [{"x": pts[0]["x"], "y": pts[0]["y"], "type": "move"}]
    count = n if closed else n - 1
    for i in range(count):
        a, b = pts[i], at(i + 1)
        j = (i + 1) % n if closed else i + 1
        chord = (b["x"] - a["x"], b["y"] - a["y"])
        length = math.hypot(*chord)
        if not a["smooth"] and not b["smooth"] or length < 1e-9:
            out.append({"x": b["x"], "y": b["y"], "type": "line"})
            continue
        u = _unit(chord)
        ta = tangent(i) if a["smooth"] else None
        tb = tangent(j) if b["smooth"] else None
        if ta is None:
            ta = _unit((u[0] * 2 - tb[0], u[1] * 2 - tb[1]))
        if tb is None:
            tb = _unit((u[0] * 2 - ta[0], u[1] * 2 - ta[1]))
        theta, phi = abs(_angle(u, ta)), abs(_angle(tb, u))
        r1, r2 = hobby(theta, phi) * length, hobby(phi, theta) * length
        out += [{"x": a["x"] + ta[0] * r1, "y": a["y"] + ta[1] * r1}, {"x": b["x"] - tb[0] * r2, "y": b["y"] - tb[1] * r2},
                {"x": b["x"], "y": b["y"], "type": "curve"}]
        if b["smooth"] and (closed or j < n - 1):
            out[-1]["smooth"] = True
    if closed:
        first_smooth = pts[0]["smooth"]
        if out and out[-1].get("type") and first_smooth:
            out[-1]["smooth"] = True
    for i, p in enumerate(out):
        if p.get("type") == "line" and p.get("smooth"):
            p.pop("smooth")
    return out


def _ellipse(cx, cy, a, b, angle):
    ca, sa = math.cos(angle), math.sin(angle)
    out = []
    for k in range(NIB_SIDES):
        t = 2 * math.pi * k / NIB_SIDES
        x, y = a * math.cos(t), b * math.sin(t)
        out.append((cx + x * ca - y * sa, cy + x * sa + y * ca))
    return out


def _hull(pts):
    pts = sorted(set(pts))
    if len(pts) < 3:
        return pts

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    lower, upper = [], []
    for p in pts:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(p)
    for p in reversed(pts):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(p)
    return lower[:-1] + upper[:-1]


def brush_outline(samples, width=40.0, angle=30.0, roundness=1.0, min_scale=0.25, tolerance=2.0, corner=70.0):
    paths._need("The brush")
    import pathops

    if not samples:
        return []
    width = max(0.5, float(width))
    roundness = max(0.05, min(1.0, float(roundness)))
    min_scale = max(0.0, min(1.0, float(min_scale)))
    rad = math.radians(float(angle))
    clean = []
    for s in samples:
        if not isinstance(s, (list, tuple)) or len(s) < 2:
            raise ModelError("A brush sample is [x, y] or [x, y, pressure] with pressure from 0 to 1.")
        p = float(s[2]) if len(s) > 2 and s[2] is not None else 1.0
        q = (float(s[0]), float(s[1]), max(0.0, min(1.0, p)))
        if not clean or math.hypot(q[0] - clean[-1][0], q[1] - clean[-1][1]) > width * 0.04:
            clean.append(q)
        else:
            clean[-1] = (clean[-1][0], clean[-1][1], max(clean[-1][2], q[2]))
    step = max(width * 0.12, 0.5)
    dense = [clean[0]]
    for a, b in zip(clean, clean[1:]):
        d = math.hypot(b[0] - a[0], b[1] - a[1])
        n = max(1, int(d / step))
        for k in range(1, n + 1):
            t = k / n
            dense.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t))
    for _ in range(2):
        dense = [dense[0]] + [((a[0] + 2 * b[0] + c[0]) / 4, (a[1] + 2 * b[1] + c[1]) / 4, b[2]) for a, b, c in zip(dense, dense[1:], dense[2:])] + ([dense[-1]] if len(dense) > 1 else [])

    def nib(s):
        k = min_scale + (1 - min_scale) * s[2]
        a = width * k / 2
        return _ellipse(s[0], s[1], max(a, 0.25), max(a * roundness, 0.25), rad)

    path = pathops.Path()
    pen = path.getPen()
    shapes = [nib(dense[0])] if len(dense) == 1 else [_hull(nib(a) + nib(b)) for a, b in zip(dense, dense[1:])]
    for poly in shapes:
        if len(poly) < 3:
            continue
        if paths.signed_area(poly) < 0:
            poly = poly[::-1]
        pen.moveTo(poly[0])
        for p in poly[1:]:
            pen.lineTo(p)
        pen.closePath()
    try:
        merged = pathops.simplify(path, fix_winding=True, keep_starting_points=False, clockwise=False)
    except pathops.PathOpsError as exc:
        raise ModelError("The brush stroke could not be outlined: %s" % exc) from None
    rings = [[(p["x"], p["y"]) for p in c if p.get("type")] for c in paths.from_skia(merged)]
    out = []
    tol = max(0.2, float(tolerance))
    for r in rings:
        if len(r) < 3 or abs(paths.signed_area(r)) < tol * tol:
            continue
        c = fitcurve.fit_polyline(r, closed=True, tolerance=tol, corner_deg=corner, lines=True, reach=max(tol * 3, width * 0.08), step=max(tol * 0.4, width * 0.02))
        if c:
            out.append(c)
    return paths.correct_direction(out)[0] if out else []


def _intersect(a, b, c, d):
    den = (a[0] - b[0]) * (c[1] - d[1]) - (a[1] - b[1]) * (c[0] - d[0])
    if abs(den) < 1e-9:
        return None
    t = ((a[0] - c[0]) * (c[1] - d[1]) - (a[1] - c[1]) * (c[0] - d[0])) / den
    return (a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]))


def harmonize(contours, picks=None, align=True):
    out = [[dict(p) for p in c] for c in contours]
    changed = 0
    for ci, c in enumerate(out):
        n = len(c)
        closed = bool(c) and c[0].get("type") != "move"
        for i, node in enumerate(c):
            if not node.get("type") or not node.get("smooth") or (picks and (ci, i) not in picks):
                continue
            if not closed and (i < 2 or i > n - 3):
                continue
            ip, io = (i - 1) % n, (i + 1) % n
            ip2, io2 = (i - 2) % n, (i + 2) % n
            p1, p2 = c[ip], c[io]
            if p1.get("type") or p2.get("type"):
                if align and (not p1.get("type")) != (not p2.get("type")):
                    changed += _align_to_line(c, i, ip, io)
                continue
            if align:
                v1 = _unit((node["x"] - p1["x"], node["y"] - p1["y"]))
                v2 = _unit((p2["x"] - node["x"], p2["y"] - node["y"]))
                if v1 != (0.0, 0.0) and v2 != (0.0, 0.0) and v1[0] * v2[0] + v1[1] * v2[1] < 0.99999:
                    d = _unit((v1[0] + v2[0], v1[1] + v2[1]))
                    l1, l2 = math.hypot(node["x"] - p1["x"], node["y"] - p1["y"]), math.hypot(p2["x"] - node["x"], p2["y"] - node["y"])
                    p1["x"], p1["y"] = node["x"] - d[0] * l1, node["y"] - d[1] * l1
                    p2["x"], p2["y"] = node["x"] + d[0] * l2, node["y"] + d[1] * l2
            p0, p3 = c[ip2], c[io2]
            if p0.get("type") or p3.get("type"):
                continue
            a0, a1, a2, a3 = (p0["x"], p0["y"]), (p1["x"], p1["y"]), (p2["x"], p2["y"]), (p3["x"], p3["y"])
            x = _intersect(a0, a1, a2, a3)
            if x is None:
                continue
            d1 = math.hypot(a1[0] - x[0], a1[1] - x[1])
            d2 = math.hypot(a3[0] - a2[0], a3[1] - a2[1])
            if d1 < 1e-9 or d2 < 1e-9:
                continue
            r0 = math.hypot(a0[0] - a1[0], a0[1] - a1[1]) / d1
            r1 = math.hypot(x[0] - a2[0], x[1] - a2[1]) / d2
            ratio = math.sqrt(r0 * r1)
            if not math.isfinite(ratio) or ratio <= 0:
                continue
            t = ratio / (ratio + 1)
            nx, ny = a1[0] + t * (a2[0] - a1[0]), a1[1] + t * (a2[1] - a1[1])
            if abs(nx - node["x"]) > 1e-6 or abs(ny - node["y"]) > 1e-6:
                node["x"], node["y"] = nx, ny
                changed += 1
    return [[{**p, "x": outline._num(round(p["x"], 2)), "y": outline._num(round(p["y"], 2))} for p in c] for c in out], changed


def _align_to_line(c, i, ip, io):
    node = c[i]
    line_end, handle = (c[ip], c[io]) if c[ip].get("type") else (c[io], c[ip])
    d = _unit((node["x"] - line_end["x"], node["y"] - line_end["y"]))
    if d == (0.0, 0.0):
        return 0
    length = math.hypot(handle["x"] - node["x"], handle["y"] - node["y"])
    nx, ny = node["x"] + d[0] * length, node["y"] + d[1] * length
    if abs(nx - handle["x"]) < 1e-6 and abs(ny - handle["y"]) < 1e-6:
        return 0
    handle["x"], handle["y"] = nx, ny
    return 1
