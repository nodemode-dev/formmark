import copy

from app.cmd.commands.glyph import MASTER, NAME, _have
from app.cmd.commands.icon import _restroke
from app.cmd.commands.reshape import POINTS_MAX, _lines, _pairs, _shape, _stroke
from app.cmd.registry import CommandError, Param, command
from app.doc import handles, model, outline

PICKS = Param("points", "string", "Points as contour:point pairs separated by commas, like 0:3,1:7; the whole glyph when left out.", False, POINTS_MAX)
EVERY = Param("all_masters", "boolean", "true does the same in every master whose points match; the others are named.", False)


def _put(doc, i: int, name: str, contours: list) -> None:
    g = doc.data["masters"][i]["glyphs"][name]
    stroke = _stroke(g)
    if stroke:
        _restroke(doc, i, name, {**copy.deepcopy(stroke), "source": contours})
        return
    doc.set(("masters", i, "glyphs", name), {**copy.deepcopy(g), "contours": contours})


def _cubic_only(contours: list) -> None:
    if any(p.get("type") == "qcurve" for c in contours for p in c):
        raise CommandError("This glyph has TrueType curves, whose handles are shared between points; convert it first with Convert to Cubic Curves (path.to_cubic).")


def _each(doc, name: str, points: str, master: str, all_masters: bool, work) -> dict:
    data = doc.need()
    _have(doc, name)
    first = model.master_index(data, master or None)
    base = _lines(data["masters"][first]["glyphs"][name])
    _cubic_only(base)
    picks = _pairs(points, base) if points.strip() else None
    done, skipped, count = [], [], 0
    for i in [first] + [k for k in range(len(data["masters"])) if all_masters and k != first]:
        own = _lines(data["masters"][i]["glyphs"][name])
        if i != first and _shape(own) != _shape(base):
            skipped.append(data["masters"][i]["name"])
            continue
        fresh, n = work(own, picks)
        if n:
            _put(doc, i, name, fresh)
            done.append(data["masters"][i]["name"])
        if i == first:
            count = n
    return {"name": name, "master": data["masters"][first]["name"], "changed": count, "masters": done, "skipped": skipped}


@command("path.add_handles", "Add Handles",
         "Give the straight segments at the chosen points curve handles, a third of the way along, so they can be bent; the shape stays the same until a handle moves. With both ends of a segment chosen, only that segment. Handles of no length are drawn out too.",
         params=(NAME, PICKS, EVERY, MASTER), destructive=False, idempotent=True)
def add_handles(doc, name: str, points: str = "", all_masters: bool = False, master: str = "") -> dict:
    return _each(doc, name, points, master, all_masters, handles.add)


@command("path.remove_handles", "Remove Handles",
         "Take away the handles of the chosen points, or the chosen handles themselves; a segment left without any becomes a straight line.",
         params=(NAME, PICKS, EVERY, MASTER), destructive=False, idempotent=True)
def remove_handles(doc, name: str, points: str = "", all_masters: bool = False, master: str = "") -> dict:
    return _each(doc, name, points, master, all_masters, handles.remove)


@command("path.to_cubic", "Convert to Cubic Curves",
         "Turn the TrueType (quadratic) curves of glyphs into exact cubic ones with two handles each, in every master, so they can be balanced, slid, matched and drawn into. A built TTF gets TrueType curves again.",
         params=(Param("names", "string", "Only these glyphs, separated by spaces or commas; every glyph when left out.", False, 40000),), destructive=False, idempotent=True)
def to_cubic(doc, names: str = "") -> dict:
    data = doc.need()
    targets = [_have(doc, n) for n in names.replace(",", " ").split()] or list(data["glyphOrder"])
    done = set()
    for n in targets:
        for i, m in enumerate(data["masters"]):
            if outline.has_quadratic(m["glyphs"][n]):
                doc.set(("masters", i, "glyphs", n), copy.deepcopy(outline.to_cubic(m["glyphs"][n])))
                done.add(n)
    return {"converted": len(done)}


@command("path.balance", "Balance Handles",
         "Even out the two handles of each chosen curve: both reach the same share of the way to the place where they would meet, so the curve's fullness stays and its tension is even. S-shaped segments are left alone.",
         params=(NAME, PICKS, EVERY, MASTER), destructive=False, idempotent=True)
def balance(doc, name: str, points: str = "", all_masters: bool = False, master: str = "") -> dict:
    return _each(doc, name, points, master, all_masters, handles.balance)


@command("path.slide_point", "Slide Point",
         "Move an on-curve point along its outline and keep the shape: the segment behind it grows or shrinks to follow the same curve. A corner between straight lines moves along the line.",
         params=(NAME, Param("point", "string", "The point as contour:point, like 0:3.", True, 20),
                 Param("amount", "number", "How far along the segment, from 0 (stay) to 1 (the next point); negative goes towards the point before.", True), EVERY, MASTER),
         destructive=False, idempotent=False)
def slide_point(doc, name: str, point: str, amount: float, all_masters: bool = False, master: str = "") -> dict:
    if not 0 < abs(amount) < 1:
        raise CommandError("amount is between -1 and 1, and not 0.")
    data = doc.need()
    _have(doc, name)
    base = _lines(data["masters"][model.master_index(data, master or None)]["glyphs"][name])
    picks = _pairs(point, base)
    if len(picks) != 1:
        raise CommandError("Choose one point, like 0:3.")
    pick = next(iter(picks))
    if not base[pick[0]][pick[1]].get("type"):
        raise CommandError("%s is a handle; choose a point on the outline." % point)
    if not handles.closed(base[pick[0]]) and pick[1] in (0, len(base[pick[0]]) - 1):
        raise CommandError("The end of an open contour has nothing to slide along.")

    def work(own, _picks):
        fresh = handles.slide(own, pick, abs(amount), amount > 0)
        return fresh, int(fresh != own)

    return _each(doc, name, point, master, all_masters, work)
