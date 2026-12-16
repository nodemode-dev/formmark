import copy
import json
import re

from app.build import ttauto, tthint
from app.cmd.commands.glyph import MASTER, NAME
from app.cmd.registry import CommandError, Param, command
from app.doc import model, tthints

ALL_MASTERS = Param("all_masters", "boolean", "true does it in every master; the given or first master only when left out.", False)


def _glyph(doc, name: str, master: str) -> tuple:
    data = doc.need()
    if name not in data["masters"][0]["glyphs"]:
        raise CommandError("There is no glyph %s." % name)
    i = model.master_index(data, master or None)
    return data, i, data["masters"][i]["glyphs"][name]


def _settings(doc, i: int) -> dict:
    return tthints.effective(doc.data, i, doc.revision)[0]


def _json(text: str, what: str):
    try:
        return json.loads(text)
    except ValueError:
        raise CommandError("%s is not JSON." % what) from None


def _view(doc, name: str, i: int) -> dict:
    data = doc.data
    g = data["masters"][i]["glyphs"][name]
    hints = tthints.loose_hints(g.get("ttHints"))
    settings = tthint.settings_view(data, i, doc.revision)
    rows = []
    for k, h in enumerate(hints):
        missing = [h[p] for p in tthints.POINTS[h["cmd"]] if tthints.point_at(g, h[p]) is None]
        rows.append({"index": k, **h, **({"missing": missing} if missing else {})})
    return {"name": name, "master": data["masters"][i]["name"], "hints": rows, "count": len(rows), "zones": settings["zones"],
            "stems": settings["stems"], "automaticZones": settings["auto"]}


def _store(doc, name: str, i: int, glyph: dict, hints: list) -> None:
    g = copy.deepcopy(glyph)
    if hints:
        g["ttHints"] = hints
    else:
        g.pop("ttHints", None)
    doc.set(("masters", i, "glyphs", name), g)


@command("hint.list", "List TrueType Hints",
         "List a glyph's TrueType hints in one master, in the order they run, with the master's alignment zones and stem widths. Points are [contour, index] as glyph.get lists them; a hint whose point is gone says so in missing.",
         params=(NAME, MASTER), read_only=True, destructive=False, idempotent=True)
def hint_list(doc, name: str, master: str = "") -> dict:
    data, i, _ = _glyph(doc, name, master)
    return _view(doc, name, i)


@command("hint.add", "Add TrueType Hint",
         "Add TrueType hints to a glyph in one master. A hint is {cmd, axis, ...}: align {pt, zone}, link {from, to, stem, round, min}, double {a, b, stem}, interpolate {pt, a, b}, shift {pt, ref}, anchor {pt}, round {pt}, delta {pt, ppem, shift, phase}; axis is y (vertical positions) or x; points are [contour, index].",
         params=(NAME, Param("hint", "string", "One hint or a list of hints as JSON, like {\"cmd\": \"align\", \"axis\": \"y\", \"pt\": [0, 0], \"zone\": \"baseline\"}.", True, 200000),
                 Param("at", "integer", "Insert before this position; at the end when left out.", False), MASTER),
         destructive=False, idempotent=False)
def hint_add(doc, name: str, hint: str, at: int | None = None, master: str = "") -> dict:
    data, i, g = _glyph(doc, name, master)
    given = _json(hint, "hint")
    items = given if isinstance(given, list) else [given]
    new = tthints.clean_hints(items, g, _settings(doc, i))
    hints = tthints.loose_hints(g.get("ttHints"))
    pos = len(hints) if at is None else max(0, min(len(hints), at))
    hints[pos:pos] = new
    if len(hints) > tthints.MAX_HINTS:
        raise CommandError("A glyph takes at most %d hints." % tthints.MAX_HINTS)
    _store(doc, name, i, g, hints)
    return {**_view(doc, name, i), "added": list(range(pos, pos + len(new)))}


