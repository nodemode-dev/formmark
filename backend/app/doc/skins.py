import copy
import math
import re

from fontTools.pens.basePen import decomposeQuadraticSegment, decomposeSuperBezierSegment

from app.doc import outline
from app.doc.model import ModelError

CAPS = ("round", "butt", "square")
JOINS = ("round", "miter", "bevel")
PER_MASTER = ("width", "angle", "contrast")
NAME = re.compile(r"^[A-Za-z0-9_.\- ]{1,40}$")
MITER = 4.0
SKINS_MAX = 64
EPS = 1e-9


def default_skin(name: str) -> dict:
    return {"name": name, "width": 80, "angle": 30, "contrast": 0, "cap": "round", "join": "round", "profile": [[0, 1], [1, 1]], "masters": {}}


def _float(v, what: str, lo: float, hi: float) -> float:
    try:
        f = float(v)
    except (TypeError, ValueError):
        raise ModelError("A skin's %s is a number." % what) from None
    if not math.isfinite(f) or not lo <= f <= hi:
        raise ModelError("A skin's %s is from %g to %g." % (what, lo, hi))
    return outline._num(round(f, 4))


def clean_profile(given) -> list:
    if isinstance(given, str):
        pairs = []
        for part in re.split(r"[,;]\s*", given.strip()):
            if not part.strip():
                continue
            bits = re.split(r"[:=\s]+", part.strip())
            if len(bits) != 2:
                raise ModelError("A width profile is position:factor pairs like 0:0.4, 0.5:1, 1:0.4.")
            pairs.append(bits)
        given = pairs
    out = []
    for item in given or []:
        if not isinstance(item, (list, tuple)) or len(item) != 2:
            raise ModelError("A width profile is a list of [position, factor] pairs.")
        out.append([_float(item[0], "profile position", 0, 1), _float(item[1], "profile factor", 0, 4)])
    out.sort(key=lambda p: p[0])
    if len(out) > 32:
        raise ModelError("A width profile has at most 32 points.")
    return out or [[0, 1], [1, 1]]


def clean_values(given: dict) -> dict:
    out = {}
    if "width" in given:
        out["width"] = _float(given["width"], "width", 0.5, 4000)
    if "angle" in given:
        out["angle"] = _float(given["angle"], "nib angle", -360, 360)
    if "contrast" in given:
        out["contrast"] = _float(given["contrast"], "contrast", 0, 0.95)
    return out


def clean_skin(x) -> dict | None:
    if not isinstance(x, dict) or not NAME.match(str(x.get("name") or "").strip()):
        return None
    out = default_skin(str(x["name"]).strip())
    try:
        out.update(clean_values(x))
        if x.get("cap") in CAPS:
            out["cap"] = x["cap"]
        if x.get("join") in JOINS:
            out["join"] = x["join"]
        out["profile"] = clean_profile(x.get("profile"))
        out["masters"] = {str(k)[:63]: clean_values(v) for k, v in (x.get("masters") or {}).items() if isinstance(v, dict) and clean_values(v)}
    except ModelError:
        return None
    return out


def find(project: dict, name: str) -> dict | None:
    return next((s for s in project.get("skins") or [] if s["name"] == name), None)


def params(skin: dict, master: str | None) -> dict:
    out = {k: skin[k] for k in ("width", "angle", "contrast", "cap", "join", "profile")}
    if master is not None:
        out.update((skin.get("masters") or {}).get(master) or {})
    return out


def _profile_at(profile: list, s: float) -> float:
    if s <= profile[0][0]:
        return float(profile[0][1])
    for (t0, f0), (t1, f1) in zip(profile, profile[1:]):
        if t0 <= s <= t1:
            u = (s - t0) / (t1 - t0) if t1 > t0 else 0
            return float(f0) + (float(f1) - float(f0)) * u * u * (3 - 2 * u)
    return float(profile[-1][1])


def _trivial(profile: list) -> bool:
    return all(abs(float(f) - 1) < 1e-9 for _, f in profile)


