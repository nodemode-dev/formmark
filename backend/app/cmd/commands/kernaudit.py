import re

from app.cmd.commands.glyph import MASTER
from app.cmd.commands.kern import LEFT, RIGHT, _label, _locked, _masters, _member, _put
from app.cmd.registry import CommandError, Param, command
from app.doc import kernaudit, kerning, model, outline

SECTIONS = ("exceptions", "collisions", "missing")
ALL = Param("all_masters", "boolean", "true changes every master.", False)


def _cmap(glyphs: dict) -> dict:
    out = {}
    for name, g in glyphs.items():
        for u in g.get("unicodes", []):
            out.setdefault(chr(u), name)
    return out


def _candidates(doc, text: str, glyphs: dict) -> list:
    if text.strip():
        out = []
        for chunk in re.split(r"[;\n]+", text):
            parts = chunk.split()
            if len(parts) >= 2 and parts[0] in glyphs and parts[1] in glyphs:
                out.append((parts[0], parts[1]))
        return out
    cmap = _cmap(glyphs)
    return [(cmap[a], cmap[b]) for a, b in kernaudit.common_pairs() if a in cmap and b in cmap]


@command("kern.audit", "Kerning Audit",
         "Audit a master's kerning: exceptions (pairs of a glyph that override its group's pair) and which of them are redundant because they equal the group value, glyph pairs whose outlines collide or come closer than a distance with their kerning applied (right-to-left pairs measured in visual order), and common pairs with no kerning that the spacing rule would kern. Nothing changes.",
         params=(MASTER, Param("distance", "number", "Report pairs whose outlines come closer than this many units; 2 percent of the em when left out.", False),
                 Param("sections", "string", "Which parts: exceptions, collisions and missing, separated by spaces; all when left out.", False, 60),
                 Param("pairs", "string", "Pairs to check for collisions and missing kerning, like T o; V a, besides the kerned ones; the common Latin pairs when left out.", False, 40000),
                 Param("limit", "integer", "Check at most this many glyph pairs for collisions, up to 100,000; 20,000 when left out.", False)),
         read_only=True, destructive=False, idempotent=True)
def kern_audit(doc, master: str = "", distance: float | None = None, sections: str = "", pairs: str = "", limit: int = 20000) -> dict:
    data = doc.need()
    i = model.master_index(data, master or None)
    m = data["masters"][i]
    glyphs, table, groups, info = m["glyphs"], m.get("kerning", {}), data.get("groups", {}), m["info"]
    want = set(sections.split()) & set(SECTIONS) if sections.strip() else set(SECTIONS)
    reach = float(distance) if distance is not None else round(float(info.get("unitsPerEm", 1000)) * 0.02)
    out: dict = {"master": m["name"], "distance": reach}
    if "exceptions" in want:
        rows = kernaudit.exceptions(table, groups, glyphs, _locked(doc))
        out["exceptions"] = rows
        out["redundant"] = sum(1 for r in rows if r["redundant"])
    candidates = _candidates(doc, pairs, glyphs)
    if "collisions" in want:
        checked, full = kernaudit.kerned_pairs(table, groups, set(glyphs), max(1, min(int(limit or 20000), 100000)))
        extra = [p for p in candidates if p not in set(checked)]
        out["collisions"] = kernaudit.collisions(checked + extra, table, groups, glyphs, info, reach)
        out["checked"] = len(checked) + len(extra)
        out["truncated"] = full
    if "missing" in want:
        out["missing"] = kernaudit.missing(candidates, table, groups, glyphs, info, 10)
    return out


def _pair(doc, left: str, right: str) -> tuple:
    a, b = _member(doc, left, "left"), _member(doc, right, "right")
    if kerning.is_group(a) and kerning.is_group(b):
        raise CommandError("@%s @%s is a group pair, not an exception; an exception names at least one glyph." % (kerning.short(a), kerning.short(b)))
    return a, b


def _target(doc, a: str, b: str, to: str) -> tuple:
    of = kerning.glyph_groups(doc.data.get("groups", {}))
    lg = a if kerning.is_group(a) else of.get(a, {}).get("right")
    rg = b if kerning.is_group(b) else of.get(b, {}).get("left")
    if to == "groups":
        t = (lg or a, rg or b)
    elif to == "left":
        if kerning.is_group(a):
            raise CommandError("The first side is already a group, so it cannot stay a glyph.")
        t = (a, rg or b)
    elif to == "right":
        if kerning.is_group(b):
            raise CommandError("The second side is already a group, so it cannot stay a glyph.")
        t = (lg or a, b)
    else:
        raise CommandError("to is groups, left (keep the first glyph, use the second glyph's group) or right (use the first glyph's group, keep the second glyph).")
    if t == (a, b):
        raise CommandError("%s %s has no group to move to on that side." % (_label(a), _label(b)))
    return t


