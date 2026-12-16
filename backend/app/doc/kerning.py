import math
import unicodedata

from fontTools.pens.basePen import BasePen

from app.doc import outline

FIRST = "public.kern1."
SECOND = "public.kern2."
RTL = ("R", "AL")


def is_group(name: str) -> bool:
    return name.startswith(FIRST) or name.startswith(SECOND)


def group_name(side: str, short: str) -> str:
    return (FIRST if side == "right" else SECOND) + short


def short(name: str) -> str:
    return name[len(FIRST):] if is_group(name) else name


def side_of(name: str) -> str:
    return "right" if name.startswith(FIRST) else "left" if name.startswith(SECOND) else ""


def glyph_groups(groups: dict) -> dict:
    out: dict = {}
    for g, members in groups.items():
        if not is_group(g):
            continue
        key = "right" if g.startswith(FIRST) else "left"
        for m in members:
            out.setdefault(m, {})[key] = g
    return out


def resolve(kerning: dict, of_glyph: dict, left: str, right: str) -> tuple:
    lg = of_glyph.get(left, {}).get("right")
    rg = of_glyph.get(right, {}).get("left")
    for a, b, source in ((left, right, "glyphs"), (left, rg, "exception"), (lg, right, "exception"), (lg, rg, "groups")):
        if a and b and b in kerning.get(a, {}):
            return kerning[a][b], source, a, b
    return 0, "", lg or left, rg or right


def direction(glyph: dict) -> str:
    for u in glyph.get("unicodes", []):
        return "rtl" if unicodedata.bidirectional(chr(u)) in RTL else "ltr"
    return ""


def direction_of(name: str, glyphs: dict, groups: dict | None = None, depth: int = 0) -> str:
    if is_group(name):
        for m in (groups or {}).get(name, []):
            d = direction_of(m, glyphs, groups, depth + 1)
            if d:
                return d
        return ""
    g = glyphs.get(name)
    found = direction(g) if g else ""
    if found or depth > 4:
        return found
    base = name.split(".", 1)[0]
    for part in ([base] if base != name else []) + [p for p in base.split("_") if p and p != base]:
        if part in glyphs:
            found = direction_of(part, glyphs, groups, depth + 1)
            if found:
                return found
    return ""


def is_rtl(left: str, right: str, glyphs: dict, groups: dict | None = None) -> bool:
    return "rtl" in (direction_of(left, glyphs, groups), direction_of(right, glyphs, groups))


class _Flat(BasePen):
    def __init__(self, glyphset=None):
        super().__init__(glyphset)
        self.segments: list = []
        self._start = self._last = None

    def _moveTo(self, p):
        self._start = self._last = p

    def _lineTo(self, p):
        self.segments.append((self._last, p))
        self._last = p

    def _curveToOne(self, p1, p2, p3):
        p0 = self._last
        steps = 10
        for i in range(1, steps + 1):
            t = i / steps
            mt = 1 - t
            x = mt ** 3 * p0[0] + 3 * mt * mt * t * p1[0] + 3 * mt * t * t * p2[0] + t ** 3 * p3[0]
            y = mt ** 3 * p0[1] + 3 * mt * mt * t * p1[1] + 3 * mt * t * t * p2[1] + t ** 3 * p3[1]
            self._lineTo((x, y))

    def _qCurveToOne(self, p1, p2):
        p0 = self._last
        for i in range(1, 9):
            t = i / 8
            mt = 1 - t
            self._lineTo((mt * mt * p0[0] + 2 * mt * t * p1[0] + t * t * p2[0], mt * mt * p0[1] + 2 * mt * t * p1[1] + t * t * p2[1]))

    def _closePath(self):
        if self._last and self._start and self._last != self._start:
            self.segments.append((self._last, self._start))
        self._last = self._start


def profile(glyph: dict, glyphs: dict, bottom: float, top: float, step: float) -> list:
    pen = _Flat()
    outline.draw(glyph, glyphs, pen)
    rows = []
    y = bottom + step / 2
    while y < top:
        xs = []
        for (x0, y0), (x1, y1) in pen.segments:
            if (y0 <= y < y1) or (y1 <= y < y0):
                xs.append(x0 + (y - y0) * (x1 - x0) / (y1 - y0))
        rows.append((min(xs), max(xs)) if xs else None)
        y += step
    return rows