def _pieces(contour: list) -> tuple:
    from app.doc import paths

    segs, closed = paths._segments(contour)
    out = []
    for s, offs, e in segs:
        a, b = (float(s["x"]), float(s["y"])), (float(e["x"]), float(e["y"]))
        sm = bool(s.get("smooth"))
        pts = [(float(o["x"]), float(o["y"])) for o in offs] + [b]
        if not offs:
            out.append(("line", [a, b], sm))
            continue
        if e.get("type") == "qcurve" or len(offs) == 1:
            cur = a
            for i, (q1, q2) in enumerate(decomposeQuadraticSegment(pts)):
                c1 = (cur[0] + 2 / 3 * (q1[0] - cur[0]), cur[1] + 2 / 3 * (q1[1] - cur[1]))
                c2 = (q2[0] + 2 / 3 * (q1[0] - q2[0]), q2[1] + 2 / 3 * (q1[1] - q2[1]))
                out.append(("curve", [cur, c1, c2, q2], sm if i == 0 else True))
                cur = q2
            continue
        if len(offs) == 2:
            out.append(("curve", [a] + pts, sm))
            continue
        cur = a
        for i, (c1, c2, c3) in enumerate(decomposeSuperBezierSegment(pts)):
            out.append(("curve", [cur, c1, c2, c3], sm if i == 0 else True))
            cur = c3
    return out, closed


def _point(piece, t: float) -> tuple:
    p = piece[1]
    if piece[0] == "line":
        return (p[0][0] + (p[1][0] - p[0][0]) * t, p[0][1] + (p[1][1] - p[0][1]) * t)
    u = 1 - t
    return (u ** 3 * p[0][0] + 3 * u * u * t * p[1][0] + 3 * u * t * t * p[2][0] + t ** 3 * p[3][0],
            u ** 3 * p[0][1] + 3 * u * u * t * p[1][1] + 3 * u * t * t * p[2][1] + t ** 3 * p[3][1])


def _tangent(piece, t: float) -> tuple:
    p = piece[1]
    if piece[0] == "line":
        d = (p[1][0] - p[0][0], p[1][1] - p[0][1])
    else:
        u = 1 - t
        d = (3 * u * u * (p[1][0] - p[0][0]) + 6 * u * t * (p[2][0] - p[1][0]) + 3 * t * t * (p[3][0] - p[2][0]),
             3 * u * u * (p[1][1] - p[0][1]) + 6 * u * t * (p[2][1] - p[1][1]) + 3 * t * t * (p[3][1] - p[2][1]))
        if math.hypot(*d) < 1e-6:
            q = p[2] if t < 0.5 else p[1]
            r = p[0] if t < 0.5 else p[3]
            d = (q[0] - r[0], q[1] - r[1]) if t < 0.5 else (r[0] - q[0], r[1] - q[1])
            if math.hypot(*d) < 1e-6:
                d = (p[3][0] - p[0][0], p[3][1] - p[0][1])
    n = math.hypot(*d)
    return (d[0] / n, d[1] / n) if n > EPS else (1.0, 0.0)


def _length(piece) -> float:
    if piece[0] == "line":
        return math.dist(piece[1][0], piece[1][1])
    pts = [_point(piece, k / 24) for k in range(25)]
    return sum(math.dist(a, b) for a, b in zip(pts, pts[1:]))


class Nib:
    def __init__(self, p: dict) -> None:
        self.a = float(p["width"]) / 2
        self.b = self.a * (1 - float(p.get("contrast", 0)))
        ang = math.radians(float(p.get("angle", 0)))
        self.c, self.s = math.cos(ang), math.sin(ang)

    def at(self, phi: float, f: float) -> tuple:
        x, y = self.a * f * math.cos(phi), self.b * f * math.sin(phi)
        return (self.c * x - self.s * y, self.s * x + self.c * y)

    def phi(self, n: tuple) -> float:
        nx = self.c * n[0] + self.s * n[1]
        ny = -self.s * n[0] + self.c * n[1]
        return math.atan2(self.b * ny, self.a * nx)

    def support(self, n: tuple, f: float) -> tuple:
        return self.at(self.phi(n), f)


def _left(t: tuple) -> tuple:
    return (-t[1], t[0])


def _add(a, b, k=1.0):
    return (a[0] + k * b[0], a[1] + k * b[1])