@command("kern.exception", "Kerning Exception",
         "Make, remove or convert a kerning exception. make adds a pair for a glyph (against the other glyph or the other side's group) that overrides the group pair, at the value the group gives unless value is set. remove deletes the exception so the group value applies again. convert moves the exception's value to a broader pair (to groups, left or right) and removes it; group kerning stays the source of truth and is changed only by convert to groups.",
         params=(LEFT, RIGHT, Param("op", "string", "make, remove or convert.", True, 8), Param("value", "number", "For make: the exception's value; the group's value when left out.", False),
                 Param("to", "string", "For convert: groups (both sides to their groups), left (keep the first glyph) or right (keep the second glyph); groups when left out.", False, 8),
                 Param("replace", "boolean", "For convert: true overwrites a different value already on the pair it lands on.", False),
                 Param("force", "boolean", "true changes locked pairs too.", False), ALL, MASTER),
         destructive=True, idempotent=False)
def kern_exception(doc, left: str, right: str, op: str, value: float | None = None, to: str = "groups", replace: bool = False, force: bool = False,
                   all_masters: bool = False, master: str = "") -> dict:
    if op not in ("make", "remove", "convert"):
        raise CommandError("op is make, remove or convert.")
    a, b = _pair(doc, left, right)
    locks = _locked(doc)
    if "%s %s" % (a, b) in locks and not force:
        raise CommandError("The pair %s %s is locked; unlock it or set force." % (_label(a), _label(b)))
    of = kerning.glyph_groups(doc.data.get("groups", {}))
    done = []
    target = _target(doc, a, b, to or "groups") if op == "convert" else None
    if target and "%s %s" % target in locks and not force:
        raise CommandError("The pair %s %s is locked; unlock it or set force." % (_label(target[0]), _label(target[1])))
    for i in _masters(doc, master, all_masters):
        table = doc.data["masters"][i].get("kerning", {})
        now = table.get(a, {}).get(b)
        name = doc.data["masters"][i]["name"]
        if op == "make":
            if now is not None:
                raise CommandError("%s %s is already a pair in %s (%s)." % (_label(a), _label(b), name, outline._num(now)))
            grouped, _, base = kernaudit.fallback(table, of, a, b)
            if not grouped:
                raise CommandError("Neither %s nor %s is in a kerning group on that side, so there is no group pair to override; set a glyph pair with kern.set." % (_label(a), _label(b)))
            v = base if value is None else value
            _put(doc, i, a, b, v, keep_zero=True)
            done.append({"master": name, "value": outline._num(round(float(v)))})
        elif op == "remove":
            if now is None:
                continue
            _put(doc, i, a, b, None)
            done.append({"master": name, "removed": outline._num(now)})
        else:
            if now is None:
                continue
            had = table.get(target[0], {}).get(target[1])
            if had is not None and had != now and not replace:
                raise CommandError("%s %s already has %s in %s; set replace to overwrite it with %s." % (_label(target[0]), _label(target[1]), outline._num(had), name, outline._num(now)))
            _put(doc, i, target[0], target[1], now, keep_zero=True)
            _put(doc, i, a, b, None)
            done.append({"master": name, "value": outline._num(now), "replaced": had})
    if not done:
        raise CommandError("%s %s is not a pair in %s." % (_label(a), _label(b), "any master" if all_masters else "this master"))
    out = {"op": op, "left": _label(a), "right": _label(b), "masters": done}
    if target:
        out["to"] = [_label(target[0]), _label(target[1])]
    return out


@command("kern.remove_redundant", "Remove Redundant Exceptions",
         "Remove every kerning exception whose value equals the group value it overrides, so the group pair applies with the same result. Locked pairs are kept.",
         params=(ALL, MASTER), destructive=True, idempotent=True)
def kern_remove_redundant(doc, all_masters: bool = False, master: str = "") -> dict:
    data = doc.need()
    locks = _locked(doc)
    removed, kept = [], 0
    for i in _masters(doc, master, all_masters):
        m = data["masters"][i]
        rows = kernaudit.exceptions(m.get("kerning", {}), data.get("groups", {}), m["glyphs"], locks)
        for r in rows:
            if not r["redundant"]:
                continue
            if r["locked"]:
                kept += 1
                continue
            a, b = _member(doc, r["left"], "left"), _member(doc, r["right"], "right")
            _put(doc, i, a, b, None)
            removed.append({"master": m["name"], "left": r["left"], "right": r["right"]})
    return {"removed": len(removed), "pairs": removed[:500], "lockedKept": kept}
