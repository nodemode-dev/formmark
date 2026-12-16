import builtins
import re

from app.cmd.commands.glyph import MASTER, _have
from app.cmd.registry import CommandError, Param, command
from app.doc import kernaudit, kerning, model, outline, words

SIDE = Param("side", "string", "left for the glyphs' left side (they follow another glyph), right for their right side (another glyph follows them).", True, 5)
PAIRS = Param("pairs", "string", "Pairs separated by semicolons or new lines, each two names: glyphs, or groups as @NAME.", True, 200000)
LEFT = Param("left", "string", "The first glyph of the pair, or its group as @NAME.", True, 80)
RIGHT = Param("right", "string", "The second glyph of the pair, or its group as @NAME.", True, 80)
SIZE = 5000


def _names(text: str) -> list:
    return [n for n in re.split(r"[\s,]+", text or "") if n]


def _member(doc, name: str, position: str) -> str:
    data = doc.need()
    if name.startswith("@"):
        full = (kerning.FIRST if position == "left" else kerning.SECOND) + name[1:]
        if full not in data.get("groups", {}):
            raise CommandError("There is no %s kerning group %s." % ("first" if position == "left" else "second", name[1:]))
        return full
    if kerning.is_group(name):
        if name not in data.get("groups", {}):
            raise CommandError("There is no kerning group %s." % name)
        if (position == "left") != name.startswith(kerning.FIRST):
            raise CommandError("%s is a group for the other side of a pair." % name)
        return name
    return _have(doc, name)


def _pairs(doc, text: str) -> list:
    out = []
    for chunk in re.split(r"[;\n]+", text or ""):
        parts = chunk.split()
        if not parts:
            continue
        if len(parts) < 2:
            raise CommandError("Each pair needs two names: %s" % chunk.strip())
        out.append((_member(doc, parts[0], "left"), _member(doc, parts[1], "right"), parts[2:]))
    if not out:
        raise CommandError("Give at least one pair.")
    return out


def _masters(doc, master: str, all_masters: bool) -> list:
    data = doc.need()
    return list(range(len(data["masters"]))) if all_masters else [model.master_index(data, master or None)]


def _locked(doc) -> set:
    return set((doc.data.get("fea") or {}).get("kernLocks", []))


def _overrides(doc, i: int, left: str, right: str) -> bool:
    return bool(kernaudit.fallback(doc.data["masters"][i].get("kerning", {}), kerning.glyph_groups(doc.data.get("groups", {})), left, right)[2])


def _put(doc, i: int, left: str, right: str, value, keep_zero: bool = False) -> None:
    row = dict(doc.data["masters"][i].get("kerning", {}).get(left, {}))
    if value is None or (value == 0 and not (keep_zero and _overrides(doc, i, left, right))):
        row.pop(right, None)
    else:
        row[right] = outline._num(round(float(value)))
    if row:
        doc.set(("masters", i, "kerning", left), row)
    elif left in doc.data["masters"][i].get("kerning", {}):
        doc.delete(("masters", i, "kerning", left))


def _kind(left: str, right: str) -> str:
    lg, rg = kerning.is_group(left), kerning.is_group(right)
    return "groups" if lg and rg else "exception" if lg or rg else "glyphs"


def _label(name: str) -> str:
    return "@" + kerning.short(name) if kerning.is_group(name) else name


@command("kern.list", "Kerning Pairs",
         "List a master's kerning pairs with their value, whether each is a group pair, an exception or a glyph pair, whether it is locked and whether it is right-to-left (pairs are in logical order); filter by a name, kind or value, sort, and page.",
         params=(MASTER, Param("filter", "string", "Only pairs with this text in either name.", False, 80),
                 Param("kind", "string", "groups, exception, glyphs, rtl (right-to-left pairs only) or all; all when left out.", False, 10),
                 Param("sort", "string", "left, right, value or -value; left when left out.", False, 10),
                 Param("min", "number", "Only values at or above this.", False), Param("max", "number", "Only values at or below this.", False),
                 Param("offset", "integer", "Skip this many pairs.", False), Param("limit", "integer", "At most this many pairs, up to 5,000; 500 when left out.", False)),
         read_only=True, destructive=False, idempotent=True)
