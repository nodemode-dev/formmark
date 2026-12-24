import math

from app.doc import fitcurve, outline
from app.doc.paths import _bez, _split

THIRD = 1 / 3
TOUCH = 0.05
ROUNDS = 30
STEPS = 14
SMOOTH_DEGREES = 3.0


def closed(contour: list) -> bool:
    return bool(contour) and contour[0].get("type") != "move"


def spans(contour: list) -> list:
    on = [i for i, p in enumerate(contour) if p.get("type")]
    n, out = len(contour), []
    for k, s in enumerate(on):
        if k + 1 == len(on) and not closed(contour):
            break
        e = on[(k + 1) % len(on)]
        offs, j = [], (s + 1) % n
        while j != e:
            offs.append(j)
            j = (j + 1) % n
        out.append((s, offs, e))
    return out


def _r(v: float):
    return outline._num(math.floor(v * 100 + 0.5) / 100)


def point(x: float, y: float, **rest) -> dict:
    return {**rest, "x": _r(x), "y": _r(y)}


def xy(p: dict) -> tuple:
    return p["x"], p["y"]


def typed(points: list, is_closed: bool) -> list:
    for k, p in enumerate(points):
        if p.get("type") in ("line", "curve") and (k or is_closed):
            p["type"] = "line" if points[k - 1].get("type") else "curve"
    return points


def rebuilt(contour: list, offs: dict, ons: dict | None = None) -> list:
    ons = ons or {}
    parts = spans(contour)
    if not parts:
        return [dict(p) for p in contour]
    body = []
    for k, (s, old, e) in enumerate(parts):
        middle = offs[k] if k in offs else [dict(contour[j]) for j in old]
        body.append((dict(ons.get(s, contour[s])), middle))
    out = []
    for on, middle in body:
        out.append(on)
        out += middle
    if not closed(contour):
        last = parts[-1][2]
        out.append(dict(ons.get(last, contour[last])))
    elif not contour[0].get("type"):
        tail = len(body[-1][1])
        out = out[len(out) - tail:] + out[:len(out) - tail]
    return typed(out, closed(contour))


def cubic(contour: list, span: tuple):
    s, offs, e = span
    if len(offs) == 2 and contour[e].get("type") == "curve":
        return [xy(contour[s]), xy(contour[offs[0]]), xy(contour[offs[1]]), xy(contour[e])]
    if not offs:
        a, b = xy(contour[s]), xy(contour[e])
        return [a, _toward(a, b, THIRD), _toward(b, a, THIRD), b]
    return None


def straight(span: tuple) -> bool:
    return not span[1]


def _toward(a: tuple, b: tuple, t: float) -> tuple:
    return a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t


def _dir(a: tuple, b: tuple) -> tuple:
    d = math.dist(a, b)
    return ((b[0] - a[0]) / d, (b[1] - a[1]) / d) if d > 1e-9 else (0.0, 0.0)


def tangents(p: list) -> tuple:
    first = next((q for q in p[1:] if math.dist(p[0], q) > TOUCH), p[3])
    last = next((q for q in reversed(p[:3]) if math.dist(p[3], q) > TOUCH), p[0])
    return _dir(p[0], first), _dir(p[3], last)


def fit(samples: list, t1: tuple, t2: tuple) -> tuple:
    u = fitcurve._params(samples)
    b = fitcurve._generate(samples, u, t1, t2)
    for _ in range(ROUNDS):
        u = [fitcurve._newton(b, p, t) for p, t in zip(samples, u)]
        b = fitcurve._generate(samples, u, t1, t2)
    return b


def _chosen(contour: list, ci: int, picks, want) -> list:
    parts = spans(contour)
    good = [k for k, sp in enumerate(parts) if want(sp)]
    if picks is None:
        return good
    both = [k for k in good if (ci, parts[k][0]) in picks and (ci, parts[k][2]) in picks]
    return both or [k for k in good if any((ci, j) in picks for j in (parts[k][0], *parts[k][1], parts[k][2]))]