@command("hint.remove", "Remove TrueType Hints",
         "Remove TrueType hints from a glyph in one master by position, or all of them.",
         params=(NAME, Param("indexes", "string", "Positions from hint.list, separated by commas, like 0, 3.", False, 4000),
                 Param("all", "boolean", "true removes every hint of the glyph.", False), MASTER),
         destructive=True, idempotent=True)
def hint_remove(doc, name: str, indexes: str = "", all: bool = False, master: str = "") -> dict:
    data, i, g = _glyph(doc, name, master)
    hints = tthints.loose_hints(g.get("ttHints"))
    if all:
        drop = set(range(len(hints)))
    else:
        try:
            drop = {int(v) for v in re.split(r"[\s,]+", indexes.strip()) if v}
        except ValueError:
            raise CommandError("indexes are whole numbers separated by commas.") from None
        if not drop:
            raise CommandError("Give indexes, or all true.")
        bad = sorted(k for k in drop if not 0 <= k < len(hints))
        if bad:
            raise CommandError("The glyph has %d hints, so there is no hint %s." % (len(hints), ", ".join(map(str, bad))))
    _store(doc, name, i, g, [h for k, h in enumerate(hints) if k not in drop])
    return {**_view(doc, name, i), "removed": len(drop)}


@command("hint.change", "Change TrueType Hint",
         "Change one TrueType hint of a glyph: give the fields to change as JSON (they are merged into the hint and checked again), and or move it to another position with to.",
         params=(NAME, Param("index", "integer", "The hint's position from hint.list.", True),
                 Param("fields", "string", "Fields to change as JSON, like {\"stem\": \"Y1\"}.", False, 20000),
                 Param("to", "integer", "Move the hint to this position.", False), MASTER),
         destructive=False, idempotent=True)
def hint_change(doc, name: str, index: int, fields: str = "", to: int | None = None, master: str = "") -> dict:
    data, i, g = _glyph(doc, name, master)
    hints = tthints.loose_hints(g.get("ttHints"))
    if not 0 <= index < len(hints):
        raise CommandError("The glyph has %d hints, so there is no hint %d." % (len(hints), index))
    h = dict(hints[index])
    if fields:
        more = _json(fields, "fields")
        if not isinstance(more, dict):
            raise CommandError("fields is a JSON object.")
        if "cmd" in more and more["cmd"] != h["cmd"]:
            h = {"cmd": more["cmd"], "axis": h["axis"]}
        h.update(more)
        if h.get("stem") in ("", None):
            h.pop("stem", None)
    hints[index] = tthints.clean_hint(h, g, _settings(doc, i))
    if to is not None:
        moved = hints.pop(index)
        hints.insert(max(0, min(len(hints), to)), moved)
    _store(doc, name, i, g, hints)
    return _view(doc, name, i)


@command("hint.zones", "Set Hinting Zones",
         "Set the TrueType alignment zones and stem widths of one master (or every master), reset them to what FormMark measures from the outlines and metrics, or clear them so they follow the outlines automatically. A zone is {name, axis, pos, overshoot}: pos is the flat edge, overshoot how far round shapes pass it (negative below). A stem is {name, axis, width}.",
         params=(Param("zones", "string", "The zones as a JSON list, like [{\"name\": \"baseline\", \"axis\": \"y\", \"pos\": 0, \"overshoot\": -12}].", False, 20000),
                 Param("stems", "string", "The stem widths as a JSON list, like [{\"name\": \"X1\", \"axis\": \"x\", \"width\": 84}].", False, 20000),
                 Param("reset", "boolean", "true stores what FormMark measures now, so it can be edited.", False),
                 Param("clear", "boolean", "true removes the stored zones and stems, so they follow the outlines automatically.", False),
                 MASTER, ALL_MASTERS),
         destructive=False, idempotent=True)
