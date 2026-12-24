import math

from app.doc import outline

EPS = 1e-9
REPARAM = 6
HAND_PASSES = 4
HELD = 0.62


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1])


def _len(v):
    return math.hypot(v[0], v[1])


def _unit(v):
    d = _len(v)
    return (0.0, 0.0) if d < EPS else (v[0] / d, v[1] / d)


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1]


def _bez(b, t):
    u = 1 - t
    return (u * u * u * b[0][0] + 3 * u * u * t * b[1][0] + 3 * u * t * t * b[2][0] + t * t * t * b[3][0],
            u * u * u * b[0][1] + 3 * u * u * t * b[1][1] + 3 * u * t * t * b[2][1] + t * t * t * b[3][1])


def dedupe(pts, closed, eps=1e-6):
    out = []
    for p in pts:
        q = (float(p[0]), float(p[1]))
        if not out or _len(_sub(q, out[-1])) > eps:
            out.append(q)
    if closed and len(out) > 2 and _len(_sub(out[0], out[-1])) <= eps:
        out.pop()
    return out


def resample(pts, step, closed):
    if len(pts) < 2 or step <= 0:
        return list(pts)
    ring = pts + [pts[0]] if closed else pts
    out = [ring[0]]
    carry = 0.0
    for a, b in zip(ring, ring[1:]):
        seg = _len(_sub(b, a))
        if seg < EPS:
            continue
        d = step - carry
        while d <= seg + EPS:
            t = d / seg
            out.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))
            d += step
        carry = seg - (d - step)
    if closed:
        if len(out) > 2 and _len(_sub(out[-1], out[0])) < step * 0.5:
            out.pop()
    elif _len(_sub(out[-1], pts[-1])) > step * 0.25:
        out.append(pts[-1])
    else:
        out[-1] = pts[-1]
    return out


def turning(pts, closed, k):
    n = len(pts)
    out = [0.0] * n
    for i in range(n):
        if closed:
            a, c = pts[(i - k) % n], pts[(i + k) % n]
        else:
            if i - k < 0 or i + k >= n:
                continue
            a, c = pts[i - k], pts[i + k]
        b = pts[i]
        d1, d2 = _unit(_sub(b, a)), _unit(_sub(c, b))
        if d1 == (0.0, 0.0) or d2 == (0.0, 0.0):
            continue
        out[i] = math.degrees(math.acos(max(-1.0, min(1.0, _dot(d1, d2)))))
    return out