def add(contours: list, picks=None) -> tuple:
    out, made = [], 0
    for ci, c in enumerate(contours):
        parts = spans(c)

        def bare(sp, c=c):
            p = cubic(c, sp)
            return bool(p) and math.dist(p[0], p[3]) > TOUCH and (straight(sp) or math.dist(p[0], p[1]) <= TOUCH or math.dist(p[2], p[3]) <= TOUCH)

        offs = {}
        for k in _chosen(c, ci, picks, bare):
            p = cubic(c, parts[k])
            if not straight(parts[k]):
                p = fit([_bez(p, i / (2 * STEPS)) for i in range(2 * STEPS + 1)], *tangents(p))
            offs[k] = [point(*p[1]), point(*p[2])]
        made += len(offs)
        out.append(rebuilt(c, offs) if offs else [dict(p) for p in c])
    return out, made


def _straight_through(contour: list, i: int, degrees: float = SMOOTH_DEGREES) -> bool:
    n = len(contour)
    if not closed(contour) and i in (0, n - 1):
        return False
    a, p, b = xy(contour[i - 1]), xy(contour[i]), xy(contour[(i + 1) % n])
    u, v = _dir(a, p), _dir(p, b)
    return math.degrees(abs(math.atan2(u[0] * v[1] - u[1] * v[0], u[0] * v[0] + u[1] * v[1]))) <= degrees


def _on_chord(a: tuple, b: tuple, p: tuple) -> bool:
    long = math.dist(a, b)
    if long < 1e-9:
        return True
    ux, uy, vx, vy = (b[0] - a[0]) / long, (b[1] - a[1]) / long, p[0] - a[0], p[1] - a[1]
    return abs(vx * uy - vy * ux) <= TOUCH and 0 <= vx * ux + vy * uy <= long


def remove(contours: list, picks=None) -> tuple:
    out, gone = [], 0
    for ci, c in enumerate(contours):
        parts, offs = spans(c), {}
        for k, (s, mid, e) in enumerate(parts):
            if len(mid) != 2 or c[e].get("type") != "curve":
                continue
            one = picks is None or (ci, mid[0]) in picks or (ci, s) in picks
            two = picks is None or (ci, mid[1]) in picks or (ci, e) in picks
            if picks is not None and one != two and (ci, s) in picks and (ci, e) in picks:
                one = two = True
            if one and two or (one or two) and _on_chord(xy(c[s]), xy(c[e]), xy(c[mid[1 if one else 0]])):
                offs[k] = []
            elif one:
                offs[k] = [point(*xy(c[s])), dict(c[mid[1]])]
            elif two:
                offs[k] = [dict(c[mid[0]]), point(*xy(c[e]))]
            gone += int(one) + int(two)
        fresh = rebuilt(c, offs) if offs else [dict(p) for p in c]
        for i, p in enumerate(fresh):
            if offs and p.get("smooth") and not _straight_through(fresh, i):
                p["smooth"] = False
        out.append(fresh)
    return out, gone


def crossing(p: list):
    ax, ay, bx, by = p[1][0] - p[0][0], p[1][1] - p[0][1], p[2][0] - p[3][0], p[2][1] - p[3][1]
    den = ax * by - ay * bx
    if abs(den) < 1e-9 * max(1.0, math.hypot(ax, ay) * math.hypot(bx, by)):
        return None
    dx, dy = p[3][0] - p[0][0], p[3][1] - p[0][1]
    u, v = (dx * by - dy * bx) / den, (dx * ay - dy * ax) / den
    if u <= 1e-6 or v <= 1e-6:
        return None
    return (p[0][0] + ax * u, p[0][1] + ay * u), 1 / u, 1 / v


def balance(contours: list, picks=None) -> tuple:
    out, done = [], 0
    for ci, c in enumerate(contours):
        parts, offs = spans(c), {}
        for k in _chosen(c, ci, picks, lambda sp: len(sp[1]) == 2):
            p = cubic(c, parts[k])
            found = p and crossing(p)
            if not found or abs(found[1] - found[2]) < 1e-3:
                continue
            x, a, b = found
            t = min(1.0, (a + b) / 2)
            offs[k] = [point(*_toward(p[0], x, t)), point(*_toward(p[3], x, t))]
        done += len(offs)
        out.append(rebuilt(c, offs) if offs else [dict(p) for p in c])
    return out, done


