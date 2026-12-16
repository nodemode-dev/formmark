import os
from pathlib import Path

from fontTools.pens.basePen import AbstractPen

from app.doc import compile, fmark, kerning, model, outline, paths
from app.doc.kerning import _Flat
from app.doc.model import ModelError

LIST_MAX = 2000
PAIRS_MAX = 300000
ASPECTS = ("outline", "metrics", "unicode", "components", "anchors")
_other: dict = {"key": None, "value": None}


def _stamp(p: Path) -> tuple:
    if p.is_file():
        st = p.stat()
        return (st.st_mtime_ns, st.st_size)
    newest, count = 0, 0
    for root, _, files in os.walk(p):
        for f in files:
            try:
                newest = max(newest, os.stat(os.path.join(root, f)).st_mtime_ns)
            except OSError:
                continue
            count += 1
    return (newest, count)


def load_other(path: str) -> tuple:
    p = Path(path).expanduser()
    if not p.exists():
        raise ModelError("%s does not exist." % p)
    key = (str(p.resolve()), _stamp(p))
    if _other["key"] != key:
        project, kind = fmark.load(p)
        tt = None
        if kind == "binary":
            from fontTools.ttLib import TTFont

            tt = TTFont(str(p), lazy=False)
        _other.update(key=key, value=(project, kind, tt, p))
    return _other["value"]


def other_master(other: dict, here_name: str, given: str) -> int:
    if given:
        return model.master_index(other, given)
    for i, m in enumerate(other["masters"]):
        if m["name"] == here_name:
            return i
    return 0


def match_names(here: dict, there: dict, here_order: list, there_order: list) -> tuple:
    pairs = {n: n for n in here_order if n in there}
    taken = set(pairs.values())
    by_code: dict = {}
    for n in there_order:
        if n not in taken:
            for u in there[n].get("unicodes", []):
                by_code.setdefault(u, n)
    renamed = []
    for n in here_order:
        if n in pairs:
            continue
        for u in here[n].get("unicodes", []):
            t = by_code.get(u)
            if t and t not in taken:
                pairs[n] = t
                taken.add(t)
                renamed.append([n, t])
                break
    only_here = [n for n in here_order if n not in pairs]
    only_there = [n for n in there_order if n not in taken]
    return pairs, renamed, only_here, only_there


class _Ends(AbstractPen):
    def __init__(self):
        self.points: set = set()

    def _add(self, p):
        if p is not None:
            self.points.add((round(p[0]), round(p[1])))

    def moveTo(self, p):
        self._add(p)

    def lineTo(self, p):
        self._add(p)

    def curveTo(self, *pts):
        self._add(pts[-1])

    def qCurveTo(self, *pts):
        self._add(pts[-1])

    def closePath(self):
        pass

    def endPath(self):
        pass

    def addComponent(self, name, transform):
        pass


def _ends(g: dict, glyphs: dict) -> set:
    pen = _Ends()
    try:
        outline.draw(g, glyphs, pen)
    except ModelError:
        pass
    return pen.points


