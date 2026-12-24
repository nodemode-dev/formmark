import copy
import math

from app.doc import handles as hd
from app.doc import outline, paths, reshape

CHECKS = {
    "open": ("Open contour", "A contour that is not closed has no fill in a font.", False),
    "duplicate": ("Points on top of each other", "Two points sit at the same place.", True),
    "short": ("Very short segment", "A segment so short that it is likely a leftover.", True),
    "collinear": ("Point in the middle of a line", "A corner point that a straight line runs through does nothing.", True),
    "slanted": ("Almost straight line", "A line that misses horizontal or vertical by a unit or two.", True),
    "level": ("Edge just off a metric line", "A flat edge a unit or two off the baseline, x-height, cap height or ascender.", True),
    "extreme": ("Missing extreme point", "A curve bulges past its end points without a point at its furthest place.", True),
    "inflection": ("Curve changes direction", "One segment bends both ways; a point where it turns makes it easier to control.", True),
    "retracted": ("Handle on its point", "A curve with a handle of no length is hard to edit and interpolates badly.", True),
    "tilted": ("Almost straight handle", "A handle that misses horizontal or vertical by a unit or two.", True),
    "crossed": ("Handle too long", "A handle reaches past the place where the two handles meet.", True),
    "uneven": ("Uneven handles", "One handle is much longer for its curve than the other.", True),
    "kink": ("Almost smooth point", "The curve kinks slightly where it should run on.", True),
    "direction": ("Contour runs the wrong way", "An outer contour runs clockwise or a counter runs counter-clockwise.", True),
    "fraction": ("Coordinates between units", "Points that are not on whole units move when the font is built.", True),
}
STRUCTURAL = {"duplicate", "short", "collinear", "extreme", "inflection"}
QUIET = {"fraction"}
ROUNDS = 400
BENT_DEGREES = 20.0
TALL = 200


def _unit(upm: float) -> float:
    return upm / 1000


def _turn(a, p, b) -> float:
    u, v = hd._dir(a, p), hd._dir(p, b)
    if u == (0.0, 0.0) or v == (0.0, 0.0):
        return 0.0
    return math.degrees(math.atan2(u[0] * v[1] - u[1] * v[0], u[0] * v[0] + u[1] * v[1]))


def _bent(p: list) -> float:
    u, v = hd._dir(p[0], p[1]), hd._dir(p[2], p[3])
    return math.degrees(abs(math.atan2(u[0] * v[1] - u[1] * v[0], u[0] * v[0] + u[1] * v[1])))


def _roots(p: list, k: int) -> list:
    a = -p[0][k] + 3 * p[1][k] - 3 * p[2][k] + p[3][k]
    b = 2 * (p[0][k] - 2 * p[1][k] + p[2][k])
    return paths._cubic_roots(a, b, p[1][k] - p[0][k])


def _bulge(p: list, slack: float):
    best = None
    for k in (0, 1):
        lo, hi = min(p[0][k], p[3][k]), max(p[0][k], p[3][k])
        for t in _roots(p, k):
            if not 0.02 < t < 0.98:
                continue
            v = paths._bez(p, t)[k]
            over = max(lo - v, v - hi)
            if over > slack and (best is None or over > best[1]):
                best = (t, over)
    return best


def _bend(p: list):
    ax, ay = p[1][0] - p[0][0], p[1][1] - p[0][1]
    bx, by = p[2][0] - p[1][0] - ax, p[2][1] - p[1][1] - ay
    cx, cy = p[3][0] - p[2][0] - ax - 2 * bx, p[3][1] - p[2][1] - ay - 2 * by
    a, b, c = bx * cy - by * cx, ax * cy - ay * cx, ax * by - ay * bx
    if abs(a) < 1e-9:
        found = [-c / b] if abs(b) > 1e-9 else []
    else:
        disc = b * b - 4 * a * c
        found = [(-b + s * math.sqrt(disc)) / (2 * a) for s in (1, -1)] if disc > 0 else []
    return next((t for t in sorted(found) if 0.08 < t < 0.92), None)


def _both_sides(p: list, least: float) -> bool:
    way = hd._dir(p[0], p[3])
    one, two = ((q[0] - p[0][0]) * way[1] - (q[1] - p[0][1]) * way[0] for q in (p[1], p[2]))
    return one * two < 0 and min(abs(one), abs(two)) > least


def _levels(info: dict, side: int) -> list:
    out = [("baseline", 0.0, side)]
    for key, words in (("xHeight", "x-height"), ("capHeight", "cap height"), ("ascender", "ascender"), ("descender", "descender")):
        if info.get(key):
            out.append((words, float(info[key]), side if key == "descender" else -side))
    return out


