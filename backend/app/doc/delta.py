import copy
import math
import statistics

from app.doc import interp, outline, stems
from app.doc.model import ModelError

KEEPS = ("vertical", "horizontal", "both")
ORIGINS = ("origin", "center", "bottom")
STEPS = 14
TOLERANCE = 0.05
REACH = 1.0


def measure(glyph: dict, glyphs: dict, upm: float, contours: list | None = None) -> dict:
    g = glyph if contours is None else {"contours": [glyph["contours"][i] for i in contours if i < len(glyph.get("contours", []))], "components": []}
    found = stems.glyph_stems(g, glyphs, upm)
    out = {}
    for d in ("v", "h"):
        widths = [s["width"] for s in found if s["dir"] == d]
        out[d] = round(statistics.median(widths), 2) if widths else None
    return out


def parse_targets(text: str, count: int) -> list:
    words = [w.strip() for w in str(text or "").replace(";", ",").split(",") if w.strip()]
    if not words:
        return [None] * count
    if len(words) not in (1, count):
        raise ModelError("Give one stem target for every master, or one for all of them (%d masters)." % count)
    out = []
    for w in words:
        try:
            out.append(("%", float(w[:-1]) / 100) if w.endswith("%") else ("=", float(w)))
        except ValueError:
            raise ModelError("A stem target is a number of units like 80, or a percentage of the source's stem like 90%%; %s is neither." % w) from None
    return out * count if len(out) == 1 else out


def _target(spec, source):
    if spec is None:
        return source
    if source is None and spec[0] == "%":
        return None
    return source * spec[1] if spec[0] == "%" else spec[1]


def default_axes(project: dict, need: int) -> list[str]:
    axes = project["axes"]
    weight = [a["name"] for a in axes if a["tag"] == "wght"]
    rest = [a["name"] for a in axes if a["tag"] != "wght"]
    return (weight + rest)[:max(need, 1)]


def _solve(a: list[list[float]], b: list[float]) -> list[float] | None:
    n = len(b)
    m = [row[:] + [b[i]] for i, row in enumerate(a)]
    for c in range(n):
        p = max(range(c, n), key=lambda r: abs(m[r][c]))
        if abs(m[p][c]) < 1e-12:
            return None
        m[c], m[p] = m[p], m[c]
        for r in range(n):
            if r != c:
                f = m[r][c] / m[c][c]
                m[r] = [x - f * y for x, y in zip(m[r], m[c])]
    return [m[i][n] / m[i][i] for i in range(n)]


def _step(jac: list[list[float]], res: list[float]) -> list[float] | None:
    rows, cols = len(jac), len(jac[0])
    if rows == cols:
        return _solve(jac, [-r for r in res])
    if rows < cols:
        jjt = [[sum(jac[i][k] * jac[j][k] for k in range(cols)) for j in range(rows)] for i in range(rows)]
        y = _solve(jjt, [-r for r in res])
        return None if y is None else [sum(jac[i][k] * y[i] for i in range(rows)) for k in range(cols)]
    jtj = [[sum(jac[k][i] * jac[k][j] for k in range(rows)) for j in range(cols)] for i in range(cols)]
    return _solve(jtj, [-sum(jac[k][i] * res[k] for k in range(rows)) for i in range(cols)])


