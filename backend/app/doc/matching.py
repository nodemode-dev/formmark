import copy
import math

from app.doc import handles as hd
from app.doc import interp, outline, paths

GAP = 0.06
BEND = 0.05
STARTS = 6
SAMPLES = 24
APART = 0.004


def _nodes(glyph: dict, c: list) -> list:
    x0, y0, w, h = interp._box(glyph)
    out = []
    for s, _, _ in hd.spans(c):
        p, a, b = c[s], c[s - 1], c[(s + 1) % len(c)]
        out.append(((p["x"] - x0) / w, (p["y"] - y0) / h, hd._dir(hd.xy(a), hd.xy(p)), hd._dir(hd.xy(p), hd.xy(b))))
    return out


def _cost(a: tuple, b: tuple) -> float:
    lean = sum(1 - (u[0] * v[0] + u[1] * v[1]) for u, v in ((a[2], b[2]), (a[3], b[3])))
    return (a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 + BEND * lean / 2


def _align(a: list, b: list) -> tuple:
    n, m = len(a), len(b)
    score = [[0.0] * (m + 1) for _ in range(n + 1)]
    for i in range(1, n + 1):
        score[i][0] = i * GAP
    for j in range(1, m + 1):
        score[0][j] = j * GAP
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            score[i][j] = min(score[i - 1][j - 1] + _cost(a[i - 1], b[j - 1]), score[i - 1][j] + GAP, score[i][j - 1] + GAP)
    pairs, i, j = [], n, m
    while i and j:
        if abs(score[i][j] - score[i - 1][j - 1] - _cost(a[i - 1], b[j - 1])) < 1e-12:
            i, j = i - 1, j - 1
            pairs.append((i, j))
        elif abs(score[i][j] - score[i - 1][j] - GAP) < 1e-12:
            i -= 1
        else:
            j -= 1
    return score[n][m], pairs[::-1]


def _rotated(c: list, k: int) -> list:
    s = hd.spans(c)[k][0]
    return [dict(p) for p in c[s:] + c[:s]]


def _lengths(c: list, ks: list) -> list:
    parts, out = hd.spans(c), []
    for k in ks:
        p = hd.cubic(c, parts[k])
        pts = [paths._bez(p, i / SAMPLES) for i in range(SAMPLES + 1)]
        run = [0.0]
        for q, r in zip(pts, pts[1:]):
            run.append(run[-1] + math.dist(q, r))
        out.append(run)
    return out


def _places(c: list, ks: list, wanted: list) -> list:
    runs = _lengths(c, ks)
    total = sum(r[-1] for r in runs) or 1.0
    out = []
    for f in wanted:
        d, k = f * total, 0
        while k < len(ks) - 1 and d > runs[k][-1]:
            d -= runs[k][-1]
            k += 1
        run = runs[k]
        i = next((i for i in range(1, len(run)) if run[i] >= d), len(run) - 1)
        step = run[i] - run[i - 1] or 1.0
        out.append((ks[k], max(0.01, min(0.99, (i - 1 + (d - run[i - 1]) / step) / SAMPLES))))
    return out


def _marks(c: list, ks: list) -> list:
    runs = _lengths(c, ks)
    total = sum(r[-1] for r in runs) or 1.0
    out, at = [], 0.0
    for r in runs[:-1]:
        at += r[-1]
        out.append(at / total)
    return out


def _apart(mine: list, theirs: list) -> list:
    out = []
    for f in theirs:
        while any(abs(f - g) < APART for g in mine):
            f += APART
        out.append(min(0.995, f))
    return out


def _split_all(c: list, splits: list) -> list:
    by: dict = {}
    for k, t in splits:
        by.setdefault(k, []).append(t)
    for k in sorted(by, reverse=True):
        rest = 1.0
        for t in sorted(by[k], reverse=True):
            c = hd.split_at(c, k, t / rest)
            rest = t
    return c


def _pair(ref_g: dict, ref: list, g: dict, c: list):
    a, b = _nodes(ref_g, ref), _nodes(g, c)
    if not a or not b or not hd.closed(ref) or not hd.closed(c):
        return None
    tries = sorted(range(len(b)), key=lambda k: _cost(a[0], b[k]))
    best = min((_align(a, b[k:] + b[:k]) + (k,) for k in tries[:len(b) if len(a) * len(b) <= 900 else STARTS]), key=lambda r: r[0])
    _, pairs, turn = best
    if not pairs:
        return None
    c = _rotated(c, turn)
    n, m = len(a), len(b)
    ref_splits, own_splits = [], []
    for x, (i, j) in enumerate(pairs):
        i2, j2 = pairs[(x + 1) % len(pairs)]
        rk = [(i + s) % n for s in range((i2 - i) % n or n)]
        ck = [(j + s) % m for s in range((j2 - j) % m or m)]
        have, want = _marks(ref, rk), _marks(c, ck)
        want_ref = _apart(have, want)
        if want:
            ref_splits += _places(ref, rk, want_ref)
        if have:
            own_splits += _places(c, ck, have)
    return _split_all(c, own_splits), ref_splits


def _crossed(ref_g: dict, ref: list, g: dict, c: list) -> bool:
    if not hd.closed(ref) or not hd.closed(c):
        return False
    a, b = _nodes(ref_g, ref), _nodes(g, c)
    plain, k = min((sum(_cost(x, b[(i + r) % len(b)]) for i, x in enumerate(a)), r) for r in range(len(b)))
    aligned, pairs = _align(a, b[k:] + b[:k])
    return len(pairs) < len(a) and plain > 4 * GAP and aligned < plain / 2


def _as_ref(ref_g: dict, ref: list, g: dict, c: list) -> list:
    starts = hd.spans(c)
    if len(starts) != len(hd.spans(ref)):
        return c
    a, b = _nodes(ref_g, ref), _nodes(g, c)
    k = min(range(len(b)), key=lambda r: sum(_cost(x, b[(i + r) % len(b)]) for i, x in enumerate(a)))
    out = _rotated(c, k)
    if not ref[0].get("type"):
        lead = next(i for i, p in enumerate(ref) if p.get("type"))
        out = out[len(out) - lead:] + out[:len(out) - lead]
    return out


def _curved(many: list) -> list:
    parts = [hd.spans(c) for c in many]
    if len({len(p) for p in parts}) != 1:
        return many
    out = []
    bent = [any(p[k][1] for p in parts) for k in range(len(parts[0]))]
    for c, own in zip(many, parts):
        offs = {k: [hd.point(*q) for q in hd.cubic(c, sp)[1:3]] for k, sp in enumerate(own) if bent[k] and not sp[1]}
        out.append(hd.rebuilt(c, offs) if offs else c)
    return out


def _lead(ref: list, c: list) -> list:
    if bool(ref[0].get("type")) == bool(c[0].get("type")):
        return c
    if c[0].get("type"):
        lead = next(i for i, p in enumerate(ref) if p.get("type"))
        return c[len(c) - lead:] + c[:len(c) - lead]
    lead = next(i for i, p in enumerate(c) if p.get("type"))
    return c[lead:] + c[:lead]


def match(many: list, names: list) -> tuple:
    out = [copy.deepcopy(g) for g in many]
    ref = out[0]
    why = []
    usable = [0]
    for m in range(1, len(out)):
        g = out[m]
        if len(g.get("contours", [])) != len(ref.get("contours", [])):
            why.append("%s has %d contours, %s has %d" % (names[m], len(g.get("contours", [])), names[0], len(ref.get("contours", []))))
            continue
        if any(p.get("type") == "qcurve" for x in (g, ref) for c in x["contours"] for p in c):
            why.append("%s has TrueType curves" % names[m])
            continue
        g["contours"] = [copy.deepcopy(g["contours"][j]) for j in interp._order(ref, g)]
        ok = True
        for ci in range(len(ref["contours"])):
            a, b = ref["contours"][ci], g["contours"][ci]
            if (interp._area(a) > 0) != (interp._area(b) > 0) and hd.closed(a) and hd.closed(b):
                b = outline.reversed_direction(b)
            if [bool(p.get("type")) for p in a] == [bool(p.get("type")) for p in b] and not _crossed(ref, a, g, b):
                k = interp._best_start(ref, a, g, b)
                g["contours"][ci] = b[k:] + b[:k]
                continue
            made = _pair(ref, a, g, b)
            if made is None:
                ok = False
                why.append("contour %d is open in %s" % (ci + 1, names[m]))
                break
            mine, ref_splits = made
            if ref_splits:
                for k in usable:
                    out[k]["contours"][ci] = _split_all(out[k]["contours"][ci], ref_splits)
            g["contours"][ci] = _as_ref(ref, out[0]["contours"][ci], g, mine)
        if ok:
            usable.append(m)
        else:
            out[m] = copy.deepcopy(many[m])
    for ci in range(len(ref.get("contours", []))):
        group = [out[k]["contours"][ci] for k in usable]
        for k, c in zip(usable, _curved(group)):
            out[k]["contours"][ci] = _lead(out[0]["contours"][ci], c)
    return out, why
