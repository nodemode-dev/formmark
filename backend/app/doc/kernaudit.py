import math

from app.doc import kerning

COMMON = (
    "AT AV AW AY AC AG AO AQ AU Av Aw Ay A' A’ A” FA Fa Fe Fo F. F, LT LV LW LY LO Ly Lv Lw L' L’ L” PA Pa Pe Po P. P, "
    "TA TO Ta Tc Td Te To Tr Ts Tu Tw Ty Tz T. T, T: T; T- VA VO Va Ve Vo Vu V. V, V: V- WA WO Wa We Wo Wu W. W, W- "
    "YA YO Ya Ye Yo Yu Y. Y, Y: Y- KO Ko Ke Kv Kw Ky RT RV RW RY OA OT OV OW OX OY DA DV DW DY XO "
    "rv ry rw r. r, f. f, fo fe fa ko ke va ve vo v. v, wa we wo w. w, ya ye yo y. y, ov oy ow ox xo "
    "'A ‘A “A .” ,”"
)


def common_pairs() -> list:
    return [(w[0], w[1]) for w in COMMON.split() if len(w) == 2]


def _members(name: str, groups: dict) -> list:
    return list(groups.get(name, [])) if kerning.is_group(name) else [name]


def _label(name: str) -> str:
    return "@" + kerning.short(name) if kerning.is_group(name) else name


def fallback(table: dict, of: dict, left: str, right: str):
    lg = None if kerning.is_group(left) else of.get(left, {}).get("right")
    rg = None if kerning.is_group(right) else of.get(right, {}).get("left")
    tries = []
    if not kerning.is_group(left) and not kerning.is_group(right):
        tries = [(left, rg), (lg, right), (lg, rg)]
    elif not kerning.is_group(left):
        tries = [(lg, right)]
    elif not kerning.is_group(right):
        tries = [(left, rg)]
    grouped = bool(lg or rg)
    for a, b in tries:
        if a and b and b in table.get(a, {}):
            return grouped, (a, b), table[a][b]
    return grouped, None, 0


def exceptions(table: dict, groups: dict, glyphs: dict, locks: set) -> list:
    of = kerning.glyph_groups(groups)
    out = []
    for left, rights in table.items():
        for right, value in rights.items():
            if kerning.is_group(left) and kerning.is_group(right):
                continue
            grouped, base, base_value = fallback(table, of, left, right)
            if not grouped:
                continue
            out.append({"left": _label(left), "right": _label(right), "value": value,
                        "base": {"left": _label(base[0]), "right": _label(base[1]), "value": base_value} if base else None,
                        "redundant": value == base_value, "locked": "%s %s" % (left, right) in locks,
                        "rtl": kerning.is_rtl(left, right, glyphs, groups)})
    out.sort(key=lambda r: (not r["redundant"], r["left"], r["right"]))
    return out


class Profiles:
    def __init__(self, glyphs: dict, info: dict):
        self.glyphs = glyphs
        self.bottom, self.top, self.step = kerning._zone(info)
        self.cache: dict = {}

    def rows(self, name: str) -> list:
        if name not in self.cache:
            g = self.glyphs.get(name)
            self.cache[name] = kerning.profile(g, self.glyphs, self.bottom, self.top, self.step) if g else []
        return self.cache[name]

    def distance(self, first: str, second: str, value: float, reach: float):
        a, b = self.rows(first), self.rows(second)
        if not a or not b:
            return None
        offset = self.glyphs[first].get("width", 0) + value
        window = int(math.ceil(max(reach, 0) / self.step)) + 1
        best = None
        for i, ra in enumerate(a):
            if ra is None:
                continue
            for j in range(max(0, i - window), min(len(b), i + window + 1)):
                rb = b[j]
                if rb is None:
                    continue
                dx = offset + rb[0] - ra[1]
                dy = max(0, abs(i - j) - 1) * self.step
                d = dx if not dy else math.hypot(max(dx, 0), dy)
                if best is None or d < best:
                    best = d
        return best


def kerned_pairs(table: dict, groups: dict, have: set, limit: int) -> tuple:
    seen: dict = {}
    full = False
    for left, rights in table.items():
        for right in rights:
            for a in _members(left, groups):
                for b in _members(right, groups):
                    if a in have and b in have and (a, b) not in seen:
                        if len(seen) >= limit:
                            full = True
                            break
                        seen[(a, b)] = True
    return list(seen), full


def collisions(pairs: list, table: dict, groups: dict, glyphs: dict, info: dict, reach: float) -> list:
    of = kerning.glyph_groups(groups)
    prof = Profiles(glyphs, info)
    out = []
    for a, b in pairs:
        value, source, l, r = kerning.resolve(table, of, a, b)
        rtl = kerning.is_rtl(a, b, glyphs, groups)
        first, second = (b, a) if rtl else (a, b)
        d = prof.distance(first, second, value, reach)
        if d is None or d >= reach:
            continue
        out.append({"left": a, "right": b, "value": value, "source": source, "pair": [_label(l), _label(r)] if source else None,
                    "distance": round(d), "collides": d <= 0, "rtl": rtl, "fix": int(math.ceil(value + reach - d))})
    out.sort(key=lambda r: (r["distance"], r["left"], r["right"]))
    return out


def missing(candidates: list, table: dict, groups: dict, glyphs: dict, info: dict, threshold: int) -> list:
    of = kerning.glyph_groups(groups)
    open_pairs = [(a, b) for a, b in candidates if a in glyphs and b in glyphs and not kerning.resolve(table, of, a, b)[1]]
    found = kerning.kern_proposals(open_pairs, glyphs, info, {}, threshold=threshold)
    out = []
    for p in found:
        if not p["proposal"]:
            continue
        lg, rg = of.get(p["left"], {}).get("right"), of.get(p["right"], {}).get("left")
        level = [_label(lg), _label(rg)] if lg and rg else [p["left"], p["right"]]
        out.append({"left": p["left"], "right": p["right"], "proposal": p["proposal"], "level": "groups" if lg and rg else "glyphs", "pair": level,
                    "rtl": kerning.is_rtl(p["left"], p["right"], glyphs, groups)})
    return out
