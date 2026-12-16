import copy
import re

from fontTools.pens.pointPen import SegmentToPointPen

from app.doc import outline, paths
from app.doc.model import ModelError

LIB = "ai.formmark.booleans"
OPS = ("union", "subtract", "intersect", "exclude")
REF = re.compile(r"^([ckr])(\d{1,4})$")
MAX_OPS = 64
_cache: dict = {}
CACHE_MAX = 512


def parse_refs(text) -> list[str]:
    words = [w for w in re.split(r"[\s,]+", str(text or "").strip().lower()) if w]
    out = []
    for w in words:
        if not REF.match(w):
            raise ModelError("An operand is c<number> for a contour, k<number> for a component or r<number> for an earlier operation's result, like c0 c2 k0; %s is not one." % w)
        if w in out:
            raise ModelError("%s is given twice." % w)
        out.append(w)
    return out


def clean_stack(value) -> list[dict]:
    if not value:
        return []
    if not isinstance(value, list):
        raise ModelError("A boolean stack is a list of {op, operands}.")
    out = []
    for n, item in enumerate(value[:MAX_OPS]):
        if not isinstance(item, dict) or str(item.get("op", "")).lower() not in OPS:
            raise ModelError("Each boolean operation is {op, operands} with op union, subtract, intersect or exclude.")
        refs = parse_refs(" ".join(item.get("operands") or []) if isinstance(item.get("operands"), list) else item.get("operands"))
        for r in refs:
            if r[0] == "r" and int(r[1:]) >= n:
                raise ModelError("Operation %d can only use the results of operations before it." % (n + 1))
        out.append({"op": str(item["op"]).lower(), "operands": refs})
    used: set = set()
    for item in out:
        for r in item["operands"]:
            if r in used:
                raise ModelError("%s is an operand of two operations; each contour, component or result belongs to one." % r)
            used.add(r)
    return out


def _closed(contours: list) -> list:
    return [c for c in contours if c and c[0].get("type") != "move"]


def _component_contours(comp: dict, glyphs: dict, depth: int) -> list:
    collect = outline.Collect()
    outline.draw({"contours": [], "components": [comp]}, glyphs, SegmentToPointPen(collect), depth + 1)
    return collect.contours


def _key(glyph: dict, glyphs: dict) -> str:
    bases = sorted({c["base"] for c in glyph.get("components", [])})
    return repr((glyph.get("contours"), glyph.get("components"), glyph.get("booleans"), [(b, id(glyphs.get(b)), repr(glyphs.get(b))) for b in bases]))


def evaluate(glyph: dict, glyphs: dict, depth: int = 0) -> dict:
    stack = glyph.get("booleans") or []
    contours = glyph.get("contours", [])
    comps = glyph.get("components", [])
    used_c, used_k, used_r = set(), set(), set()
    results: list[list] = []
    notes: list[str] = []
    for n, item in enumerate(stack):
        shapes = []
        for ref in item.get("operands", []):
            kind, idx = ref[0], int(ref[1:])
            if kind == "c":
                if idx < len(contours):
                    shapes.append(_closed([contours[idx]]))
                    used_c.add(idx)
                else:
                    notes.append("Operation %d names contour %d, which the glyph does not have." % (n + 1, idx))
            elif kind == "k":
                if idx < len(comps):
                    shapes.append(_closed(_component_contours(comps[idx], glyphs, depth)))
                    used_k.add(idx)
                else:
                    notes.append("Operation %d names component %d, which the glyph does not have." % (n + 1, idx))
            elif idx < n:
                shapes.append(results[idx])
                used_r.add(idx)
        shapes = [s for s in shapes if s]
        if not shapes:
            results.append([])
            continue
        if len(shapes) == 1:
            notes.append("Operation %d has one operand; it is drawn as it is." % (n + 1))
            results.append(paths.remove_overlap(shapes[0]))
            continue
        acc = shapes[0]
        for s in shapes[1:]:
            acc = paths.boolean(acc, s, item["op"]) if acc else ([] if item["op"] in ("subtract", "intersect") else paths.remove_overlap(s))
        results.append(acc)
    out_contours = [c for i, c in enumerate(contours) if i not in used_c]
    for n, r in enumerate(results):
        if n not in used_r:
            out_contours += r
    return {"contours": out_contours, "components": [c for j, c in enumerate(comps) if j not in used_k], "notes": notes,
            "operands": {"contours": sorted(used_c), "components": sorted(used_k)}}


