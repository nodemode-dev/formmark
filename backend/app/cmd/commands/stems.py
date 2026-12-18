import json

from app.cmd.registry import CommandError, Param, command
from app.doc import model, tthints
from app.doc import stems as stemlib
from app.doc.model import ModelError

ONE_MASTER = Param("master", "string", "The master's name; the first master when left out.", False, 63)
ALL_MASTERS = Param("all_masters", "boolean", "true does it in every master; the given or first master only when left out.", False)
MOST = Param("most", "integer", "How many of the most common widths to take per direction, from 1 to 6; 2 for stems.auto and 4 for stems.list when left out.", False)
AXES = (("v", "x"), ("h", "y"))


def _masters(data: dict, master: str, all_masters: bool) -> list:
    return list(range(len(data["masters"]))) if all_masters else [model.master_index(data, master or None)]


def _most(most, default: int) -> int:
    if most is None:
        return default
    if not 1 <= most <= 6:
        raise CommandError("most is from 1 to 6.")
    return most


def _proposed(doc, i: int, most: int) -> dict:
    data = doc.data
    upm = float(data["masters"][i]["info"].get("unitsPerEm", 1000))
    measured = stemlib._measured(data, doc.revision, i)
    out = {}
    for d, axis in AXES:
        widths = [s["width"] for found in measured.values() for s in found if s["dir"] == d]
        out[axis] = {"count": len(widths), "widths": stemlib.dominant(widths, upm, most)}
    return out


def _same(a: float, b: float) -> bool:
    return abs(a - b) <= stemlib.auto_threshold(min(a, b))


def _view(doc, i: int, most: int) -> dict:
    data = doc.data
    own, automatic = tthints.standard_stems(data, i, doc.revision)
    if not most:
        return {"master": data["masters"][i]["name"], "stems": own, "automatic": automatic}
    proposed = _proposed(doc, i, most)
    for axis, side in proposed.items():
        for w in side["widths"]:
            hit = next((s for s in own if s["axis"] == axis and _same(s["width"], w["width"])), None)
            if hit:
                w["standard"] = hit["name"]
    return {"master": data["masters"][i]["name"], "stems": own, "automatic": automatic,
            "proposed": proposed, "glyphs": len(data["glyphOrder"])}


def _store(doc, i: int, items: list) -> None:
    try:
        clean = tthints.set_stems(doc.data["masters"][i], items)
    except ModelError as exc:
        raise CommandError(str(exc)) from None
    doc.set(("masters", i, "ttHinting"), clean)


def _free(items: list, axis: str) -> str:
    prefix = "X" if axis == "x" else "Y"
    taken = {s["name"] for s in items}
    k = 1
    while "%s%d" % (prefix, k) in taken:
        k += 1
    return "%s%d" % (prefix, k)


@command("stems.list", "Standard Stems",
         "List a master's standard stems (named vertical stems on the x axis and horizontal stems on the y axis, in font units), whether they are stored or still measured automatically, and the widths measured most often across the font, proposed as standard stems. The same stems drive the canvas's stem suggestions, TrueType hinting and the CFF stem snap values.",
         params=(ONE_MASTER, ALL_MASTERS, MOST, Param("measure", "boolean", "false skips measuring the font, so only the standard stems come back, quickly; true when left out.", False)),
         read_only=True, destructive=False, idempotent=True)
def stems_list(doc, master: str = "", all_masters: bool = False, most: int | None = None, measure: bool = True) -> dict:
    data = doc.need()
    n = _most(most, 4) if measure else 0
    return {"masters": [_view(doc, i, n) for i in _masters(data, master, all_masters)]}


@command("stems.set", "Set Standard Stems",
         "Set a master's standard stems as a list: each is {name, axis, width}, axis x for vertical stems (measured across, left to right) and y for horizontal stems. Alignment zones are kept as they are. An empty list keeps no standard stems.",
         params=(Param("stems", "string", "The stems as a JSON list, like [{\"name\": \"X1\", \"axis\": \"x\", \"width\": 84}, {\"name\": \"Y1\", \"axis\": \"y\", \"width\": 72}].", True, 20000),
                 ONE_MASTER, ALL_MASTERS),
         destructive=False, idempotent=True)
def stems_set(doc, stems: str, master: str = "", all_masters: bool = False) -> dict:
    data = doc.need()
    try:
        items = json.loads(stems)
    except ValueError:
        raise CommandError("stems is not JSON.") from None
    if not isinstance(items, list):
        raise CommandError("stems is a JSON list.")
    targets = _masters(data, master, all_masters)
    for i in targets:
        _store(doc, i, items)
    return {"masters": [_view(doc, i, 0) for i in targets]}


@command("stems.auto", "Auto Stems",
         "Measure the stems of every glyph in a master and make the widths used most often its standard stems, named X1, X2 for vertical and Y1, Y2 for horizontal stems. With merge true, the stems already in the list stay and only widths not close to one of them are added. Run it again after drawing more glyphs to refine the list.",
         params=(ONE_MASTER, ALL_MASTERS, MOST, Param("merge", "boolean", "true keeps the current stems and adds the new widths; false replaces the list.", False)),
         destructive=False, idempotent=True)
def stems_auto(doc, master: str = "", all_masters: bool = False, most: int | None = None, merge: bool = False) -> dict:
    data = doc.need()
    n = _most(most, 2)
    out = []
    for i in _masters(data, master, all_masters):
        current = list(tthints.standard_stems(data, i, doc.revision)[0]) if merge else []
        proposed = _proposed(doc, i, n)
        added = []
        for _, axis in AXES:
            for w in proposed[axis]["widths"]:
                width = round(w["width"])
                if width <= 0 or any(s["axis"] == axis and _same(s["width"], width) for s in current):
                    continue
                stem = {"name": _free(current, axis), "axis": axis, "width": width}
                current.append(stem)
                added.append(stem)
        current.sort(key=lambda s: s["axis"])
        _store(doc, i, current)
        out.append({**_view(doc, i, 0), "added": added})
    return {"masters": out}