def kern_list(doc, master: str = "", filter: str = "", kind: str = "", sort: str = "", min: float | None = None, max: float | None = None, offset: int = 0, limit: int = 500) -> dict:
    data = doc.need()
    i = model.master_index(data, master or None)
    locks = _locked(doc)
    rows = []
    low = (filter or "").lower()
    glyphs, groups = data["masters"][i]["glyphs"], data.get("groups", {})
    rtl_only = kind == "rtl"
    for left, rights in data["masters"][i].get("kerning", {}).items():
        for right, value in rights.items():
            k = _kind(left, right)
            if kind and kind not in ("all", "rtl") and k != kind:
                continue
            if low and low not in left.lower() and low not in right.lower():
                continue
            if (min is not None and value < min) or (max is not None and value > max):
                continue
            rtl = kerning.is_rtl(left, right, glyphs, groups)
            if rtl_only and not rtl:
                continue
            rows.append({"left": _label(left), "right": _label(right), "value": value, "kind": k, "locked": "%s %s" % (left, right) in locks, "rtl": rtl})
    keys = {"right": lambda r: (r["right"], r["left"]), "value": lambda r: (r["value"], r["left"]), "-value": lambda r: (-r["value"], r["left"])}
    rows.sort(key=keys.get(sort, lambda r: (r["left"], r["right"])))
    limit = builtins.min(builtins.max(int(limit or 500), 1), SIZE)
    return {"count": len(rows), "offset": offset, "pairs": rows[offset: offset + limit]}


@command("kern.resolve", "Kerning in Text",
         "Answer the kerning between each pair of neighbouring glyphs in a line, as the font will apply it: a glyph pair first, then an exception, then the group pair. Each answer names where the value comes from and the groups involved.",
         params=(Param("names", "string", "Glyph names in reading order, separated by spaces.", True, 40000), MASTER),
         read_only=True, destructive=False, idempotent=True)
def kern_resolve(doc, names: str, master: str = "") -> dict:
    data = doc.need()
    i = model.master_index(data, master or None)
    seq = [n for n in _names(names) if n in data["masters"][i]["glyphs"]][:4000]
    of = kerning.glyph_groups(data.get("groups", {}))
    table = data["masters"][i].get("kerning", {})
    locks = _locked(doc)
    out = []
    for a, b in zip(seq, seq[1:]):
        value, source, l, r = kerning.resolve(table, of, a, b)
        out.append({"left": a, "right": b, "value": value, "source": source, "leftGroup": kerning.short(of.get(a, {}).get("right", "")),
                    "rightGroup": kerning.short(of.get(b, {}).get("left", "")), "locked": "%s %s" % (l, r) in locks, "pair": [_label(l), _label(r)],
                    "rtl": kerning.is_rtl(a, b, data["masters"][i]["glyphs"])})
    return {"pairs": out}


@command("kern.set", "Set Kerning",
         "Set the kerning of one pair: two glyphs, a glyph and a group (an exception), or two groups, written as @NAME. A value of 0 removes the pair. Locked pairs are left alone unless force is true.",
         params=(LEFT, RIGHT, Param("value", "number", "The kerning in units; negative moves the glyphs closer.", True),
                 Param("delta", "boolean", "true adds the value to the pair's current value.", False),
                 Param("all_masters", "boolean", "true changes every master.", False), Param("force", "boolean", "true changes a locked pair too.", False), MASTER),
         destructive=False, idempotent=False)
def kern_set(doc, left: str, right: str, value: float, delta: bool = False, all_masters: bool = False, force: bool = False, master: str = "") -> dict:
    a, b = _member(doc, left, "left"), _member(doc, right, "right")
    if "%s %s" % (a, b) in _locked(doc) and not force:
        raise CommandError("The pair %s %s is locked; unlock it or set force." % (_label(a), _label(b)))
    out = []
    for i in _masters(doc, master, all_masters):
        now = doc.data["masters"][i].get("kerning", {}).get(a, {}).get(b, 0)
        new = now + value if delta else value
        _put(doc, i, a, b, new)
        out.append({"master": doc.data["masters"][i]["name"], "value": outline._num(round(new))})
    return {"left": _label(a), "right": _label(b), "kind": _kind(a, b), "masters": out}


@command("kern.adjust", "Adjust Kerning",
         "Add to the kerning that applies between two glyphs, where it applies: the glyph pair or exception if there is one, otherwise the group pair when both glyphs are in groups, otherwise a new glyph pair. level forces groups, exception or glyphs.",
         params=(Param("left", "string", "The first glyph.", True, 63), Param("right", "string", "The second glyph.", True, 63),
                 Param("delta", "number", "Units to add; negative tightens.", True),
                 Param("level", "string", "auto, groups, exception or glyphs; auto when left out.", False, 10), MASTER),
         destructive=False, idempotent=False)