def flat(glyph: dict, glyphs: dict, depth: int = 0) -> dict:
    if not glyph.get("booleans"):
        return glyph
    key = _key(glyph, glyphs)
    hit = _cache.get(key)
    if hit is None:
        r = evaluate(glyph, glyphs, depth)
        hit = {"contours": r["contours"], "components": r["components"]}
        if len(_cache) >= CACHE_MAX:
            _cache.clear()
        _cache[key] = hit
    out = {k: v for k, v in glyph.items() if k != "booleans"}
    out["contours"] = copy.deepcopy(hit["contours"])
    out["components"] = copy.deepcopy(hit["components"])
    return out


def _safe_flat(glyph: dict, glyphs: dict) -> dict:
    try:
        return flat(glyph, glyphs)
    except ModelError as exc:
        if "nest too deeply" in str(exc):
            raise
        return {k: v for k, v in glyph.items() if k != "booleans"}


def has_any(project: dict) -> bool:
    return any(g.get("booleans") for m in project["masters"] for g in m["glyphs"].values())


def _aligned(project: dict, name: str, sources: list) -> list:
    from app.doc import interp

    if not sources:
        return []
    ref = sources[0]
    out = [ref]
    for g in sources[1:]:
        fixed = interp.fix_glyph(ref, g) if len(g.get("contours", [])) == len(ref.get("contours", [])) else None
        out.append(fixed or g)
    return out


def flat_project(project: dict) -> dict:
    if not has_any(project):
        return project
    out = copy.deepcopy(project)
    names = {n for m in project["masters"] for n, g in m["glyphs"].items() if g.get("booleans")}
    for n in names:
        made = [_safe_flat(m["glyphs"][n], m["glyphs"]) if n in m["glyphs"] else None for m in project["masters"]]
        idx = [i for i, g in enumerate(made) if g is not None]
        lined = _aligned(project, n, [made[i] for i in idx])
        for i, g in zip(idx, lined):
            out["masters"][i]["glyphs"][n] = g
    for s in out.get("sparse") or []:
        for n, g in list(s["glyphs"].items()):
            if g.get("booleans"):
                s["glyphs"][n] = _safe_flat(g, out["masters"][0]["glyphs"])
    return out


def flat_master(project: dict, i: int) -> dict:
    master = project["masters"][i]
    if not any(g.get("booleans") for g in master["glyphs"].values()):
        return master
    return flat_project(project)["masters"][i]


def _shape(g: dict) -> tuple:
    return (tuple(len(c) for c in g.get("contours", [])), tuple(tuple(p.get("type") is not None for p in c) for c in g.get("contours", [])),
            tuple(c["base"] for c in g.get("components", [])))