def slide(contours: list, pick: tuple, t: float, forward: bool = True) -> list:
    ci, i = pick
    c = contours[ci]
    parts = spans(c)
    into = next((k for k, sp in enumerate(parts) if sp[2] == i), None)
    away = next((k for k, sp in enumerate(parts) if sp[0] == i), None)
    if into is None or away is None or into == away:
        return [[dict(p) for p in x] for x in contours]
    along, other = (away, into) if forward else (into, away)
    path, rest = cubic(c, parts[along]), cubic(c, parts[other])
    if path is None or rest is None:
        return [[dict(p) for p in x] for x in contours]
    if not forward:
        path, rest = path[::-1], rest[::-1]
    near, far = _split(*path, max(0.02, min(0.98, t)))
    here = near[3]
    offs = {}
    if not straight(parts[along]):
        kept = [far[1], far[2]]
        offs[along] = [point(*q) for q in (kept if forward else kept[::-1])]
    if not c[i].get("smooth"):
        if not straight(parts[other]):
            dx, dy = here[0] - path[0][0], here[1] - path[0][1]
            moved = [rest[1], (rest[2][0] + dx, rest[2][1] + dy)]
            offs[other] = [point(*q) for q in (moved if forward else moved[::-1])]
    elif not (straight(parts[along]) and straight(parts[other])):
        samples = [_bez(rest, k / STEPS) for k in range(STEPS + 1)] + [_bez(near, k / STEPS) for k in range(1, STEPS + 1)]
        b = fit(samples, tangents(rest)[0], tangents(near)[1])
        offs[other] = [point(*q) for q in ((b[1], b[2]) if forward else (b[2], b[1]))]
    fresh = rebuilt(c, offs, {i: {**c[i], "x": _r(here[0]), "y": _r(here[1])}})
    return [fresh if k == ci else [dict(p) for p in x] for k, x in enumerate(contours)]


def split_at(contour: list, k: int, t: float, smooth: bool = True) -> list:
    span = spans(contour)[k]
    p = cubic(contour, span)
    if p is None:
        return [dict(q) for q in contour]
    a, b = _split(*p, t)
    if straight(span):
        new = [point(*a[3], type="line")]
    else:
        new = [point(*a[1]), point(*a[2]), point(*a[3], type="curve", smooth=smooth), point(*b[1]), point(*b[2])]
    return rebuilt(contour, {k: new})


def collapse(contour: list, k: int, to_end: bool = True) -> list:
    parts = spans(contour)
    out = [dict(p) for p in contour]
    if len(parts) < 3 or not 0 <= k < len(parts):
        return out
    s, offs, e = parts[k]
    stay, gone, side = (e, s, -1) if to_end else (s, e, 1)
    n = len(out)
    j = (gone + side) % n
    if not out[j].get("type"):
        out[j] = point(out[j]["x"] + out[stay]["x"] - out[gone]["x"], out[j]["y"] + out[stay]["y"] - out[gone]["y"])
    held = out[stay]
    fresh = [p for i, p in enumerate(out) if i not in (gone, *offs)]
    if not closed(contour):
        fresh[0]["type"] = "move"
    typed(fresh, closed(contour))
    at = next(i for i, p in enumerate(fresh) if p is held)
    held.pop("smooth", None)
    if (contour[s].get("smooth") or contour[e].get("smooth")) and _straight_through(fresh, at):
        held["smooth"] = True
    return fresh


def drop(contour: list, i: int) -> list:
    parts = spans(contour)
    into = next((k for k, sp in enumerate(parts) if sp[2] == i), None)
    away = next((k for k, sp in enumerate(parts) if sp[0] == i), None)
    if into is None or away is None or into == away or len(parts) < 3:
        return [dict(p) for p in contour]
    a, b = cubic(contour, parts[into]), cubic(contour, parts[away])
    gone = {i, *parts[into][1], *parts[away][1]}
    if a is None or b is None or straight(parts[into]) and straight(parts[away]):
        middle = []
    else:
        samples = [_bez(a, k / STEPS) for k in range(STEPS + 1)] + [_bez(b, k / STEPS) for k in range(1, STEPS + 1)]
        f = fit(samples, tangents(a)[0], tangents(b)[1])
        middle = [point(*f[1]), point(*f[2])]
    out, put = [], False
    end = parts[away][2]
    for j, p in enumerate(contour):
        if j == end and not put:
            out += middle
            put = True
        if j not in gone:
            out.append(dict(p))
    return typed(out, closed(contour))