def hint_zones(doc, zones: str = "", stems: str = "", reset: bool = False, clear: bool = False, master: str = "", all_masters: bool = False) -> dict:
    data = doc.need()
    targets = range(len(data["masters"])) if all_masters else [model.master_index(data, master or None)]
    out = []
    for i in targets:
        if clear:
            doc.delete(("masters", i, "ttHinting"))
            out.append({"master": data["masters"][i]["name"], **tthint.settings_view(data, i)})
            continue
        base = tthints.derive(data, i) if reset else _settings(doc, i)
        if zones:
            base["zones"] = _json(zones, "zones")
        if stems:
            base["stems"] = _json(stems, "stems")
        clean = tthints.clean_settings(base)
        doc.set(("masters", i, "ttHinting"), clean)
        out.append({"master": data["masters"][i]["name"], **clean, "auto": False})
    return {"masters": out}


@command("hint.autohint", "Autohint TrueType",
         "Run FormMark's TrueType autohinter on glyphs and store its hints with them, so they can be edited: it finds the stems and the points on alignment zones in the outlines and writes align, link, double-link, interpolate, round and shift hints. Glyphs that already have hints are left alone unless replace is true.",
         params=(Param("names", "string", "Glyph names separated by spaces or commas; every glyph with outlines when left out.", False, 40000),
                 Param("replace", "boolean", "true replaces hints a glyph already has.", False), MASTER, ALL_MASTERS),
         destructive=False, idempotent=False)
def hint_autohint(doc, names: str = "", replace: bool = False, master: str = "", all_masters: bool = False) -> dict:
    data = doc.need()
    targets = [n for n in re.split(r"[\s,]+", names) if n] or list(data["glyphOrder"])
    for n in targets:
        if n not in data["masters"][0]["glyphs"]:
            raise CommandError("There is no glyph %s." % n)
    masters = range(len(data["masters"])) if all_masters else [model.master_index(data, master or None)]
    done, kept, empty = 0, 0, 0
    for i in masters:
        glyphs = data["masters"][i]["glyphs"]
        settings = _settings(doc, i)
        upm = float(data["masters"][i]["info"].get("unitsPerEm", 1000))
        for n in targets:
            g = glyphs[n]
            if not g.get("contours"):
                continue
            if g.get("ttHints") and not replace:
                kept += 1
                continue
            hints = tthints.clean_hints(ttauto.autohint(g, glyphs, settings, upm))
            if not hints:
                empty += 1
            _store(doc, n, i, g, hints)
            done += 1 if hints else 0
    return {"hinted": done, "keptOwn": kept, "nothingFound": empty, "masters": [data["masters"][i]["name"] for i in masters]}


@command("hint.preview", "Preview Hinted Glyph",
         "Render a glyph at a size in pixels per em through FormMark's TrueType bytecode interpreter, hinted and unhinted, as monochrome bitmaps. Rows run top to bottom, # is ink; x0 is the left pixel column and y0 the top edge from the baseline. Glyphs without their own hints show FormMark's autohint.",
         params=(NAME, Param("ppem", "integer", "Pixels per em, from 6 to 200.", True), MASTER), read_only=True, destructive=False, idempotent=True)
def hint_preview(doc, name: str, ppem: int, master: str = "") -> dict:
    data, i, _ = _glyph(doc, name, master)
    if not 6 <= ppem <= 200:
        raise CommandError("ppem is from 6 to 200.")
    try:
        out = tthint.preview(data, i, name, ppem, doc.revision)
    except Exception as exc:
        raise CommandError("The glyph could not be built for the preview: %s" % exc) from None
    return {**out, "master": data["masters"][i]["name"]}


@command("hint.program", "TrueType Program of a Glyph",
         "Show the TrueType instructions FormMark compiles for a glyph (its own hints, or the autohint when it has none), with the font program, the control value program and the control values, as assembly.",
         params=(NAME, MASTER), read_only=True, destructive=False, idempotent=True)
def hint_program(doc, name: str, master: str = "") -> dict:
    data, i, _ = _glyph(doc, name, master)
    try:
        return tthint.assembly(data, i, name, doc.revision)
    except Exception as exc:
        raise CommandError("The glyph could not be compiled: %s" % exc) from None