def kern_adjust(doc, left: str, right: str, delta: float, level: str = "auto", master: str = "") -> dict:
    data = doc.need()
    _have(doc, left), _have(doc, right)
    i = model.master_index(data, master or None)
    of = kerning.glyph_groups(data.get("groups", {}))
    table = data["masters"][i].get("kerning", {})
    value, source, l, r = kerning.resolve(table, of, left, right)
    lg, rg = of.get(left, {}).get("right"), of.get(right, {}).get("left")
    if level == "groups":
        if not (lg and rg):
            raise CommandError("Both glyphs need kerning groups for a group pair.")
        a, b = lg, rg
    elif level == "exception":
        a, b = (left, rg) if rg else (lg, right) if lg else (left, right)
    elif level == "glyphs":
        a, b = left, right
    elif source:
        a, b = l, r
    else:
        a, b = (lg or left), (rg or right)
    if "%s %s" % (a, b) in _locked(doc):
        raise CommandError("The pair %s %s is locked." % (_label(a), _label(b)))
    rank = {"glyphs": 3, "exception": 2, "groups": 1, "": 0}
    base = table.get(a, {}).get(b)
    if base is None:
        base = value if rank[_kind(a, b)] > rank[source] else 0
    _put(doc, i, a, b, base + delta, keep_zero=True)
    return {"left": _label(a), "right": _label(b), "kind": _kind(a, b), "value": outline._num(round(base + delta))}


@command("kern.lock", "Lock Kerning Pairs", "Lock or unlock pairs so bulk changes, scaling, copying and kern.set leave them alone.",
         params=(PAIRS, Param("locked", "boolean", "false unlocks; true when left out.", False)), destructive=False, idempotent=True)
def kern_lock(doc, pairs: str, locked: bool = True) -> dict:
    fea = dict(doc.data.get("fea") or model.default_fea())
    have = set(fea.get("kernLocks", []))
    for a, b, _ in _pairs(doc, pairs):
        (have.add if locked else have.discard)("%s %s" % (a, b))
    fea["kernLocks"] = sorted(have)
    doc.set(("fea",), model.clean_fea(fea))
    return {"locked": len(have)}


@command("kern.bulk", "Change Kerning Pairs",
         "Change many pairs at once: set them to a value, add to them, scale them or delete them. Locked pairs are skipped and listed.",
         params=(PAIRS, Param("op", "string", "set, add, scale or delete.", True, 8), Param("value", "number", "The value to set or add, or the factor to scale by.", False),
                 Param("all_masters", "boolean", "true changes every master.", False), MASTER),
         destructive=True, idempotent=False)
def kern_bulk(doc, pairs: str, op: str, value: float = 0, all_masters: bool = False, master: str = "") -> dict:
    if op not in ("set", "add", "scale", "delete"):
        raise CommandError("op is set, add, scale or delete.")
    locks = _locked(doc)
    changed, skipped = 0, []
    for a, b, rest in _pairs(doc, pairs):
        if "%s %s" % (a, b) in locks:
            skipped.append("%s %s" % (_label(a), _label(b)))
            continue
        own = float(rest[0]) if op == "set" and rest and re.match(r"^-?\d+(\.\d+)?$", rest[0]) else value
        for i in _masters(doc, master, all_masters):
            now = doc.data["masters"][i].get("kerning", {}).get(a, {}).get(b)
            if op != "set" and now is None:
                continue
            new = None if op == "delete" else own if op == "set" else now + value if op == "add" else kerning.scaled(now, value)
            _put(doc, i, a, b, new)
            changed += 1
    return {"changed": changed, "skipped": skipped}


@command("kern.groups", "Kerning Groups",
         "List the kerning groups with their members, and each glyph's left and right group. A glyph's left group is used when it follows another glyph; its right group when another glyph follows it.",
         params=(), read_only=True, destructive=False, idempotent=True)
def kern_groups(doc) -> dict:
    data = doc.need()
    groups = []
    for name, members in sorted(data.get("groups", {}).items()):
        if kerning.is_group(name):
            groups.append({"name": kerning.short(name), "side": kerning.side_of(name), "members": list(members)})
    of = kerning.glyph_groups(data.get("groups", {}))
    return {"groups": groups, "glyphs": {g: {k: kerning.short(v) for k, v in sides.items()} for g, sides in of.items()}}