def _fit(fn, t0: float, t1: float) -> tuple:
    o0, o3 = fn(t0), fn(t1)
    h = (t1 - t0) * 1e-3
    d0 = _add(fn(t0 + h), o0, -1)
    d3 = _add(o3, fn(t1 - h), -1)
    n0, n3 = math.hypot(*d0), math.hypot(*d3)
    chord = math.dist(o0, o3)
    if chord < 1e-6 or n0 < EPS or n3 < EPS:
        return ("C", o0, o0, o3, o3)
    T0, T3 = (d0[0] / n0, d0[1] / n0), (d3[0] / n3, d3[1] / n3)
    samples = [fn(t0 + (t1 - t0) * k / 12) for k in range(13)]
    lens = [0.0]
    for a, b in zip(samples, samples[1:]):
        lens.append(lens[-1] + math.dist(a, b))
    total = lens[-1] or 1.0
    a11 = a12 = a22 = r1 = r2 = 0.0
    for q, L in zip(samples, lens):
        u = L / total
        b0, b1, b2, b3 = (1 - u) ** 3, 3 * (1 - u) ** 2 * u, 3 * (1 - u) * u * u, u ** 3
        base = (o0[0] * (b0 + b1) + o3[0] * (b2 + b3), o0[1] * (b0 + b1) + o3[1] * (b2 + b3))
        r = (q[0] - base[0], q[1] - base[1])
        dot = T0[0] * T3[0] + T0[1] * T3[1]
        a11 += b1 * b1
        a12 -= b1 * b2 * dot
        a22 += b2 * b2
        r1 += b1 * (r[0] * T0[0] + r[1] * T0[1])
        r2 -= b2 * (r[0] * T3[0] + r[1] * T3[1])
    det = a11 * a22 - a12 * a12
    alpha = beta = chord / 3
    if abs(det) > 1e-12:
        aa, bb = (r1 * a22 - a12 * r2) / det, (a11 * r2 - a12 * r1) / det
        if 0 < aa < chord * 3 and 0 < bb < chord * 3:
            alpha, beta = aa, bb
    return ("C", o0, _add(o0, T0, alpha), _add(o3, T3, -beta), o3)


def _arc(nib: Nib, centre: tuple, phi0: float, phi1: float, f: float) -> list:
    out = []
    step = (phi1 - phi0) / 2
    k = 4 / 3 * math.tan(step / 4)
    for i in range(2):
        a0, a1 = phi0 + step * i, phi0 + step * (i + 1)
        p0 = (math.cos(a0), math.sin(a0))
        p3 = (math.cos(a1), math.sin(a1))
        c1 = (p0[0] - k * p0[1], p0[1] + k * p0[0])
        c2 = (p3[0] + k * p3[1], p3[1] - k * p3[0])
        pts = []
        for q in (p0, c1, c2, p3):
            x, y = nib.a * f * q[0], nib.b * f * q[1]
            pts.append((centre[0] + nib.c * x - nib.s * y, centre[1] + nib.s * x + nib.c * y))
        out.append(("C", *pts))
    return out


def _straight(a: tuple, b: tuple) -> tuple:
    return ("C", a, (a[0] + (b[0] - a[0]) / 3, a[1] + (b[1] - a[1]) / 3), (a[0] + 2 * (b[0] - a[0]) / 3, a[1] + 2 * (b[1] - a[1]) / 3), b)


def _short(phi0: float, phi1: float) -> float:
    d = (phi1 - phi0) % (2 * math.pi)
    return phi1 if d <= math.pi else phi0 + d - 2 * math.pi


