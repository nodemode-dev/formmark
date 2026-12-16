import re

from app.cmd.registry import CommandError, Param, command

LIMIT = 200
NODE = re.compile(r"^(\d{1,5}):(\d{1,6})$")
NAME = Param("name", "string", "The selection's name, like Stems or Accented capitals.", True, 60)
GLYPH = Param("glyph", "string", "For a selection of nodes: the glyph they are in; leave out for a set of glyphs.", False, 63)


def clean(value) -> list:
    out, seen = [], set()
    for s in value if isinstance(value, list) else []:
        if not isinstance(s, dict) or not str(s.get("name") or "").strip():
            continue
        name = str(s["name"]).strip()[:60]
        glyph = str(s.get("glyph") or "")[:63]
        if (name, glyph) in seen:
            continue
        seen.add((name, glyph))
        if glyph:
            nodes = [n for n in s.get("nodes") or [] if isinstance(n, str) and NODE.match(n)][:20000]
            out.append({"name": name, "glyph": glyph, "nodes": nodes})
        else:
            out.append({"name": name, "glyphs": [g for g in s.get("glyphs") or [] if isinstance(g, str)][:40000]})
    return out[:LIMIT]


def _all(doc) -> list:
    return clean(doc.need().get("selections"))


def follow_rename(doc, mapping: dict) -> None:
    raw = doc.need().get("selections")
    if not raw or not mapping:
        return
    items = clean(raw)
    moved = []
    for s in items:
        if s.get("glyph"):
            moved.append({**s, "glyph": mapping.get(s["glyph"], s["glyph"])})
        else:
            moved.append({**s, "glyphs": list(dict.fromkeys(mapping.get(g, g) for g in s["glyphs"]))})
    if moved != items:
        doc.set(("selections",), moved)


def _find(items: list, name: str, glyph: str) -> int:
    for i, s in enumerate(items):
        if s["name"] == name.strip() and s.get("glyph", "") == glyph:
            return i
    return -1


def _row(s: dict, have: dict) -> dict:
    if s.get("glyph"):
        return {"name": s["name"], "glyph": s["glyph"], "count": len(s["nodes"]), "kind": "nodes", "missing": s["glyph"] not in have}
    return {"name": s["name"], "count": len(s["glyphs"]), "kind": "glyphs", "missing": sum(1 for g in s["glyphs"] if g not in have)}


@command("selection.save", "Save Selection",
         "Name and keep a set of glyphs, or a set of nodes in one glyph, in the project, to recall later; a selection of the same name is replaced.",
         params=(NAME, Param("glyphs", "string", "The glyph names, separated by spaces or commas.", False, 400000), GLYPH,
                 Param("nodes", "string", "For a node selection: contour:point pairs counted from 0, like 0:3 0:4 1:0.", False, 200000)),
         destructive=False, idempotent=True)
def save(doc, name: str, glyphs: str = "", glyph: str = "", nodes: str = "") -> dict:
    data = doc.need()
    have = data["masters"][0]["glyphs"]
    if not name.strip():
        raise CommandError("A saved selection needs a name.")
    items = _all(doc)
    if glyph:
        if glyph not in have:
            raise CommandError("There is no glyph %s." % glyph)
        keys = [k for k in re.split(r"[\s,]+", nodes or "") if k]
        bad = [k for k in keys if not NODE.match(k)]
        if bad or not keys:
            raise CommandError("nodes are contour:point pairs like 0:3 1:0." if bad else "Give the nodes to keep.")
        entry = {"name": name.strip()[:60], "glyph": glyph, "nodes": list(dict.fromkeys(keys))}
    else:
        names = list(dict.fromkeys(n for n in re.split(r"[\s,]+", glyphs or "") if n))
        missing = [n for n in names if n not in have]
        if missing:
            raise CommandError("There is no glyph %s." % ", ".join(missing[:8]))
        if not names:
            raise CommandError("Give the glyphs to keep.")
        entry = {"name": name.strip()[:60], "glyphs": names}
    at = _find(items, name, glyph)
    if at >= 0:
        items[at] = entry
    elif len(items) >= LIMIT:
        raise CommandError("A project keeps at most %d saved selections; delete one first." % LIMIT)
    else:
        items.append(entry)
    doc.set(("selections",), items)
    return _row(entry, have) | {"replaced": at >= 0}


@command("selection.list", "List Saved Selections",
         "List the project's saved selections: sets of glyphs and, for each glyph, sets of nodes, with how many each holds and how many of their glyphs are gone.",
         params=(Param("glyph", "string", "Only this glyph's node selections, with the glyph sets.", False, 63),), read_only=True, destructive=False, idempotent=True)
def listing(doc, glyph: str = "") -> dict:
    have = doc.need()["masters"][0]["glyphs"]
    rows = [_row(s, have) for s in _all(doc) if not glyph or s.get("glyph", "") in ("", glyph)]
    return {"selections": rows}


@command("selection.get", "Recall Selection",
         "Answer a saved selection's glyphs (those still in the project), or a node selection's nodes (those the glyph still has in its first master).",
         params=(NAME, GLYPH), read_only=True, destructive=False, idempotent=True)
def get(doc, name: str, glyph: str = "") -> dict:
    data = doc.need()
    have = data["masters"][0]["glyphs"]
    items = _all(doc)
    at = _find(items, name, glyph)
    if at < 0:
        raise CommandError("There is no saved selection %s%s." % (name, " in %s" % glyph if glyph else ""))
    s = items[at]
    if not glyph:
        return {"name": s["name"], "glyphs": [g for g in s["glyphs"] if g in have], "gone": [g for g in s["glyphs"] if g not in have]}
    if glyph not in have:
        raise CommandError("There is no glyph %s." % glyph)
    contours = have[glyph].get("contours", [])
    ok = [k for k in s["nodes"] if int(k.split(":")[0]) < len(contours) and int(k.split(":")[1]) < len(contours[int(k.split(":")[0])])]
    return {"name": s["name"], "glyph": glyph, "nodes": ok, "gone": len(s["nodes"]) - len(ok)}


@command("selection.delete", "Delete Saved Selection", "Delete a saved selection from the project.",
         params=(NAME, GLYPH), destructive=True, idempotent=True)
def delete(doc, name: str, glyph: str = "") -> dict:
    items = _all(doc)
    at = _find(items, name, glyph)
    if at < 0:
        raise CommandError("There is no saved selection %s." % name)
    items.pop(at)
    doc.set(("selections",), items)
    return {"deleted": name}


@command("selection.rename", "Rename Saved Selection", "Give a saved selection a new name.",
         params=(NAME, Param("new_name", "string", "The new name.", True, 60), GLYPH), destructive=False, idempotent=True)
def rename(doc, name: str, new_name: str, glyph: str = "") -> dict:
    items = _all(doc)
    at = _find(items, name, glyph)
    if at < 0:
        raise CommandError("There is no saved selection %s." % name)
    if not new_name.strip():
        raise CommandError("A saved selection needs a name.")
    if _find(items, new_name, glyph) >= 0 and new_name.strip() != name.strip():
        raise CommandError("There is already a saved selection %s." % new_name.strip())
    items[at] = {**items[at], "name": new_name.strip()[:60]}
    doc.set(("selections",), items)
    return {"name": new_name.strip()}