@command("kern.group", "Set Kerning Group",
         "Put glyphs in a kerning group for one side, taking them out of any other group on that side; with replace true the group holds exactly these glyphs, and an empty list with replace removes the group and its pairs.",
         params=(SIDE, Param("name", "string", "The group's short name, like A or O.", True, 60), Param("glyphs", "string", "Glyph names separated by spaces or commas.", False, 40000),
                 Param("replace", "boolean", "true makes the group exactly these glyphs.", False), Param("remove", "boolean", "true takes these glyphs out of the group instead.", False)),
         destructive=True, idempotent=False)
def kern_group(doc, side: str, name: str, glyphs: str = "", replace: bool = False, remove: bool = False) -> dict:
    if side not in ("left", "right"):
        raise CommandError("side is left or right.")
    if not re.match(r"^[A-Za-z0-9_.\-]{1,60}$", name):
        raise CommandError("A group name is letters, digits, dots, hyphens and underscores.")
    full = kerning.group_name(side, name)
    members = [_have(doc, g) for g in _names(glyphs)]
    groups = doc.data.get("groups", {})
    prefix = kerning.FIRST if side == "right" else kerning.SECOND
    if replace and not members:
        if full in groups:
            doc.delete(("groups", full))
            for i, m in enumerate(doc.data["masters"]):
                for left in list(m.get("kerning", {})):
                    if left == full:
                        doc.delete(("masters", i, "kerning", left))
                    elif full in m["kerning"][left]:
                        _put(doc, i, left, full, None)
        return {"group": name, "side": side, "members": [], "removed": True}
    current = list(groups.get(full, []))
    if remove:
        new = [g for g in current if g not in members]
    else:
        for other, those in list(groups.items()):
            if other != full and other.startswith(prefix) and any(g in those for g in members):
                rest = [g for g in those if g not in members]
                doc.set(("groups", other), rest)
        new = members if replace else current + [g for g in members if g not in current]
    doc.set(("groups", full), new)
    return {"group": name, "side": side, "members": new}


@command("kern.rename_group", "Rename Kerning Group", "Rename a kerning group and every pair that uses it.",
         params=(SIDE, Param("name", "string", "The group's short name now.", True, 60), Param("new_name", "string", "The new short name.", True, 60)),
         destructive=False, idempotent=False)
def kern_rename_group(doc, side: str, name: str, new_name: str) -> dict:
    old, new = kerning.group_name(side, name), kerning.group_name(side, new_name)
    groups = doc.data.get("groups", {})
    if old not in groups:
        raise CommandError("There is no %s group %s." % (side, name))
    if new in groups:
        raise CommandError("There is already a %s group %s." % (side, new_name))
    if not re.match(r"^[A-Za-z0-9_.\-]{1,60}$", new_name):
        raise CommandError("A group name is letters, digits, dots, hyphens and underscores.")
    doc.set(("groups", new), list(groups[old]))
    doc.delete(("groups", old))
    for i, m in enumerate(doc.data["masters"]):
        table = m.get("kerning", {})
        if old in table:
            doc.set(("masters", i, "kerning", new), dict(table[old]))
            doc.delete(("masters", i, "kerning", old))
        for left in list(doc.data["masters"][i].get("kerning", {})):
            row = doc.data["masters"][i]["kerning"][left]
            if old in row:
                fresh = {(new if k == old else k): v for k, v in row.items()}
                doc.set(("masters", i, "kerning", left), fresh)
    locks = [x.replace(old, new) for x in _locked(doc)]
    fea = dict(doc.data.get("fea") or model.default_fea())
    fea["kernLocks"] = locks
    doc.set(("fea",), model.clean_fea(fea))
    return {"group": new_name, "side": side}


@command("kern.copy_master", "Copy Kerning Between Masters",
         "Copy one master's kerning into another, scaled by a factor; replace true clears the target's unlocked pairs first. Locked pairs in the target keep their values.",
         params=(Param("source", "string", "The master to copy from.", True, 63), Param("target", "string", "The master to copy into.", True, 63),
                 Param("scale", "number", "Multiply each value; 1 when left out.", False), Param("replace", "boolean", "true clears the target's unlocked pairs first.", False)),
         destructive=True, idempotent=False)