def _join(nib: Nib, kind: str, P: tuple, T1: tuple, T2: tuple, f: float, side: int) -> list:
    n1, n2 = _left(T1), _left(T2)
    if side < 0:
        n1, n2 = (-n1[0], -n1[1]), (-n2[0], -n2[1])
    A = _add(P, nib.support(n1, f))
    B = _add(P, nib.support(n2, f))
    cross = T1[0] * T2[1] - T1[1] * T2[0]
    inner = (cross > 0) == (side > 0)
    if kind == "round":
        if inner:
            return [_straight(A, P), _straight(P, B)]
        p0 = nib.phi(n1)
        return _arc(nib, P, p0, _short(p0, nib.phi(n2)), f)
    if inner:
        return [("L", A, P), ("L", P, B)]
    mid = ((A[0] + B[0]) / 2, (A[1] + B[1]) / 2)
    if kind == "miter":
        den = T1[0] * T2[1] - T1[1] * T2[0]
        if abs(den) > 1e-9:
            k = ((B[0] - A[0]) * T2[1] - (B[1] - A[1]) * T2[0]) / den
            M = _add(A, T1, k)
            if k > 0 and math.dist(M, P) <= MITER * max(nib.a, nib.b) * max(f, 1e-6):
                mid = M
    return [("L", A, mid), ("L", mid, B)]


def _cap(nib: Nib, kind: str, P: tuple, T: tuple, f: float, start: bool) -> list:
    n = _left(T)
    d = (-T[0], -T[1]) if start else T
    back = (-n[0], -n[1])
    A, B = (_add(P, nib.support(n, f)), _add(P, nib.support(back, f))) if start else (_add(P, nib.support(back, f)), _add(P, nib.support(n, f)))
    if kind == "butt":
        return [("L", A, B)]
    if kind == "square":
        h = abs(nib.support(T, f)[0] * T[0] + nib.support(T, f)[1] * T[1])
        A2, B2 = _add(A, d, h), _add(B, d, h)
        return [("L", A, A2), ("L", A2, B2), ("L", B2, B)]
    p0 = nib.phi((n[0], n[1]) if start else (-n[0], -n[1]))
    mid = _add(P, nib.at(p0 + math.pi / 2, f))
    sign = 1 if (mid[0] - P[0]) * d[0] + (mid[1] - P[1]) * d[1] >= 0 else -1
    return _arc(nib, P, p0, p0 + sign * math.pi, f)


def _side(pieces: list, closed: bool, nib: Nib, p: dict, side: int, lengths: list, total: float) -> list:
    profile = p["profile"]
    straight = _trivial(profile)
    segs = []
    run = 0.0
    for i, piece in enumerate(pieces):
        L = lengths[i]
        s0 = run

        def fn(t, piece=piece, s0=s0, L=L):
            T = _tangent(piece, t)
            n = _left(T) if side > 0 else (T[1], -T[0])
            f = _profile_at(profile, (s0 + L * t) / total) if total > 0 else 1.0
            return _add(_point(piece, t), nib.support(n, f))

        if i > 0 or closed:
            prev = pieces[i - 1]
            if not piece[2]:
                f = _profile_at(profile, s0 / total) if total > 0 else 1.0
                segs += _join(nib, p["join"], piece[1][0], _tangent(prev, 1.0), _tangent(piece, 0.0), f, side)
        if piece[0] == "line" and straight:
            segs.append(("L", fn(0.0), fn(1.0)))
        else:
            n = 2 if straight else 4
            segs += [_fit(fn, k / n, (k + 1) / n) for k in range(n)]
        run += L
    return segs


def _reverse(segs: list) -> list:
    return [(s[0], *reversed(s[1:])) for s in reversed(segs)]


def _points(segs: list) -> list:
    out = []
    for s in segs:
        if s[0] == "L":
            out.append({"x": s[2][0], "y": s[2][1], "type": "line"})
        else:
            out += [{"x": s[2][0], "y": s[2][1]}, {"x": s[3][0], "y": s[3][1]}, {"x": s[4][0], "y": s[4][1], "type": "curve"}]
    for q in out:
        q["x"] = outline._num(round(q["x"], 2))
        q["y"] = outline._num(round(q["y"], 2))
    return out


def expand_contour(contour: list, p: dict) -> list:
    pieces, closed = _pieces(contour)
    pieces = [q for q in pieces if q[0] != "line" or math.dist(*q[1]) > 1e-6]
    if not pieces:
        return []
    nib = Nib(p)
    lengths = [_length(q) for q in pieces]
    total = sum(lengths)
    right = _side(pieces, closed, nib, p, -1, lengths, total)
    left = _side(pieces, closed, nib, p, 1, lengths, total)
    if closed:
        return [_points(right), _points(_reverse(left))]
    f0 = _profile_at(p["profile"], 0.0)
    f1 = _profile_at(p["profile"], 1.0)
    end = _cap(nib, p["cap"], pieces[-1][1][-1], _tangent(pieces[-1], 1.0), f1, False)
    start = _cap(nib, p["cap"], pieces[0][1][0], _tangent(pieces[0], 0.0), f0, True)
    return [_points(right + end + _reverse(left) + start)]