def _issue(check: str, ci: int, i, at: tuple, text: str, **more) -> dict:
    return {"check": check, "contour": ci, "point": i, "x": hd._r(at[0]), "y": hd._r(at[1]), "text": text, "fix": CHECKS[check][2], **more}


def _area(c: list) -> float:
    return paths.signed_area(paths.flatten(c))


def way(glyphs: dict, most: int = 80) -> int:
    votes, seen = 0, 0
    for g in glyphs.values():
        cs = [c for c in g.get("contours", []) if hd.closed(c) and len(c) > 2]
        if cs:
            votes += 1 if max((_area(c) for c in cs), key=abs) > 0 else -1
            seen += 1
        if seen >= most:
            break
    return -1 if votes < 0 else 1


def _wrong_way(contours: list, side: int) -> list:
    right = paths.correct_direction([[dict(p) for p in c] for c in contours])[0]
    return [ci for ci, (a, b) in enumerate(zip(contours, right)) if hd.closed(a) and _area(a) * _area(b) * side < 0]


def _of_span(c, ci, k, span, u, levels) -> list:
    s, offs, e = span
    a, b = hd.xy(c[s]), hd.xy(c[e])
    size = math.dist(a, b)
    out = []
    if s != e and size <= 0.5 * u:
        return [_issue("duplicate", ci, e, b, "2 points at %g, %g" % b, span=k)]
    if s != e and size < 3 * u:
        return [_issue("short", ci, e, b, "%.3g units long" % size, span=k)]
    p = hd.cubic(c, span)
    if p is None:
        return out
    if not offs:
        dx, dy = abs(b[0] - a[0]), abs(b[1] - a[1])
        near = min(dx, dy)
        if 0 < near <= 2 * u and size >= 20 * u:
            across = dx < dy
            out.append(_issue("slanted", ci, e, b, "%g off %s" % (hd._r(near), "vertical" if across else "horizontal"), end=s))
        elif dy == 0 and size >= 10 * u:
            line = min((v for v in levels if (b[0] - a[0]) * v[2] > 0), key=lambda v: abs(v[1] - a[1]), default=("", math.inf))
            off = a[1] - line[1]
            if 0 < abs(off) <= 3 * u and max(q["y"] for q in c) - min(q["y"] for q in c) >= TALL * u:
                out.append(_issue("level", ci, e, b, "%g %s the %s" % (hd._r(abs(off)), "above" if off > 0 else "below", line[0]), end=s, to=line[1]))
        return out
    h1, h2 = p[1], p[2]
    if math.dist(a, h1) <= hd.TOUCH or math.dist(b, h2) <= hd.TOUCH:
        out.append(_issue("retracted", ci, s if math.dist(a, h1) <= hd.TOUCH else e, a if math.dist(a, h1) <= hd.TOUCH else b, "handle of no length", span=k))
    else:
        for i, on, h in ((offs[0], a, h1), (offs[1], b, h2)):
            dx, dy = abs(h[0] - on[0]), abs(h[1] - on[1])
            if 0 < min(dx, dy) <= 2 * u and max(dx, dy) >= 12 * min(dx, dy):
                out.append(_issue("tilted", ci, i, h, "%g off %s" % (hd._r(min(dx, dy)), "vertical" if dx < dy else "horizontal"), on=s if on is a else e))
        found = hd.crossing(p)
        if found and _bent(p) >= BENT_DEGREES:
            _, t1, t2 = found
            if max(t1, t2) > 1.02:
                out.append(_issue("crossed", ci, offs[0] if t1 > t2 else offs[1], h1 if t1 > t2 else h2, "%d percent of the way to the crossing" % round(100 * max(t1, t2)), span=k))
            elif max(t1, t2) > 2.4 * min(t1, t2) and size > 20 * u:
                out.append(_issue("uneven", ci, offs[0] if t1 > t2 else offs[1], h1 if t1 > t2 else h2, "%d and %d percent" % (round(100 * t1), round(100 * t2)), span=k))
    bend = _bend(p) if size > 20 * u and _both_sides(p, 3 * u) else None
    if bend is not None:
        out.append(_issue("inflection", ci, e, paths._bez(p, bend), "turns at %d percent" % round(100 * bend), span=k, t=bend))
    else:
        bulge = _bulge(p, u)
        if bulge:
            out.append(_issue("extreme", ci, e, paths._bez(p, bulge[0]), "%g past the ends" % hd._r(bulge[1]), span=k, t=bulge[0]))
    return out


def _of_contour(c, ci, u, levels) -> list:
    out = []
    for k, span in enumerate(hd.spans(c)):
        out += _of_span(c, ci, k, span, u, levels)
    return out + _of_points(c, ci, u)