def kern_copy_master(doc, source: str, target: str, scale: float = 1.0, replace: bool = False) -> dict:
    data = doc.need()
    s, t = model.master_index(data, source), model.master_index(data, target)
    if s == t:
        raise CommandError("Choose two different masters.")
    locks = _locked(doc)
    if replace:
        for left, rights in list(data["masters"][t].get("kerning", {}).items()):
            for right in list(rights):
                if "%s %s" % (left, right) not in locks:
                    _put(doc, t, left, right, None)
    n = 0
    for left, rights in data["masters"][s].get("kerning", {}).items():
        for right, value in rights.items():
            if "%s %s" % (left, right) in locks:
                continue
            _put(doc, t, left, right, kerning.scaled(value, scale or 1.0))
            n += 1
    return {"copied": n, "target": data["masters"][t]["name"]}


@command("kern.scale", "Scale Kerning", "Multiply every unlocked pair of a master by a factor.",
         params=(Param("factor", "number", "The factor, like 0.9 or 1.1.", True), MASTER), destructive=False, idempotent=False)
def kern_scale(doc, factor: float, master: str = "") -> dict:
    data = doc.need()
    i = model.master_index(data, master or None)
    locks = _locked(doc)
    n = 0
    for left, rights in list(data["masters"][i].get("kerning", {}).items()):
        row = {r: (v if "%s %s" % (left, r) in locks else kerning.scaled(v, factor)) for r, v in rights.items()}
        row = {r: v for r, v in row.items() if v}
        if row:
            doc.set(("masters", i, "kerning", left), row)
        else:
            doc.delete(("masters", i, "kerning", left))
        n += len(rights)
    return {"pairs": n}


@command("kern.words", "Kerning Words",
         "Answer words from FormMark's word lists that hold a pair of characters, for checking kerning in real text, with control strings at the end. Languages: en, de, fr, es, nl, pl, cs, tr, el, ru, ar, he.",
         params=(Param("left", "string", "The first character.", False, 4), Param("right", "string", "The second character.", False, 4),
                 Param("language", "string", "A language code; all when left out.", False, 4)), read_only=True, destructive=False, idempotent=True)
def kern_words(doc, left: str = "", right: str = "", language: str = "") -> dict:
    if not left and not right:
        return {"languages": {k: v[0] for k, v in words.LANGUAGES.items()}, "words": words.words(language) if language else []}
    return {"words": words.with_pair(left, right, language)}


@command("assist.space", "Propose Spacing",
         "Propose left and right sidebearings for glyphs by rule: the white space beside each glyph, measured in slices and limited to a depth, is matched to a reference glyph (H for capitals, n for lowercase, zero for figures). Nothing changes; apply the proposals with glyph.set_metrics.",
         params=(Param("names", "string", "Glyph names separated by spaces or commas.", True, 40000), Param("reference", "string", "One reference glyph for all; chosen per glyph when left out.", False, 63),
                 Param("depth", "number", "How deep into a glyph's side white space counts, as a share of the x-height; 0.15 when left out.", False), MASTER),
         read_only=True, destructive=False, idempotent=True)
def assist_space(doc, names: str, reference: str = "", depth: float = 0.15, master: str = "") -> dict:
    data = doc.need()
    i = model.master_index(data, master or None)
    targets = [_have(doc, n) for n in _names(names)][:2000]
    m = data["masters"][i]
    return {"proposals": kerning.space_proposals(targets, m["glyphs"], m["info"], float(depth or 0.15), reference)}


@command("assist.kern", "Propose Kerning",
         "Propose kerning for chosen glyph pairs by rule: the white space between the two glyphs, measured in slices and limited to a depth, is matched to the space between two n or two H. Values are rounded to 5 units and small ones dropped. Nothing changes; apply the proposals with kern.bulk.",
         params=(Param("pairs", "string", "Glyph pairs separated by semicolons, like A V; T o.", True, 40000),
                 Param("depth", "number", "How deep white space counts, as a share of the x-height; 0.25 when left out.", False), MASTER),
         read_only=True, destructive=False, idempotent=True)
def assist_kern(doc, pairs: str, depth: float = 0.25, master: str = "") -> dict:
    data = doc.need()
    i = model.master_index(data, master or None)
    want = []
    for chunk in re.split(r"[;\n]+", pairs):
        parts = chunk.split()
        if len(parts) >= 2:
            want.append((_have(doc, parts[0]), _have(doc, parts[1])))
    m = data["masters"][i]
    of = kerning.glyph_groups(data.get("groups", {}))
    current = {(a, b): kerning.resolve(m.get("kerning", {}), of, a, b)[0] for a, b in want}
    return {"proposals": kerning.kern_proposals(want[:5000], m["glyphs"], m["info"], current, float(depth or 0.25))}