def check_glyph(project: dict, name: str) -> dict | None:
    masters = [m for m in project["masters"] if name in m["glyphs"]]
    stacks = [m["glyphs"][name].get("booleans") or [] for m in masters]
    if not any(stacks):
        return None
    issues = []
    for m, s in zip(masters[1:], stacks[1:]):
        if s != stacks[0]:
            issues.append({"kind": "boolean", "master": m["name"], "text": "the live boolean stack differs from %s" % masters[0]["name"], "fix": False})
    try:
        made = [flat(m["glyphs"][name], m["glyphs"]) for m in masters]
    except ModelError as exc:
        return {"glyph": name, "compatible": False, "issues": [{"kind": "boolean", "master": masters[0]["name"], "text": str(exc), "fix": False}], "results": []}
    lined = _aligned(project, name, made)
    ref = _shape(lined[0])
    for m, g in zip(masters[1:], lined[1:]):
        if _shape(g) != ref:
            issues.append({"kind": "boolean", "master": m["name"],
                           "text": "the live boolean result has %d contours and %d points here, %d and %d in %s" % (
                               len(g.get("contours", [])), sum(len(c) for c in g.get("contours", [])),
                               len(lined[0].get("contours", [])), sum(len(c) for c in lined[0].get("contours", [])), masters[0]["name"]), "fix": False})
    results = [{"master": m["name"], "contours": len(g.get("contours", [])), "points": sum(len(c) for c in g.get("contours", [])),
                "components": len(g.get("components", []))} for m, g in zip(masters, lined)]
    return {"glyph": name, "compatible": not issues, "issues": issues, "results": results}


def _remap(before: list, after: list) -> dict:
    taken: set = set()
    out = {}
    for i, item in enumerate(before):
        hits = [j for j, x in enumerate(after) if j not in taken and x == item]
        if hits:
            j = min(hits, key=lambda j: abs(j - i))
            taken.add(j)
            out[i] = j
    return out


def _moved(before: list, after: list) -> dict | None:
    found = _remap(before, after)
    if len(before) == len(after) and (len(found) < len(before) or all(i == j for i, j in found.items())):
        return None
    return found


def remap_stack(stack: list, cmap: dict | None, kmap: dict | None) -> list:
    out: list[dict] = []
    shift: dict = {}
    for n, item in enumerate(stack):
        refs = []
        for r in item["operands"]:
            kind, idx = r[0], int(r[1:])
            if kind == "c" and cmap is not None:
                if idx in cmap:
                    refs.append("c%d" % cmap[idx])
            elif kind == "k" and kmap is not None:
                if idx in kmap:
                    refs.append("k%d" % kmap[idx])
            elif kind == "r":
                if idx in shift:
                    refs.append("r%d" % shift[idx])
            else:
                refs.append(r)
        if refs:
            shift[n] = len(out)
            out.append({"op": item["op"], "operands": refs})
    return out


def drop_operation(stack: list, index: int) -> list:
    out: list[dict] = []
    shift: dict = {}
    for n, item in enumerate(stack):
        if n == index:
            continue
        refs = [r for r in item["operands"] if r[0] != "r" or int(r[1:]) in shift]
        refs = ["r%d" % shift[int(r[1:])] if r[0] == "r" else r for r in refs]
        if refs:
            shift[n] = len(out)
            out.append({"op": item["op"], "operands": refs})
    return out


def follow(doc, touched: dict) -> None:
    from app.doc.project import _MISSING

    for path, before in list(touched.items()):
        if len(path) < 4 or path[0] != "masters" or path[2] != "glyphs":
            continue
        if len(path) > 5 or (len(path) == 5 and path[4] not in ("contours", "components")):
            continue
        base = tuple(path[:4])
        if tuple(base) + ("booleans",) in touched:
            continue
        glyph = doc.get(base)
        if not isinstance(glyph, dict) or not glyph.get("booleans"):
            continue
        if len(path) == 4:
            if not isinstance(before, dict) or before == _MISSING or before.get("booleans") != glyph.get("booleans"):
                continue
            bc, bk = before.get("contours", []), before.get("components", [])
        elif path[4] == "contours":
            bc, bk = before if isinstance(before, list) else [], glyph.get("components", [])
        else:
            bc, bk = glyph.get("contours", []), before if isinstance(before, list) else []
        ac, ak = glyph.get("contours", []), glyph.get("components", [])
        cmap, kmap = _moved(bc, ac), _moved(bk, ak)
        if cmap is None and kmap is None:
            continue
        fresh = remap_stack(glyph["booleans"], cmap, kmap)
        if fresh != glyph["booleans"]:
            doc.set(base + ("booleans",), fresh)