def outline_for(project: dict, g: dict, master: str | None) -> list:
    out = []
    contours = g.get("contours", [])
    for s in g.get("skins") or []:
        i = s.get("contour")
        skin = find(project, s.get("skin"))
        if skin is None or not isinstance(i, int) or not 0 <= i < len(contours):
            continue
        out += expand_contour(outline.to_cubic({"contours": [contours[i]]})["contours"][0], params(skin, master))
    return out


def refresh(project: dict, g: dict, master: str | None) -> dict:
    if not g.get("skins"):
        if "skinOutline" in g or any("skinOutline" in lm for lm in g.get("localMasters") or []):
            g = dict(g)
            g.pop("skinOutline", None)
            if g.get("localMasters"):
                g["localMasters"] = [{k: v for k, v in lm.items() if k != "skinOutline"} for lm in g["localMasters"]]
        return g
    g = dict(g)
    count = len(g.get("contours", []))
    g["skins"] = [s for s in g["skins"] if isinstance(s.get("contour"), int) and 0 <= s["contour"] < count]
    if not g["skins"]:
        g.pop("skins")
        return refresh(project, g, master)
    g["skinOutline"] = outline_for(project, g, master)
    if g.get("localMasters"):
        g["localMasters"] = [dict(lm, skins=g["skins"], skinOutline=outline_for(project, dict(lm, skins=g["skins"]), master)) for lm in g["localMasters"]]
        for lm in g["localMasters"]:
            lm.pop("skins", None)
    return g


def refresh_all(project: dict) -> None:
    if not project.get("skins") and not any(g.get("skins") for m in project["masters"] for g in m["glyphs"].values()):
        return
    for m in project["masters"]:
        for n, g in list(m["glyphs"].items()):
            if g.get("skins") or "skinOutline" in g:
                m["glyphs"][n] = refresh(project, g, m["name"])


def follow(doc, touched) -> None:
    data = doc.data
    if not data:
        return
    everything = any(tuple(p[:1]) == ("skins",) or p == () for p in touched)
    todo: dict = {}
    for path in touched:
        if len(path) >= 4 and path[0] == "masters" and path[2] == "glyphs" and isinstance(path[1], int):
            todo.setdefault(path[1], set()).add(path[3])
        elif len(path) == 3 and path[0] == "masters" and path[2] == "glyphs" and isinstance(path[1], int):
            todo.setdefault(path[1], set()).update(data["masters"][path[1]]["glyphs"] if path[1] < len(data["masters"]) else ())
    if everything:
        for i, m in enumerate(data["masters"]):
            todo.setdefault(i, set()).update(n for n, g in m["glyphs"].items() if g.get("skins") or "skinOutline" in g)
    for i, names in todo.items():
        if i >= len(data["masters"]):
            continue
        m = data["masters"][i]
        for n in names:
            g = m["glyphs"].get(n)
            if g is None or not (g.get("skins") or "skinOutline" in g):
                continue
            fresh = refresh(data, g, m["name"])
            if fresh != g:
                doc.set(("masters", i, "glyphs", n), copy.deepcopy(fresh))


def remap(old: list, new: list, skins: list) -> list:
    if not skins:
        return []
    if len(old) == len(new):
        return [s for s in skins if s["contour"] < len(new)]
    out = []
    taken = set()
    for s in skins:
        i = s["contour"]
        if i >= len(old):
            continue
        mine = {(p["x"], p["y"]) for p in old[i]}
        best, score = None, 0
        for j, c in enumerate(new):
            if j in taken or not c:
                continue
            k = len(mine & {(p["x"], p["y"]) for p in c})
            if k > score:
                best, score = j, k
        if best is not None:
            taken.add(best)
            out.append({"contour": best, "skin": s["skin"]})
    return sorted(out, key=lambda s: s["contour"])