class Plan:
    def __init__(self, project: dict, name: str, sx: float, sy: float, angle: float, keep: str, axes: list[str] | None,
                 stem_v: str = "", stem_h: str = "", contours: list | None = None, origin: str = "") -> None:
        if keep not in KEEPS:
            raise ModelError("keep is vertical, horizontal or both.")
        if not (0.05 <= sx <= 20 and 0.05 <= sy <= 20):
            raise ModelError("Scales are between 5 and 2000 percent.")
        if not -60 <= angle <= 60:
            raise ModelError("The slant is between -60 and 60 degrees.")
        if not project["axes"] or len(project["masters"]) < 2:
            raise ModelError("A delta transform keeps stems by moving between masters, and this font has %s. Add a second master on a weight axis (Font > Masters) and try again." % (
                "one master and no axis" if len(project["masters"]) < 2 else "masters but no axis"))
        self.project, self.name = project, name
        self.sx, self.sy, self.angle, self.keep = float(sx), float(sy), float(angle), keep
        self.contours = contours
        self.origin = origin or ("center" if contours is not None else "origin")
        if self.origin not in ORIGINS:
            raise ModelError("origin is origin, center or bottom.")
        self.need = ["v", "h"] if keep == "both" else ["v" if keep == "vertical" else "h"]
        known = {a["name"]: a for a in project["axes"]}
        self.axes = list(axes) if axes else default_axes(project, len(self.need))
        for a in self.axes:
            if a not in known:
                raise ModelError("There is no axis %s; the font has %s." % (a, ", ".join(known)))
        self.known = known
        n = len(project["masters"])
        self.tv, self.th = parse_targets(stem_v, n), parse_targets(stem_h, n)
        self.cos = math.cos(math.radians(self.angle))

    def _span(self, axis: str) -> tuple:
        lo, _, hi = interp.triples(self.project)[axis]
        return lo, hi, max(hi - lo, 1e-6)

    def _glyph(self, loc: dict) -> dict:
        self._at = loc
        return interp.instance_glyph(self.project, self.name, loc, design_coords=True)

    def _bases(self, name: str, glyphs: dict, seen: set) -> None:
        for c in glyphs.get(name, {}).get("components", []):
            if c["base"] not in seen and c["base"] in glyphs:
                seen.add(c["base"])
                self._bases(c["base"], glyphs, seen)

    def _stems(self, g: dict, glyphs: dict, upm: float) -> dict:
        loc = getattr(self, "_at", None)
        if loc is not None and g.get("components"):
            bases: set = set()
            self._bases(self.name, glyphs, bases)
            glyphs = dict(glyphs)
            for b in bases:
                try:
                    glyphs[b] = interp.instance_glyph(self.project, b, loc, design_coords=True)
                except ModelError:
                    pass
        return measure(g, glyphs, upm, self.contours)

    def master(self, i: int) -> dict:
        m = self.project["masters"][i]
        glyphs, upm = m["glyphs"], float(m["info"].get("unitsPerEm", 1000))
        src = glyphs[self.name]
        self._at = None
        before = self._stems(src, glyphs, upm)
        want = {"v": _target(self.tv[i], before["v"]), "h": _target(self.th[i], before["h"])}
        goal = {"v": None if want["v"] is None else want["v"] / (self.sx * self.cos), "h": None if want["h"] is None else want["h"] / self.sy}
        for d in self.need:
            if goal[d] is None:
                raise ModelError("%s has no %s stems FormMark can measure in %s, so there is nothing to keep; choose keep %s." % (
                    self.name, "vertical" if d == "v" else "horizontal", m["name"], "horizontal" if d == "v" else "vertical"))
        loc = interp.default_location(self.project)
        loc.update(m["location"])
        free = self.axes[:]
        notes = []
        solve_for = self.need if len(free) >= len(self.need) else self.need[:1]
        if len(free) < len(self.need):
            notes.append("short")
        x = [float(loc[a]) for a in free]
        spans = [self._span(a) for a in free]

        def at(vals):
            place = dict(loc)
            place.update(dict(zip(free, vals)))
            g = self._glyph(place)
            return g, self._stems(g, glyphs, upm)

        g, got = at(x)
        for _ in range(STEPS):
            res = []
            for d in solve_for:
                if got[d] is None:
                    raise ModelError("The %s stems of %s could not be measured between the masters." % ("vertical" if d == "v" else "horizontal", self.name))
                res.append(got[d] - goal[d])
            if max(abs(r) for r in res) < TOLERANCE:
                break
            jac = [[0.0] * len(free) for _ in solve_for]
            for k, (lo, hi, span) in enumerate(spans):
                h = span * 0.02
                probe = x[:]
                probe[k] += h
                _, s2 = at(probe)
                for r, d in enumerate(solve_for):
                    if s2[d] is None:
                        raise ModelError("The stems of %s could not be measured near %s." % (self.name, ", ".join("%s %g" % (a, round(v, 1)) for a, v in zip(free, probe))))
                    jac[r][k] = (s2[d] - got[d]) / h
            step = _step(jac, res)
            if step is None or all(abs(s) < 1e-9 for s in step):
                raise ModelError("Moving along %s does not change the stems of %s, so they cannot be kept; the masters need different weights." % (", ".join(free), self.name))
            x = [v + s for v, s in zip(x, step)]
            for k, (lo, hi, span) in enumerate(spans):
                if not lo - span * REACH <= x[k] <= hi + span * REACH:
                    raise ModelError("Keeping the stems of %s in %s needs %s at %g, too far beyond the masters (%g to %g) to extrapolate well. Use a smaller change or add a master." % (
                        self.name, m["name"], free[k], round(x[k], 1), lo, hi))
            g, got = at(x)
        result_stems_pre = got
        if "short" in notes and len(self.need) == 2:
            other = self.need[1]
            if got[other] is not None and goal[other] is not None and abs(got[other] - goal[other]) * (self.sy if other == "h" else self.sx * self.cos) > max(1.0, 0.02 * want[other]):
                raise ModelError(
                    "Keeping both vertical and horizontal stems needs two independent axes, such as weight and contrast (or width), and %s has only %s free to move. With %s alone the vertical stems stay at %g but the horizontal stems become %g instead of %g. Keep vertical stems only, or add masters on a second axis." % (
                        self.project["name"], ", ".join(free), ", ".join(free), round(want["v"], 1),
                        round(got["h"] * self.sy, 1), round(want["h"], 1)))
            notes = ["One axis kept both stem directions, because this font's contrast stays the same along %s." % ", ".join(free)]
        else:
            notes = []
        out = self._place(g, src, i)
        after = self._stems(out, glyphs, upm)
        location = {a: round(v, 2) for a, v in zip(free, x)}
        lo_hi = {a: (s[0], s[1]) for a, s in zip(free, spans)}
        far = [a for a, v in location.items() if v < lo_hi[a][0] or v > lo_hi[a][1]]
        if far:
            notes.append("Extrapolated beyond the masters on %s." % ", ".join(far))
        return {"master": m["name"], "glyph": out, "location": location, "before": before, "target": {k: None if v is None else round(v, 2) for k, v in want.items()},
                "interpolated": result_stems_pre, "after": after,
                "afterPerpendicular": None if after["v"] is None else round(after["v"] * self.cos, 2), "notes": notes}

    def matrix(self) -> list:
        t = math.tan(math.radians(self.angle))
        return [self.sx, 0.0, t * self.sy, self.sy]

    def _pivot(self, src: dict) -> tuple:
        if self.origin == "origin":
            return 0.0, 0.0
        cs = src.get("contours", [])
        pts = [p for i, c in enumerate(cs) if self.contours is None or i in self.contours for p in c]
        if not pts:
            return 0.0, 0.0
        xs, ys = [p["x"] for p in pts], [p["y"] for p in pts]
        cx = (min(xs) + max(xs)) / 2
        return (cx, (min(ys) + max(ys)) / 2) if self.origin == "center" else (cx, min(ys))

    def _place(self, g: dict, src: dict, i: int) -> dict:
        a, b, c, d = self.matrix()
        px, py = self._pivot(src)

        def tx(x, y):
            dx, dy = x - px, y - py
            return outline._num(round(px + a * dx + c * dy, 2)), outline._num(round(py + b * dx + d * dy, 2))

        out = copy.deepcopy(src)
        moved = []
        for ci, cont in enumerate(g.get("contours", [])):
            if self.contours is not None and ci not in self.contours:
                moved.append(copy.deepcopy(src["contours"][ci]))
                continue
            nc = []
            for p in cont:
                q = dict(p)
                q["x"], q["y"] = tx(p["x"], p["y"])
                nc.append(q)
            moved.append(nc)
        out["contours"] = moved
        if self.contours is None:
            comps = []
            for comp in g.get("components", []):
                t = list(comp.get("transform") or outline.IDENTITY)
                ox, oy = tx(t[4], t[5])
                comps.append({**comp, "transform": [outline._num(round(v, 5)) for v in (a * t[0] + c * t[1], b * t[0] + d * t[1], a * t[2] + c * t[3], b * t[2] + d * t[3])] + [ox, oy]})
            out["components"] = comps
            out["anchors"] = [{**an, "x": tx(an["x"], an["y"])[0], "y": tx(an["x"], an["y"])[1]} for an in g.get("anchors", [])]
            if self.origin == "origin":
                out["width"] = outline._num(round(float(g.get("width", 0)) * self.sx))
        return out