def _perimeter(g: dict, glyphs: dict) -> float:
    pen = _Flat()
    try:
        outline.draw(g, glyphs, pen)
    except ModelError:
        return 0.0
    return sum(((b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2) ** 0.5 for a, b in pen.segments)


def xor_area(a: dict, ga: dict, b: dict, gb: dict) -> float | None:
    if not paths.available():
        return None
    import pathops

    pa, pb = pathops.Path(), pathops.Path()
    try:
        outline.draw(a, ga, pa.getPen())
        outline.draw(b, gb, pb.getPen())
        return abs(pathops.op(pa, pb, pathops.PathOp.UNION).area - pathops.op(pa, pb, pathops.PathOp.INTERSECTION).area)
    except (ModelError, pathops.PathOpsError):
        return None


def _points(g: dict) -> list:
    return [[(p["x"], p["y"], p.get("type"), bool(p.get("smooth"))) for p in c] for c in g.get("contours", [])]


def _components(g: dict, back: dict) -> list:
    return [(back.get(c["base"], c["base"]), [round(float(v), 3) for v in (c.get("transform") or outline.IDENTITY)]) for c in g.get("components", [])]


def _anchors(g: dict) -> list:
    return sorted((a.get("name", ""), a.get("x", 0), a.get("y", 0)) for a in g.get("anchors", []))


def glyph_diff(a: dict, ga: dict, b: dict, gb: dict, binary: bool, back: dict) -> dict:
    out: dict = {}
    ua, ub = sorted(a.get("unicodes", [])), sorted(b.get("unicodes", []))
    if ua != ub:
        out["unicode"] = {"here": ["%04X" % u for u in ua], "there": ["%04X" % u for u in ub]}
    wa, wb = a.get("width", 0), b.get("width", 0)
    if abs(wa - wb) > (0.5 if binary else 0):
        out["metrics"] = {"here": wa, "there": wb}
    if binary:
        area = xor_area(a, ga, b, gb)
        if area is not None:
            per = max(_perimeter(a, ga), _perimeter(b, gb))
            moved_ends = _ends(a, ga) != _ends(b, gb)
            if (moved_ends and area > 1 + per * 0.01) or area > 4 + per * 0.35:
                out["outline"] = {"area": round(area, 1), "text": "the outlines differ by %d square units" % round(area)}
        return out
    if _points(a) != _points(b):
        ca, cb = a.get("contours", []), b.get("contours", [])
        area = xor_area(a, ga, b, gb)
        def shape(cs):
            return "%d %s with %d points" % (len(cs), "contour" if len(cs) == 1 else "contours", sum(map(len, cs)))

        out["outline"] = {"text": "the points differ: here %s; there %s" % (shape(ca), shape(cb)),
                          **({"area": round(area, 1)} if area is not None else {})}
    if _components(a, {}) != _components(b, back):
        out["components"] = {"here": [c["base"] for c in a.get("components", [])], "there": [back.get(c["base"], c["base"]) for c in b.get("components", [])]}
    if _anchors(a) != _anchors(b):
        out["anchors"] = {"here": ["%s %s,%s" % x for x in _anchors(a)], "there": ["%s %s,%s" % x for x in _anchors(b)]}
    return out


def flat_kerning(master: dict, groups: dict) -> tuple:
    kern = master.get("kerning", {})
    of_glyph = kerning.glyph_groups(groups)
    pairs: dict = {}

    def members(n):
        return groups.get(n, []) if kerning.is_group(n) else [n]

    for left, rights in kern.items():
        for right in rights:
            for a in members(left):
                for b in members(right):
                    if (a, b) not in pairs:
                        pairs[(a, b)] = kerning.resolve(kern, of_glyph, a, b)[0]
                        if len(pairs) >= PAIRS_MAX:
                            return pairs, True
    return pairs, False


def _subtables(lookup) -> list:
    subs = list(lookup.SubTable)
    if lookup.LookupType in (7, 9):
        subs = [s.ExtSubTable for s in subs]
    return subs


def _value(v) -> float:
    return (getattr(v, "XAdvance", 0) or 0) or (getattr(v, "XPlacement", 0) or 0) if v is not None else 0


def gpos_kerning(font) -> tuple:
    pairs: dict = {}
    if font is None or "GPOS" not in font:
        return pairs, False
    table = font["GPOS"].table
    wanted = sorted({i for fr in (table.FeatureList.FeatureRecord if table.FeatureList else []) if fr.FeatureTag in ("kern", "dist") for i in fr.Feature.LookupListIndex})
    for li in wanted:
        lookup = table.LookupList.Lookup[li]
        mine: dict = {}
        blocked: set = set()
        for st in _subtables(lookup):
            if type(st).__name__ != "PairPos":
                continue
            cover = st.Coverage.glyphs
            if st.Format == 1:
                for g1, ps in zip(cover, st.PairSet):
                    if g1 in blocked:
                        continue
                    for rec in ps.PairValueRecord:
                        mine.setdefault((g1, rec.SecondGlyph), _value(rec.Value1))
            elif st.Format == 2:
                c1 = st.ClassDef1.classDefs if st.ClassDef1 else {}
                c2 = st.ClassDef2.classDefs if st.ClassDef2 else {}
                firsts: dict = {}
                for g in cover:
                    if g not in blocked:
                        firsts.setdefault(c1.get(g, 0), []).append(g)
                seconds: dict = {}
                for g, c in c2.items():
                    seconds.setdefault(c, []).append(g)
                for i1, rec1 in enumerate(st.Class1Record):
                    for i2, rec2 in enumerate(rec1.Class2Record):
                        v = _value(rec2.Value1)
                        if i2 == 0 or not v:
                            continue
                        for a in firsts.get(i1, []):
                            for b in seconds.get(i2, []):
                                mine.setdefault((a, b), v)
                blocked.update(cover)
            if len(mine) >= PAIRS_MAX:
                break
        for k, v in mine.items():
            pairs.setdefault(k, v)
        if len(pairs) >= PAIRS_MAX:
            return pairs, True
    return pairs, False


def _gsub_rules(lookup, name) -> set:
    out = set()
    for st in _subtables(lookup):
        kind = type(st).__name__
        if kind == "SingleSubst":
            out.update("%s > %s" % (name(a), name(b)) for a, b in st.mapping.items())
        elif kind == "MultipleSubst":
            out.update("%s > %s" % (name(a), " ".join(map(name, b))) for a, b in st.mapping.items())
        elif kind == "AlternateSubst":
            out.update("%s > [%s]" % (name(a), " ".join(map(name, b))) for a, b in st.alternates.items())
        elif kind == "LigatureSubst":
            for first, ligs in st.ligatures.items():
                out.update("%s %s > %s" % (name(first), " ".join(map(name, lig.Component)), name(lig.LigGlyph)) for lig in ligs)
        else:
            out.add("%s lookup" % kind)
    return out


def feature_map(font, back: dict) -> dict:
    out: dict = {}
    if font is None:
        return out

    def name(n):
        return back.get(n, n)

    for table in ("GSUB", "GPOS"):
        if table not in font or not font[table].table.FeatureList:
            continue
        t = font[table].table
        for fr in t.FeatureList.FeatureRecord:
            rules = out.setdefault(fr.FeatureTag, set())
            if table == "GSUB":
                for li in fr.Feature.LookupListIndex:
                    rules.update(_gsub_rules(t.LookupList.Lookup[li], name))
    return out


def _compiled(project: dict, i: int) -> tuple:
    try:
        built = compile.build_font(project, i)
    except Exception as exc:
        return None, "The features of %s could not be compiled: %s" % (project["name"], str(exc)[:200])
    return built["font"], built.get("warning") or ""


def compare(here_project: dict, here_index: int, path: str, other_name: str = "") -> dict:
    other, kind, tt, where = load_other(path)
    binary = kind == "binary"
    oi = other_master(other, here_project["masters"][here_index]["name"], other_name)
    hm, om = here_project["masters"][here_index], other["masters"][oi]
    hg, og = hm["glyphs"], om["glyphs"]
    pairs, renamed, only_here, only_there = match_names(hg, og, [n for n in here_project["glyphOrder"] if n in hg], [n for n in other["glyphOrder"] if n in og])
    back = {t: h for h, t in pairs.items()}
    cff = bool(binary and tt is not None and ("CFF " in tt or "CFF2" in tt))
    rows, counts = [], {a: 0 for a in ASPECTS}
    for name in here_project["glyphOrder"]:
        if name not in pairs:
            continue
        d = glyph_diff(hg[name], hg, og[pairs[name]], og, binary, back)
        if d:
            for k in d:
                counts[k] += 1
            rows.append({"name": name, "there": pairs[name], "diffs": sorted(d), "details": d})
    notes = []
    if binary:
        kern_here, cut_a = flat_kerning(hm, here_project.get("groups", {}))
        raw, cut_b = gpos_kerning(tt)
        kern_there = {(back.get(a, a), back.get(b, b)): v for (a, b), v in raw.items()}
        notes.append("A built font keeps no anchors or editable components%s, so outlines are compared as drawn, with every component drawn through, and kerning as the pairs the font applies." % (" (CFF draws every component through)" if cff else ""))
        if cut_a or cut_b:
            notes.append("Kerning was compared for the first %d pairs only." % PAIRS_MAX)
    else:
        kern_here = {(l, r): v for l, rs in hm.get("kerning", {}).items() for r, v in rs.items()}
        kern_there = {(back.get(l, l), back.get(r, r)): v for l, rs in om.get("kerning", {}).items() for r, v in rs.items()}
    k_only_here, k_only_there, k_changed = [], [], []
    for key in sorted(set(kern_here) | set(kern_there)):
        a, b = kern_here.get(key), kern_there.get(key)
        if binary:
            a, b = a or 0, b or 0
            if abs(a - b) > 0.5:
                k_changed.append({"left": key[0], "right": key[1], "here": a, "there": b})
        elif a is None:
            k_only_there.append({"left": key[0], "right": key[1], "value": b})
        elif b is None:
            k_only_here.append({"left": key[0], "right": key[1], "value": a})
        elif a != b:
            k_changed.append({"left": key[0], "right": key[1], "here": a, "there": b})
    groups = []
    if not binary:
        hgr, ogr = here_project.get("groups", {}), {k: [back.get(n, n) for n in v] for k, v in other.get("groups", {}).items()}
        for g in sorted(set(hgr) | set(ogr)):
            if sorted(hgr.get(g, [])) != sorted(ogr.get(g, [])):
                groups.append({"group": g, "onlyHere": sorted(set(hgr.get(g, [])) - set(ogr.get(g, []))), "onlyThere": sorted(set(ogr.get(g, [])) - set(hgr.get(g, [])))})
    here_font, warn_a = _compiled(here_project, here_index)
    if binary:
        there_font, warn_b = tt, ""
    else:
        there_font, warn_b = _compiled(other, oi)
    notes += [w for w in (warn_a, warn_b) if w]
    fh, ft = feature_map(here_font, {}), feature_map(there_font, back)
    changed = []
    for tag in sorted(set(fh) & set(ft)):
        if fh[tag] != ft[tag]:
            changed.append({"tag": tag, "onlyHere": sorted(fh[tag] - ft[tag])[:200], "onlyThere": sorted(ft[tag] - fh[tag])[:200]})
    return {
        "here": {"name": here_project["name"], "master": hm["name"]},
        "there": {"name": other["name"], "path": str(where), "kind": kind, "master": om["name"], "masters": [m["name"] for m in other["masters"]], "cff": cff},
        "checked": ["outline", "metrics", "unicode", "kerning", "features"] if binary else list(ASPECTS) + ["kerning", "groups", "features"],
        "notes": notes,
        "counts": {**counts, "onlyHere": len(only_here), "onlyThere": len(only_there), "renamed": len(renamed), "glyphs": len(rows),
                   "kerning": len(k_only_here) + len(k_only_there) + len(k_changed), "groups": len(groups), "features": len(set(fh) ^ set(ft)) + len(changed)},
        "onlyHere": only_here[:LIST_MAX], "onlyThere": only_there[:LIST_MAX], "renamed": renamed[:LIST_MAX], "glyphs": rows[:LIST_MAX],
        "kerning": {"onlyHere": k_only_here[:LIST_MAX], "onlyThere": k_only_there[:LIST_MAX], "changed": k_changed[:LIST_MAX]},
        "groups": groups[:LIST_MAX],
        "features": {"onlyHere": sorted(set(fh) - set(ft)), "onlyThere": sorted(set(ft) - set(fh)), "changed": changed},
    }


def glyph_pair(here_project: dict, here_index: int, path: str, name: str, other_name: str = "") -> dict:
    other, kind, _, _ = load_other(path)
    oi = other_master(other, here_project["masters"][here_index]["name"], other_name)
    hg, og = here_project["masters"][here_index]["glyphs"], other["masters"][oi]["glyphs"]
    pairs, _, _, _ = match_names(hg, og, [n for n in here_project["glyphOrder"] if n in hg], [n for n in other["glyphOrder"] if n in og])
    out = {"name": name}
    if name in hg:
        out["here"] = {"path": outline.svg_path(hg[name], hg), "width": hg[name].get("width", 0), "bounds": outline.bounds(hg[name], hg)}
    there = pairs.get(name) or (name if name in og else None)
    if there:
        out["there"] = {"name": there, "path": outline.svg_path(og[there], og), "width": og[there].get("width", 0), "bounds": outline.bounds(og[there], og)}
    if "here" not in out and "there" not in out:
        raise ModelError("Neither font has a glyph %s." % name)
    info = here_project["masters"][here_index]["info"]
    out.update(ascender=info.get("ascender", 0), descender=info.get("descender", 0), unitsPerEm=info.get("unitsPerEm", 1000))
    return out