def _of_points(c, ci, u) -> list:
    out = []
    n = len(c)
    for i, p in enumerate(c):
        if not p.get("type") or p["type"] == "qcurve" or (not hd.closed(c) and i in (0, n - 1)):
            continue
        a, b = c[i - 1], c[(i + 1) % n]
        at, pa, pb = hd.xy(p), hd.xy(a), hd.xy(b)
        if min(math.dist(at, pa), math.dist(at, pb)) <= hd.TOUCH:
            continue
        turn = abs(_turn(pa, at, pb))
        lines = bool(a.get("type")) and bool(b.get("type"))
        if lines:
            away = math.dist(pa, at) * math.sin(math.radians(turn))
            if turn < 3 and away <= 0.6 * u and math.dist(pa, at) > 3 * u and math.dist(at, pb) > 3 * u:
                out.append(_issue("collinear", ci, i, at, "on the line between its neighbours"))
        elif (1.5 < turn if p.get("smooth") else 0.7 < turn < 5):
            out.append(_issue("kink", ci, i, at, "turns by %.1f degrees" % turn))
    return out


def find(glyph: dict, info: dict, kind: str = "font", checks=None, side: int = 1) -> list:
    u = _unit(float(info.get("unitsPerEm", 1000)))
    levels = _levels(info, side) if kind == "font" else []
    contours = glyph.get("contours", [])
    skeletons = {int(s["contour"]) for s in glyph.get("skins") or []}
    out, loose = [], []
    for ci, c in enumerate(contours):
        if ci in skeletons or not c:
            continue
        if not hd.closed(c):
            out.append(_issue("open", ci, 0, hd.xy(c[0]), "%d points" % len(c)))
        out += _of_contour(c, ci, u, levels)
        loose +=[(ci, i) for i, p in enumerate(c) if p["x"] != int(p["x"]) or p["y"] != int(p["y"])]
    for ci in _wrong_way(contours, side) if contours and all(contours) else []:
        start = next((i for i, p in enumerate(contours[ci]) if p.get("type")), 0)
        out.append(_issue("direction", ci, start, hd.xy(contours[ci][start]), "contour %d" % (ci + 1)))
    if loose and kind == "font":
        c, i = loose[0]
        out.append(_issue("fraction", c, i, hd.xy(contours[c][i]), "%d of %d points" % (len(loose), sum(len(x) for x in contours))))
    if checks:
        out = [x for x in out if x["check"] in checks]
    return sorted(out, key=lambda x: (list(CHECKS).index(x["check"]), x["contour"], x["point"]))


def _aligned(c: list, i: int) -> list:
    out = [dict(p) for p in c]
    n = len(c)
    p, a, b = out[i], out[i - 1], out[(i + 1) % n]
    at = hd.xy(p)
    if a.get("type"):
        way = hd._dir(hd.xy(a), at)
    elif b.get("type"):
        way = hd._dir(at, hd.xy(b))
    else:
        u, v = hd._dir(hd.xy(a), at), hd._dir(at, hd.xy(b))
        la, lb = math.dist(hd.xy(a), at), math.dist(at, hd.xy(b))
        flat = next((w for w, q in ((u, a), (v, b)) if q["x"] == at[0] or q["y"] == at[1]), None)
        way = flat or hd._dir((0.0, 0.0), (u[0] * la + v[0] * lb, u[1] * la + v[1] * lb))
    if not a.get("type"):
        d = math.dist(hd.xy(a), at)
        a["x"], a["y"] = hd._r(at[0] - way[0] * d), hd._r(at[1] - way[1] * d)
    if not b.get("type"):
        d = math.dist(at, hd.xy(b))
        b["x"], b["y"] = hd._r(at[0] + way[0] * d), hd._r(at[1] + way[1] * d)
    p["smooth"] = True
    return out


def _carry(c: list, i: int, dx: float, dy: float) -> None:
    n = len(c)
    for j in (i, i - 1, (i + 1) % n):
        if j == i or not c[j % n].get("type"):
            c[j % n] = {**c[j % n], "x": hd._r(c[j % n]["x"] + dx), "y": hd._r(c[j % n]["y"] + dy)}


def _held(contours: list, axis: str, value: float) -> int:
    return sum(1 for c in contours for p in c if p.get("type") and p[axis] == value)


def structural(contours: list, issue: dict) -> list:
    ci = issue["contour"]
    c = contours[ci]
    if issue["check"] in ("extreme", "inflection"):
        fresh = hd.split_at(c, issue["span"], issue["t"])
    elif issue["check"] in ("duplicate", "short"):
        fresh = hd.collapse(c, issue["span"], issue.get("to_end", True))
    else:
        fresh = hd.drop(c, issue["point"])
    return [fresh if k == ci else x for k, x in enumerate(contours)]