def _zone(info: dict) -> tuple:
    upm = float(info.get("unitsPerEm", 1000))
    return float(info.get("descender", -upm * 0.2)), float(info.get("ascender", upm * 0.8)), max(upm / 120.0, 1.0)


def _avg(margins: list, depth: float) -> float | None:
    got = [m for m in margins if m is not None]
    if not got:
        return None
    floor = min(got)
    return sum(min(m, floor + depth) for m in got) / len(got)


def margins(glyph: dict, glyphs: dict, info: dict) -> tuple:
    bottom, top, step = _zone(info)
    rows = profile(glyph, glyphs, bottom, top, step)
    width = glyph.get("width", 0)
    return [r[0] if r else None for r in rows], [width - r[1] if r else None for r in rows]


def reference_for(name: str, glyph: dict, have: set) -> str:
    u = glyph.get("unicodes", [])
    ch = chr(u[0]) if u else ""
    cat = unicodedata.category(ch) if ch else ""
    if cat == "Lu" and "H" in have:
        return "H"
    if cat == "Nd" and "zero" in have:
        return "zero"
    if "n" in have:
        return "n"
    return "H" if "H" in have else name


def space_proposals(names: list, glyphs: dict, info: dict, depth_ratio: float = 0.15, reference: str = "") -> list:
    upm = float(info.get("unitsPerEm", 1000))
    depth = depth_ratio * float(info.get("xHeight") or upm * 0.5)
    have = set(glyphs)
    cache: dict = {}

    def avg(name):
        if name not in cache:
            left, right = margins(glyphs[name], glyphs, info)
            cache[name] = (_avg(left, depth), _avg(right, depth), left, right)
        return cache[name]

    out = []
    for n in names:
        g = glyphs.get(n)
        if g is None:
            continue
        ref = reference if reference in have else reference_for(n, g, have)
        la, ra, lm, rm = avg(n)
        tl, tr, _, _ = avg(ref)
        if la is None or tl is None:
            out.append({"name": n, "reference": ref, "left": None, "right": None, "newLeft": None, "newRight": None})
            continue
        lsb = min(m for m in lm if m is not None)
        rsb = min(m for m in rm if m is not None)
        new_l = lsb + (tl - la)
        new_r = rsb + (tr - ra)
        out.append({"name": n, "reference": ref, "left": round(lsb), "right": round(rsb), "newLeft": round(new_l), "newRight": round(new_r)})
    return out


def kern_proposals(pairs: list, glyphs: dict, info: dict, current: dict, depth_ratio: float = 0.25, step_units: int = 5, threshold: int = 10) -> list:
    upm = float(info.get("unitsPerEm", 1000))
    depth = depth_ratio * float(info.get("xHeight") or upm * 0.5)
    have = set(glyphs)
    cache: dict = {}

    def sides(name):
        if name not in cache:
            cache[name] = margins(glyphs[name], glyphs, info)
        return cache[name]

    def gap(a, b):
        ra = sides(a)[1]
        lb = sides(b)[0]
        rows = [x + y for x, y in zip(ra, lb) if x is not None and y is not None]
        if not rows:
            return None, None
        floor = min(rows)
        return sum(min(r, floor + depth) for r in rows) / len(rows), floor

    out = []
    for left, right in pairs:
        if left not in glyphs or right not in glyphs:
            continue
        ref = "H" if reference_for(right, glyphs[right], have) == "H" and reference_for(left, glyphs[left], have) == "H" else "n"
        if ref not in have:
            ref = left
        target, _ = gap(ref, ref)
        got, floor = gap(right, left) if is_rtl(left, right, glyphs) else gap(left, right)
        now = current.get((left, right), 0)
        if target is None or got is None:
            out.append({"left": left, "right": right, "value": now, "proposal": None})
            continue
        k = target - got
        k = max(k, -(floor - upm * 0.02))
        k = int(step_units * round(k / step_units))
        if abs(k) < threshold:
            k = 0
        out.append({"left": left, "right": right, "value": now, "proposal": k})
    return out


def scaled(value: float, factor: float) -> float:
    return outline._num(round(value * factor)) if math.isfinite(value * factor) else value