def corners(pts, closed, k, corner_deg):
    n = len(pts)
    if n < 3:
        return []
    k = max(1, min(k, (n - 1) // 2 if closed else n // 2))
    ang = turning(pts, closed, k)
    wide = turning(pts, closed, 2 * k) if n > 4 * k + 2 else ang
    picked = []
    for i in range(n):
        sharp = ang[i] >= corner_deg
        blunt = wide[i] >= corner_deg and ang[i] >= corner_deg * 0.5 and wide[i] < 1.6 * ang[i]
        if not (sharp or blunt):
            continue
        best = True
        for j in range(1, k + 1):
            for q in ((i - j) % n, (i + j) % n) if closed else (i - j, i + j):
                if 0 <= q < n and (ang[q] > ang[i] or (ang[q] == ang[i] and q < i)):
                    best = False
        if best:
            picked.append(i)
    return picked


def smooth_runs(pts, closed, pins, passes):
    if passes <= 0 or len(pts) < 5:
        return pts
    n = len(pts)
    pinned = set(pins)
    if not closed:
        pinned |= {0, n - 1}
    cur = list(pts)
    for _ in range(passes):
        nxt = list(cur)
        for i in range(n):
            if i in pinned:
                continue
            a, c = cur[(i - 1) % n], cur[(i + 1) % n]
            b = cur[i]
            nxt[i] = ((a[0] + 2 * b[0] + c[0]) / 4, (a[1] + 2 * b[1] + c[1]) / 4)
        cur = nxt
    return cur


def _params(pts):
    u = [0.0]
    for i in range(1, len(pts)):
        u.append(u[-1] + _len(_sub(pts[i], pts[i - 1])))
    total = u[-1] or 1.0
    return [x / total for x in u]


def _generate(pts, u, t1, t2):
    first, last = pts[0], pts[-1]
    c00 = c01 = c11 = x0 = x1 = 0.0
    for p, t in zip(pts, u):
        v = 1 - t
        b0, b1, b2, b3 = v * v * v, 3 * t * v * v, 3 * t * t * v, t * t * t
        a1 = (t1[0] * b1, t1[1] * b1)
        a2 = (t2[0] * b2, t2[1] * b2)
        c00 += _dot(a1, a1)
        c01 += _dot(a1, a2)
        c11 += _dot(a2, a2)
        tmp = (p[0] - (first[0] * (b0 + b1) + last[0] * (b2 + b3)), p[1] - (first[1] * (b0 + b1) + last[1] * (b2 + b3)))
        x0 += _dot(a1, tmp)
        x1 += _dot(a2, tmp)
    det = c00 * c11 - c01 * c01
    seg = _len(_sub(last, first))
    al = (x0 * c11 - x1 * c01) / det if abs(det) > EPS else 0.0
    ar = (c00 * x1 - c01 * x0) / det if abs(det) > EPS else 0.0
    if al < 1e-3 * seg or ar < 1e-3 * seg or al > 3 * seg or ar > 3 * seg:
        al = ar = seg / 3
    return (first, (first[0] + t1[0] * al, first[1] + t1[1] * al), (last[0] + t2[0] * ar, last[1] + t2[1] * ar), last)


def _error(pts, b, u):
    worst, split = 0.0, len(pts) // 2
    for i in range(1, len(pts) - 1):
        q = _bez(b, u[i])
        e = (q[0] - pts[i][0]) ** 2 + (q[1] - pts[i][1]) ** 2
        if e > worst:
            worst, split = e, i
    return math.sqrt(worst), split


def _newton(b, p, t):
    q = _bez(b, t)
    d1 = [(3 * (b[k + 1][0] - b[k][0]), 3 * (b[k + 1][1] - b[k][1])) for k in range(3)]
    v = 1 - t
    qp = (d1[0][0] * v * v + d1[1][0] * 2 * v * t + d1[2][0] * t * t, d1[0][1] * v * v + d1[1][1] * 2 * v * t + d1[2][1] * t * t)
    d2 = [(2 * (d1[1][0] - d1[0][0]), 2 * (d1[1][1] - d1[0][1])), (2 * (d1[2][0] - d1[1][0]), 2 * (d1[2][1] - d1[1][1]))]
    qpp = (d2[0][0] * v + d2[1][0] * t, d2[0][1] * v + d2[1][1] * t)
    diff = _sub(q, p)
    num = _dot(diff, qp)
    den = _dot(qp, qp) + _dot(diff, qpp)
    return t if abs(den) < EPS else min(1.0, max(0.0, t - num / den))


def _distance(pts, b):
    curve = [_bez(b, i / 48) for i in range(49)]
    worst = 0.0
    for p in pts:
        j = min(range(49), key=lambda q: (curve[q][0] - p[0]) ** 2 + (curve[q][1] - p[1]) ** 2)
        lo, hi = max(0, j - 1) / 48, min(48, j + 1) / 48
        for _ in range(6):
            m1, m2 = lo + (hi - lo) / 3, hi - (hi - lo) / 3
            q1, q2 = _bez(b, m1), _bez(b, m2)
            if (q1[0] - p[0]) ** 2 + (q1[1] - p[1]) ** 2 < (q2[0] - p[0]) ** 2 + (q2[1] - p[1]) ** 2:
                hi = m2
            else:
                lo = m1
        q = _bez(b, (lo + hi) / 2)
        worst = max(worst, math.hypot(q[0] - p[0], q[1] - p[1]))
    for q in curve[::2]:
        worst = max(worst, min(math.hypot(q[0] - p[0], q[1] - p[1]) for p in pts))
    return worst


def _polish(pts, b, t1, t2):
    sample = pts[::max(1, len(pts) // 60)] + [pts[-1]]
    a0, a1 = _len(_sub(b[1], b[0])), _len(_sub(b[2], b[3]))
    make = lambda x, y: (b[0], (b[0][0] + t1[0] * x, b[0][1] + t1[1] * x), (b[3][0] + t2[0] * y, b[3][1] + t2[1] * y), b[3])
    best = _distance(sample, b)
    step = max(a0, a1, 1.0) * 0.15
    for _ in range(14):
        moved = False
        for dx, dy in ((step, 0), (-step, 0), (0, step), (0, -step), (step, step), (-step, -step), (step, -step), (-step, step)):
            x, y = a0 + dx, a1 + dy
            if x <= 0 or y <= 0:
                continue
            e = _distance(sample, make(x, y))
            if e < best:
                best, a0, a1, moved = e, x, y, True
                break
        if not moved:
            step *= 0.5
    final = make(a0, a1)
    return final, _distance(pts[::max(1, len(pts) // 200)], final)


def _end_tangent(pts, forward, reach):
    if forward:
        a = pts[0]
        for q in pts[1:]:
            if _len(_sub(q, a)) >= reach:
                return _unit(_sub(q, a))
        return _unit(_sub(pts[-1], a))
    a = pts[-1]
    for q in reversed(pts[:-1]):
        if _len(_sub(q, a)) >= reach:
            return _unit(_sub(q, a))
    return _unit(_sub(pts[0], a))


def fit_cubics(pts, t1, t2, tol, out, depth=0):
    n = len(pts)
    if n < 2:
        return
    seg = _len(_sub(pts[-1], pts[0]))
    if n == 2:
        d = seg / 3
        out.append((pts[0], (pts[0][0] + t1[0] * d, pts[0][1] + t1[1] * d), (pts[1][0] + t2[0] * d, pts[1][1] + t2[1] * d), pts[1]))
        return
    u = _params(pts)
    b = _generate(pts, u, t1, t2)
    err, split = _error(pts, b, u)
    if err <= tol * 6:
        best, best_err = b, err
        for _ in range(REPARAM):
            u = [_newton(b, p, t) for p, t in zip(pts, u)]
            b = _generate(pts, u, t1, t2)
            err, split = _error(pts, b, u)
            if err < best_err:
                best, best_err = b, err
            if err <= tol * 0.25:
                break
        if best_err <= tol:
            out.append(best)
            return
        if best_err <= tol * 2.5 and n > 6:
            polished, perr = _polish(pts, best, t1, t2)
            if perr <= tol:
                out.append(polished)
                return
    if n <= 3 or depth > 48:
        out.append(b)
        return
    split = max(1, min(n - 2, split))
    tc = _unit(_sub(pts[split - 1], pts[split + 1]))
    if tc == (0.0, 0.0):
        tc = _unit(_sub(pts[split - 1], pts[split]))
    fit_cubics(pts[:split + 1], t1, tc, tol, out, depth + 1)
    fit_cubics(pts[split:], (-tc[0], -tc[1]), t2, tol, out, depth + 1)


def _straight(pts, tol):
    a, b = pts[0], pts[-1]
    d = _sub(b, a)
    length = _len(d)
    if length < EPS:
        return False
    return all(abs((p[0] - a[0]) * d[1] - (p[1] - a[1]) * d[0]) / length <= tol for p in pts[1:-1])


def _flat(b, tol):
    a, z = b[0], b[3]
    d = _sub(z, a)
    length = _len(d)
    if length < EPS:
        return True
    for c in (b[1], b[2]):
        off = abs((c[0] - a[0]) * d[1] - (c[1] - a[1]) * d[0]) / length
        along = _dot(_sub(c, a), d) / length
        if off > tol or along < -tol or along > length + tol:
            return False
    return True


def _run_segments(run, tol, lines, reach, start=None, end=None):
    if len(run) < 2:
        return []
    if lines and start is None and end is None and _straight(run, tol):
        return [("line", run[0], run[-1])]
    t1 = start or _end_tangent(run, True, reach)
    t2 = (-end[0], -end[1]) if end else _end_tangent(run, False, reach)
    cubics = []
    fit_cubics(run, t1, t2, tol, cubics)
    out = []
    for b in cubics:
        if lines and _flat(b, tol * 0.5):
            out.append(("line", b[0], b[3]))
        else:
            out.append(("curve", b[0], b[3], b[1], b[2]))
    return out


def _merge_lines(segs, tol):
    out = []
    for s in segs:
        if out and s[0] == "line" and out[-1][0] == "line":
            a, mid, z = out[-1][1], out[-1][2], s[2]
            if _straight([a, mid, z], tol * 0.5):
                out[-1] = ("line", a, z)
                continue
        out.append(s)
    return out


def _align(segs, closed, smooth_at):
    segs = [list(s) for s in segs]
    flags = []
    for k, s in enumerate(segs):
        nxt = segs[(k + 1) % len(segs)] if closed or k + 1 < len(segs) else None
        ok = nxt is not None and smooth_at[k] and _tangent_match(tuple(s), tuple(nxt))
        flags.append(ok)
        if not ok:
            continue
        end = s[2]
        tin = _unit(_sub(end, s[4] if s[0] == "curve" else s[1]))
        tout = _unit(_sub(nxt[3] if nxt[0] == "curve" else nxt[2], end))
        if s[0] == "line":
            d = tin
        elif nxt[0] == "line":
            d = tout
        else:
            d = _unit((tin[0] + tout[0], tin[1] + tout[1]))
        if s[0] == "curve":
            li = _len(_sub(end, s[4]))
            s[4] = (end[0] - d[0] * li, end[1] - d[1] * li)
        if nxt[0] == "curve":
            lo = _len(_sub(nxt[3], end))
            nxt[3] = (end[0] + d[0] * lo, end[1] + d[1] * lo)
    return [tuple(s) for s in segs], flags


def _points(segs, closed, smooth_at):
    segs, smooth_at = _align(segs, closed, smooth_at)
    pts = []
    if not closed:
        pts.append({"x": segs[0][1][0], "y": segs[0][1][1], "type": "move"})
    for k, s in enumerate(segs):
        end = s[2]
        if s[0] == "curve":
            pts += [{"x": s[3][0], "y": s[3][1]}, {"x": s[4][0], "y": s[4][1]}]
            p = {"x": end[0], "y": end[1], "type": "curve"}
        else:
            p = {"x": end[0], "y": end[1], "type": "line"}
        nxt = segs[(k + 1) % len(segs)] if closed or k + 1 < len(segs) else None
        if nxt is not None and smooth_at[k]:
            p["smooth"] = True
        pts.append(p)
    return pts


def _tangent_match(a, b, degrees=6.0):
    end = a[2]
    tin = _unit(_sub(end, a[4] if a[0] == "curve" and _len(_sub(end, a[4])) > EPS else a[1]))
    tout = _unit(_sub(b[3] if b[0] == "curve" and _len(_sub(b[3], end)) > EPS else b[2], end))
    if tin == (0.0, 0.0) or tout == (0.0, 0.0):
        return False
    if a[0] == "line" and b[0] == "line":
        return False
    return _dot(tin, tout) >= math.cos(math.radians(degrees))


def _prominent(dense, closed, i, axis, sign, dev, corner_set):
    n = len(dense)
    v = dense[i][axis]
    for d in (-1, 1):
        ok = False
        for j in range(1, n // 2 + 1):
            idx = i + d * j
            if closed:
                idx %= n
            elif idx < 0 or idx >= n:
                break
            if idx in corner_set:
                break
            delta = sign * (v - dense[idx][axis])
            if delta < -dev * 0.25:
                break
            if delta >= dev:
                ok = True
                break
        if not ok:
            return False
    return True


def _line_of(pts):
    n = len(pts)
    mx = sum(p[0] for p in pts) / n
    my = sum(p[1] for p in pts) / n
    sxx = sum((p[0] - mx) ** 2 for p in pts)
    syy = sum((p[1] - my) ** 2 for p in pts)
    sxy = sum((p[0] - mx) * (p[1] - my) for p in pts)
    ang = 0.5 * math.atan2(2 * sxy, sxx - syy)
    d = (math.cos(ang), math.sin(ang))
    worst = max(abs((p[0] - mx) * d[1] - (p[1] - my) * d[0]) for p in pts)
    return (mx, my), d, worst


def _meet(l1, l2):
    (p, d), (q, e) = l1, l2
    den = d[0] * e[1] - d[1] * e[0]
    if abs(den) < 1e-6:
        return None
    t = ((q[0] - p[0]) * e[1] - (q[1] - p[1]) * e[0]) / den
    return (p[0] + d[0] * t, p[1] + d[1] * t)


def _onto(line, pt):
    (p, d) = line
    t = (pt[0] - p[0]) * d[0] + (pt[1] - p[1]) * d[1]
    return (p[0] + d[0] * t, p[1] + d[1] * t)


def _sharpen(spans, runs, corner_set, fixed, k, tol, reach, closed):
    lines = []
    for (a, b, _), run in zip(spans, runs):
        line = None
        if a not in fixed and b not in fixed and len(run) >= 4:
            trim = run[k:-k] if len(run) > 2 * k + 3 else run[1:-1] if len(run) > 3 else run
            if len(trim) >= 2:
                mid, d, worst = _line_of(trim)
                if worst <= tol * 0.6:
                    full = max(abs((p[0] - mid[0]) * d[1] - (p[1] - mid[1]) * d[0]) for p in run)
                    if full <= max(tol * 3, reach * 1.5):
                        line = (mid, d)
        lines.append(line)
    count = len(spans)
    for j in range(count):
        nxt = (j + 1) % count if closed else j + 1
        if nxt >= count:
            break
        if spans[j][1] not in corner_set:
            continue
        a, b = lines[j], lines[nxt]
        here = runs[j][-1]
        vertex = None
        if a and b:
            vertex = _meet(a, b)
            if vertex and _len(_sub(vertex, here)) > reach * 3:
                vertex = None
        elif a or b:
            vertex = _onto(a or b, here)
            if _len(_sub(vertex, here)) > tol * 2:
                vertex = None
        if vertex:
            runs[j][-1] = vertex
            runs[nxt][0] = vertex
    if not closed:
        if lines[0]:
            runs[0][0] = _onto(lines[0], runs[0][0])
        if lines[-1]:
            runs[-1][-1] = _onto(lines[-1], runs[-1][-1])
    for j, line in enumerate(lines):
        if line:
            runs[j] = [runs[j][0], runs[j][-1]]


def _vertex(dense, closed, i, axis, k, band=0.0):
    n = len(dense)
    other = 1 - axis
    rows = [(0.0, dense[i][axis])]
    for d in (-1, 1):
        for j in range(1, n // 3):
            q = i + d * j
            if closed:
                q %= n
            elif q < 0 or q >= n:
                break
            if j > k and abs(dense[q][axis] - dense[i][axis]) > band:
                break
            rows.append((dense[q][other] - dense[i][other], dense[q][axis]))
    if len(rows) < 3:
        return dense[i]
    s0 = len(rows)
    s1 = sum(s for s, _ in rows)
    s2 = sum(s * s for s, _ in rows)
    s3 = sum(s ** 3 for s, _ in rows)
    s4 = sum(s ** 4 for s, _ in rows)
    v0 = sum(v for _, v in rows)
    v1 = sum(s * v for s, v in rows)
    v2 = sum(s * s * v for s, v in rows)
    m = [[s4, s3, s2], [s3, s2, s1], [s2, s1, s0]]
    det = (m[0][0] * (m[1][1] * m[2][2] - m[1][2] * m[2][1]) - m[0][1] * (m[1][0] * m[2][2] - m[1][2] * m[2][0])
           + m[0][2] * (m[1][0] * m[2][1] - m[1][1] * m[2][0]))
    if abs(det) < 1e-12:
        return dense[i]

    def solve(col):
        mm = [row[:] for row in m]
        for r in range(3):
            mm[r][col] = (v2, v1, v0)[r]
        return (mm[0][0] * (mm[1][1] * mm[2][2] - mm[1][2] * mm[2][1]) - mm[0][1] * (mm[1][0] * mm[2][2] - mm[1][2] * mm[2][0])
                + mm[0][2] * (mm[1][0] * mm[2][1] - mm[1][1] * mm[2][0])) / det

    a, b, c = solve(0), solve(1), solve(2)
    if abs(a) < 1e-12:
        return dense[i]
    lo, hi = min(s for s, _ in rows), max(s for s, _ in rows)
    s = max(lo, min(hi, -b / (2 * a)))
    v = a * s * s + b * s + c
    out = [0.0, 0.0]
    out[axis] = v
    out[other] = dense[i][other] + s
    return (out[0], out[1])


def _extreme_anchors(dense, closed, k, corner_at, dev):
    n = len(dense)
    h = max(1, k // 2)
    near = set()
    for c in corner_at:
        for j in range(-k, k + 1):
            near.add((c + j) % n if closed else c + j)
    lim = math.sin(math.radians(14))
    found = []
    for i in range(n):
        if i in near or (not closed and (i < k or i >= n - k)):
            continue
        t = _unit(_sub(dense[(i + h) % n], dense[(i - h) % n]))
        if t == (0.0, 0.0):
            continue
        for axis in (0, 1):
            if abs(t[axis]) > lim:
                continue
            v = dense[i][axis]
            window = [dense[(i + j) % n][axis] for j in range(-k, k + 1)] if closed else [dense[i + j][axis] for j in range(-k, k + 1)]
            lo, hi = min(window), max(window)
            if hi - lo < 1e-6 or (v < hi - 1e-9 and v > lo + 1e-9):
                continue
            sign = 1.0 if v >= hi - 1e-9 else -1.0
            if _prominent(dense, closed, i, axis, sign, dev, set(corner_at)):
                found.append((abs(t[axis]), i, axis, t))
    found.sort()
    taken = {}
    axes = {}
    for _, i, axis, t in found:
        gap = lambda j: min(abs(i - j), n - abs(i - j)) if closed else abs(i - j)
        if any(gap(j) <= k for j in taken):
            continue
        if any(axes[j] == axis and gap(j) < n / 4 and abs(dense[j][axis] - dense[i][axis]) < dev * 2 for j in taken):
            continue
        offs = sorted(((q - i + n // 2) % n - n // 2 if closed else q - i) for _, q, ax, _ in found
                      if ax == axis and gap(q) < n / 4 and abs(dense[q][axis] - dense[i][axis]) < dev * 2)
        if offs:
            mid = offs[len(offs) // 2]
            j = (i + mid) % n if closed else i + mid
            if 0 <= j < n and not any(min(abs(j - q), n - abs(j - q)) <= k for q in taken):
                t = next((tt for _, q, ax, tt in found if q == j and ax == axis), t)
                i = j
        v = _vertex(dense, closed, i, axis, k, dev * 8)
        other = 1 - axis
        near = [((i + j) % n if closed else i + j) for j in range(-3 * k, 3 * k + 1)]
        near = [q for q in near if 0 <= q < n]
        j = min(near, key=lambda q: abs(dense[q][other] - v[other]))
        if any(min(abs(j - q), n - abs(j - q)) <= k for q in taken):
            j = i
        taken[j] = (0.0, 1.0 if t[1] > 0 else -1.0) if axis == 0 else (1.0 if t[0] > 0 else -1.0, 0.0)
        axes[j] = axis
        dense[j] = v
    return taken


def _held_corners(pts, closed, picked, k):
    if not picked or k < 4:
        return picked
    near = turning(pts, closed, k // 2)
    far = turning(pts, closed, k)
    n = len(pts)
    out = []
    for i in picked:
        around = [(i + j) % n if closed else i + j for j in range(-(k // 2), k // 2 + 1)]
        if max(near[j] for j in around if 0 <= j < n) >= HELD * far[i]:
            out.append(i)
    return out


def _off_lines(pts, closed, picked, fixed, tol):
    n = len(pts)
    ends = sorted(picked) if closed else [0, *sorted(c for c in picked if 0 < c < n - 1), n - 1]
    if len(ends) < 2:
        return fixed
    out = dict(fixed)
    for a, b in zip(ends, ends[1:] + (ends[:1] if closed else [])):
        inside = range(a, b + 1) if b > a else [*range(a, n), *range(0, b + 1)]
        if _straight([pts[i] for i in inside], tol):
            for i in inside:
                out.pop(i, None)
    return out


def fit_polyline(points, closed=False, tolerance=2.0, corner_deg=60.0, lines=True, reach=None, step=None, smooth=0, start_at_extreme=True, split_extremes=False, hand=False):
    pts = dedupe(points, closed)
    if len(pts) < 2:
        return []
    tol = max(1e-3, float(tolerance))
    step = step or max(tol * 0.5, 1e-3)
    reach = reach or tol * 4
    total = sum(_len(_sub(b, a)) for a, b in zip(pts, pts[1:] + ([pts[0]] if closed else [])))
    if total < tol:
        return []
    dense = resample(pts, step, closed)
    if closed and len(dense) < 4:
        return []
    k = max(2, int(round(reach / step)))
    cs = corners(dense, closed, k, corner_deg)
    if hand:
        cs = _held_corners(dense, closed, cs, k)
        smooth = max(smooth, HAND_PASSES)
    dense = smooth_runs(dense, closed, cs, smooth)
    n = len(dense)
    fixed = _extreme_anchors(dense, closed, k, cs, tol * (1.5 if hand else 0.75)) if split_extremes else {}
    if hand and fixed:
        fixed = _off_lines(dense, closed, cs, fixed, tol)
    marks = sorted(set(cs) | set(fixed))
    if closed:
        if not marks:
            first = min(range(n), key=lambda i: (round(dense[i][1], 6), dense[i][0])) if start_at_extreme else 0
            t = _unit(_sub(dense[(first + 1) % n], dense[first - 1]))
            fixed = {first: t}
            marks = [first]
        spans = []
        for j, a in enumerate(marks):
            b = marks[(j + 1) % len(marks)]
            spans.append((a, b, list(range(a, b + 1)) if b > a else list(range(a, n)) + list(range(0, b + 1))))
    else:
        bounds = [0] + [c for c in marks if 0 < c < n - 1] + [n - 1]
        spans = [(a, b, list(range(a, b + 1))) for a, b in zip(bounds, bounds[1:])]
    runs = [[dense[i] for i in idx] for _, _, idx in spans]
    if lines and cs:
        _sharpen(spans, runs, set(cs), fixed, k, tol, reach, closed)
    segs = []
    smooth_at = []
    for (a, b, _), run in zip(spans, runs):
        made = _run_segments(run, tol, lines, reach, fixed.get(a), fixed.get(b))
        if not made:
            continue
        segs += made
        smooth_at += [True] * (len(made) - 1) + [b in fixed]
    if not segs:
        return []
    if lines:
        merged = _merge_lines(segs, tol)
        if len(merged) != len(segs):
            keep = []
            it = iter(zip(segs, smooth_at))
            for m in merged:
                for s, flag in it:
                    if s[2] == m[2]:
                        keep.append(flag)
                        break
            segs, smooth_at = merged, keep
    if closed and len(segs) == 1 and segs[0][0] == "line":
        return []
    return _points(segs, closed, smooth_at)


def cubic_to_quadratic(contour, tolerance=1.0):
    from fontTools.cu2qu import curve_to_quadratic

    closed = bool(contour) and contour[0].get("type") != "move"
    out = []
    n = len(contour)
    on = [i for i, p in enumerate(contour) if p.get("type")]
    if not on:
        return [dict(p) for p in contour]
    prev = contour[on[-1]] if closed else None
    for i, p in enumerate(contour):
        if not p.get("type"):
            continue
        offs = []
        j = i - 1
        while j >= 0 and not contour[j].get("type"):
            offs.insert(0, contour[j])
            j -= 1
        if j < 0 and closed:
            j = n - 1
            while not contour[j].get("type"):
                offs.insert(0, contour[j])
                j -= 1
        start = contour[j] if j >= 0 else prev
        if p.get("type") == "curve" and len(offs) == 2 and start is not None:
            quad = curve_to_quadratic([(start["x"], start["y"]), (offs[0]["x"], offs[0]["y"]), (offs[1]["x"], offs[1]["y"]), (p["x"], p["y"])], max(0.05, float(tolerance)))
            out += [{"x": q[0], "y": q[1]} for q in quad[1:-1]]
            out.append({**p, "type": "qcurve"})
        else:
            out += [dict(o) for o in offs]
            out.append(dict(p))
    return out


def round_contour(c, digits=0):
    if digits > 0:
        return [{**p, "x": outline._num(round(p["x"], digits)), "y": outline._num(round(p["y"], digits))} for p in c]
    out = [{**p, "x": outline._num(round(p["x"])), "y": outline._num(round(p["y"]))} for p in c]
    n = len(c)
    closed = n > 0 and c[0].get("type") != "move"
    for i, p in enumerate(c):
        if not p.get("smooth") or not p.get("type") or (not closed and (i == 0 or i == n - 1)):
            continue
        a, b = (i - 1) % n, (i + 1) % n
        handles = [j for j in (a, b) if not c[j].get("type")]
        if not handles:
            continue
        line_end = next((j for j in (a, b) if c[j].get("type")), None)
        node = out[i]
        if line_end is not None:
            d = _unit((node["x"] - out[line_end]["x"], node["y"] - out[line_end]["y"]))
            if line_end == b:
                d = (-d[0], -d[1])
        else:
            d = _unit((c[b]["x"] - c[a]["x"], c[b]["y"] - c[a]["y"]))
        if d == (0.0, 0.0):
            continue
        for j in handles:
            length = _len((c[j]["x"] - p["x"], c[j]["y"] - p["y"]))
            sgn = -1 if j == a else 1
            out[j]["x"] = outline._num(round(node["x"] + sgn * d[0] * length, 2))
            out[j]["y"] = outline._num(round(node["y"] + sgn * d[1] * length, 2))
    return out


def finish(contours, curves="cubic", extremes=False, tolerance=1.0, digits=0):
    from app.doc import paths

    out = [c for c in contours if c]
    if extremes and out:
        out = paths.add_extremes(out)[0]
    if curves == "quadratic":
        out = [cubic_to_quadratic(c, tolerance * 0.5) for c in out]
    return [_drop_doubles(round_contour(c, digits)) for c in out]


def _drop_doubles(c):
    out = []
    for p in c:
        if out and p.get("type") in ("line",) and out[-1].get("type") and out[-1]["x"] == p["x"] and out[-1]["y"] == p["y"]:
            continue
        out.append(p)
    if len(out) > 2 and out[0].get("type") == "line" and out[-1].get("type") and (out[0]["x"], out[0]["y"]) == (out[-1]["x"], out[-1]["y"]):
        out = out[1:]
    return out


def is_quadratic(glyphs) -> bool:
    q = c = 0
    for g in glyphs.values():
        for contour in g.get("contours", []):
            for p in contour:
                t = p.get("type")
                if t == "qcurve":
                    q += 1
                elif t == "curve":
                    c += 1
        if q + c > 400:
            break
    return q > c