def repaired(contours: list, issue: dict) -> list:
    check, ci, i = issue["check"], issue["contour"], issue["point"]
    if check in STRUCTURAL:
        return structural(contours, issue)
    if check == "direction":
        return [reshape.turned(x) if k == ci else x for k, x in enumerate(contours)]
    if check == "fraction":
        return [[{**p, "x": outline._num(math.floor(p["x"] + 0.5)), "y": outline._num(math.floor(p["y"] + 0.5))} for p in c] for c in contours]
    c = [dict(p) for p in contours[ci]]
    if check == "slanted":
        a, b = c[issue["end"]], c[i]
        axis = "x" if abs(a["x"] - b["x"]) < abs(a["y"] - b["y"]) else "y"
        to, move = (a[axis], i) if _held(contours, axis, a[axis]) >= _held(contours, axis, b[axis]) else (b[axis], issue["end"])
        by = to - c[move][axis]
        _carry(c, move, by if axis == "x" else 0, by if axis == "y" else 0)
    elif check == "level":
        by = issue["to"] - c[i]["y"]
        for j in {i, issue["end"]}:
            _carry(c, j, 0, by)
    elif check == "tilted":
        on = c[issue["on"]]
        axis = "x" if abs(c[i]["x"] - on["x"]) < abs(c[i]["y"] - on["y"]) else "y"
        c[i][axis] = on[axis]
    elif check == "retracted":
        c = hd.add([c], {(0, hd.spans(c)[issue["span"]][0]), (0, hd.spans(c)[issue["span"]][2])})[0][0]
    elif check in ("crossed", "uneven"):
        s, _, e = hd.spans(c)[issue["span"]]
        c = hd.balance([c], {(0, s), (0, e)})[0][0]
    elif check == "kink":
        c = _aligned(c, i)
    return [c if k == ci else x for k, x in enumerate(contours)]


def _best(contours: list, issue: dict, u: float, levels: list) -> tuple:
    if issue["check"] in ("direction", "fraction"):
        return issue, repaired(contours, issue), 1
    ci = issue["contour"]
    was = _of_contour(contours[ci], ci, u, levels)
    seen = {(x["check"], x["x"], x["y"]) for x in was}
    best = None
    for x in [{**issue, "to_end": end} for end in (True, False)] if issue["check"] in ("duplicate", "short") else [issue]:
        fresh = repaired(contours, x)
        after = _of_contour(fresh[ci], ci, u, levels)
        for y in [y for y in after if y["fix"] and y["check"] not in STRUCTURAL and (y["check"], y["x"], y["y"]) not in seen]:
            again = repaired(fresh, y)
            left = _of_contour(again[ci], ci, u, levels)
            if len(left) < len(after):
                fresh, after = again, left
        score = (len(after), abs(_area(fresh[ci]) - _area(contours[ci])))
        if fresh != contours and (best is None or score < best[0]):
            best = (score, x, fresh)
    return (best[1], best[2], len(was) - best[0][0]) if best else (issue, None, 0)


def _same(a: list, b: list) -> bool:
    return [[bool(p.get("type")) for p in c] for c in a] == [[bool(p.get("type")) for p in c] for c in b]


def _alike(a: list, b: list, ci: int) -> bool:
    return _area(a[ci]) * _area(b[ci]) > 0


def fix(many: list, first: int, infos: list, kind: str, checks=None, at=None, side: int = 1) -> tuple:
    glyphs = [copy.deepcopy(g) for g in many]
    before = [g.get("contours", []) for g in many]
    done, given_up, touched = [], set(), {first}
    for _ in range(ROUNDS):
        mine = glyphs[first]
        left = [x for x in find(mine, infos[first], kind, checks, side) if x["fix"] and (x["check"], x["contour"], x["point"], x["text"]) not in given_up]
        if at is not None:
            left = [x for x in left if (x["contour"], x["point"]) == at]
        elif not checks:
            left = [x for x in left if x["check"] not in QUIET]
        if not left:
            break
        x = left[0]
        given_up.add((x["check"], x["contour"], x["point"], x["text"]))
        x, fresh, gain = _best(mine["contours"], x, _unit(float(infos[first].get("unitsPerEm", 1000))), _levels(infos[first], side) if kind == "font" else [])
        if fresh is None or fresh == mine["contours"] or (gain <= 0 and at is None):
            continue
        if x["check"] in STRUCTURAL or x["check"] == "direction":
            for m, g in enumerate(glyphs):
                if m == first or not _same(g.get("contours", []), mine["contours"]):
                    continue
                if x["check"] == "direction" and not _alike(g["contours"], mine["contours"], x["contour"]):
                    continue
                g["contours"] = repaired(g["contours"], x)
                touched.add(m)
        mine["contours"] = fresh
        done.append({k: x[k] for k in ("check", "contour", "point", "text")})
        if at is not None:
            break
    changed = {m: glyphs[m] for m in touched if glyphs[m].get("contours", []) != before[m]}
    return changed, done
