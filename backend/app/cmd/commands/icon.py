import copy
import json
import re

from app.cmd.commands.glyph import MASTER, NAME, _have
from app.cmd.commands.glyph import add as add_glyph
from app.cmd.registry import CommandError, Param, command
from app.doc import model, paths, svgimport, textoutline
from app.doc.model import ModelError

IMPORT_MAX = 500

def _icons(doc) -> dict:
    data = doc.need()
    if data["kind"] != "icons":
        raise CommandError("This is a font; icon set commands work on icon sets.")
    return data


def generate(project: dict, stroke: dict) -> list:
    cell = model.cell(project)
    style = model.icons_settings(project)
    source = stroke.get("source") or []
    if not source:
        return []
    radius = float(stroke.get("radius", style.get("cornerRadius", 0)) or 0) * cell
    work = paths.round_corners(source, radius)[0] if radius > 0 else source
    width = float(stroke.get("width", style["stroke"]["width"])) * cell
    return paths.stroke(work, width, stroke.get("cap", style["stroke"]["cap"]), stroke.get("join", style["stroke"]["join"]), 4.0)


def _restroke(doc, i: int, name: str, stroke: dict) -> dict:
    g = copy.deepcopy(doc.data["masters"][i]["glyphs"][name])
    icon = dict(g.get("icon") or {})
    icon["stroke"] = stroke
    g["icon"] = icon
    g["contours"] = model.clean_contours(generate(doc.data, stroke))
    doc.set(("masters", i, "glyphs", name), g)
    return g


@command("icon.settings", "Icon Set Settings", "Read the icon set's grid, padding, keyline, stroke style, corner radius, guides and palettes, and how many units one grid cell is.",
         params=(), read_only=True, destructive=False, idempotent=True)
def settings(doc) -> dict:
    data = _icons(doc)
    return {**model.icons_settings(data), "cell": model.cell(data), "unitsPerEm": data["masters"][0]["info"].get("unitsPerEm", 1000)}


@command("icon.set_grid", "Set Icon Grid",
         "Set the icon set's artboard grid (16, 20, 24, 32 or 48 cells across, or any from 4 to 512), the padding kept clear on every side, and which guide overlays show.",
         params=(Param("grid", "integer", "Cells across the artboard.", False), Param("padding", "number", "Cells kept clear on every side.", False),
                 Param("guides", "string", "Guide overlays to show, separated by commas: keylines, ios-grid, ios-mask, material, play, golden, thirds, diagonals; none for no guides.", False, 200)),
         destructive=False, idempotent=True)
def set_grid(doc, grid: int | None = None, padding: float | None = None, guides: str | None = None) -> dict:
    data = _icons(doc)
    s = model.icons_settings(data)
    if grid is not None:
        if not 4 <= int(grid) <= 512:
            raise CommandError("The grid is 4 to 512 cells across.")
        s["grid"] = int(grid)
    if padding is not None:
        if not 0 <= float(padding) < s["grid"] / 2:
            raise CommandError("Padding is from 0 to less than half the grid.")
        s["padding"] = float(padding)
    if guides is not None:
        chosen = [g.strip() for g in guides.split(",") if g.strip() and g.strip() != "none"]
        bad = [g for g in chosen if g not in model.GUIDE_IDS]
        if bad:
            raise CommandError("Unknown guide %s; the guides are %s." % (bad[0], ", ".join(model.GUIDE_IDS)))
        s["guides"] = chosen
    doc.set(("icons",), s)
    return {"grid": s["grid"], "padding": s["padding"], "guides": s["guides"], "cell": model.cell(doc.data)}


@command("icon.set_style", "Set Icon Set Style",
         "Set the stroke width, caps, joins and corner radius every live stroke icon in the set shares, in grid cells; apply true redraws every live stroke icon with them.",
         params=(Param("stroke_width", "number", "Stroke width in grid cells, like 2 or 1.5.", False), Param("cap", "string", "butt, round or square.", False, 6),
                 Param("join", "string", "miter, round or bevel.", False, 6), Param("corner_radius", "number", "Corner radius in grid cells, 0 for sharp corners.", False),
                 Param("apply", "boolean", "true redraws every live stroke icon; true when left out.", False)),
         destructive=False, idempotent=True)
def set_style(doc, stroke_width: float | None = None, cap: str | None = None, join: str | None = None, corner_radius: float | None = None, apply: bool = True) -> dict:
    data = _icons(doc)
    s = model.icons_settings(data)
    if stroke_width is not None:
        if not 0 < float(stroke_width) <= s["grid"] / 2:
            raise CommandError("The stroke width is more than 0 and at most half the grid.")
        s["stroke"]["width"] = float(stroke_width)
    if cap is not None:
        if cap not in model.ICON_CAPS:
            raise CommandError("Caps are butt, round or square.")
        s["stroke"]["cap"] = cap
    if join is not None:
        if join not in model.ICON_JOINS:
            raise CommandError("Joins are miter, round or bevel.")
        s["stroke"]["join"] = join
    if corner_radius is not None:
        if not 0 <= float(corner_radius) <= s["grid"] / 2:
            raise CommandError("The corner radius is from 0 to half the grid.")
        s["cornerRadius"] = float(corner_radius)
    doc.set(("icons",), s)
    redrawn = 0
    if apply:
        for i, m in enumerate(doc.data["masters"]):
            for name in doc.data["glyphOrder"]:
                stroke = (m["glyphs"].get(name, {}).get("icon") or {}).get("stroke")
                if stroke:
                    fresh = {k: v for k, v in stroke.items() if k in ("source",)}
                    _restroke(doc, i, name, fresh)
                    redrawn += 1
    return {"stroke": s["stroke"], "cornerRadius": s["cornerRadius"], "redrawn": redrawn}


@command("icon.set_stroke", "Make Live Stroke",
         "Turn an icon's contours into the centre lines of a live stroke, drawn as an outline that stays editable: change the lines or the width any time. Width, cap and join follow the set unless given here; live false expands the stroke into plain contours.",
         params=(NAME, Param("width", "number", "This icon's own stroke width in grid cells; the set's when left out.", False),
                 Param("cap", "string", "butt, round or square; the set's when left out.", False, 6), Param("join", "string", "miter, round or bevel; the set's when left out.", False, 6),
                 Param("live", "boolean", "false expands the stroke into plain contours and forgets its centre lines; true when left out.", False), MASTER),
         destructive=False, idempotent=False)
def set_stroke(doc, name: str, width: float | None = None, cap: str | None = None, join: str | None = None, live: bool = True, master: str = "") -> dict:
    data = _icons(doc)
    _have(doc, name)
    i = model.master_index(data, master or None)
    g = data["masters"][i]["glyphs"][name]
    stroke = copy.deepcopy((g.get("icon") or {}).get("stroke") or {})
    if not live:
        if not stroke:
            raise CommandError("%s is not a live stroke icon." % name)
        fresh = copy.deepcopy(g)
        fresh["icon"] = {k: v for k, v in (g.get("icon") or {}).items() if k != "stroke"}
        doc.set(("masters", i, "glyphs", name), fresh)
        return {"name": name, "live": False, "contours": len(fresh["contours"])}
    if not stroke:
        if not g.get("contours"):
            raise CommandError("Draw the centre lines of %s first." % name)
        stroke["source"] = copy.deepcopy(g["contours"])
    if width is not None:
        if not 0 < float(width) <= model.icons_settings(data)["grid"] / 2:
            raise CommandError("The stroke width is more than 0 and at most half the grid.")
        stroke["width"] = float(width)
    if cap is not None:
        if cap not in model.ICON_CAPS:
            raise CommandError("Caps are butt, round or square.")
        stroke["cap"] = cap
    if join is not None:
        if join not in model.ICON_JOINS:
            raise CommandError("Joins are miter, round or bevel.")
        stroke["join"] = join
    out = _restroke(doc, i, name, stroke)
    return {"name": name, "live": True, "lines": len(stroke["source"]), "contours": len(out["contours"])}


@command("icon.set_source", "Set Stroke Centre Lines",
         "Replace a live stroke icon's centre lines from a JSON list of contours, as glyph.set_outline takes points, and redraw its outline.",
         params=(NAME, Param("points", "string", "The centre lines as JSON contours of [x, y, type] points.", True, 400000), MASTER),
         destructive=False, idempotent=True)
def set_source(doc, name: str, points: str, master: str = "") -> dict:
    data = _icons(doc)
    _have(doc, name)
    i = model.master_index(data, master or None)
    stroke = copy.deepcopy((data["masters"][i]["glyphs"][name].get("icon") or {}).get("stroke"))
    if not stroke:
        raise CommandError("%s is not a live stroke icon; make it one with icon.set_stroke." % name)
    try:
        source = model.clean_contours(json.loads(points))
    except ValueError:
        raise CommandError("points is a JSON list of contours of [x, y, type] points or {x, y, type} objects.") from None
    stroke["source"] = source
    out = _restroke(doc, i, name, stroke)
    return {"name": name, "lines": len(source), "contours": len(out["contours"])}


def icon_name(text: str) -> str:
    base = re.sub(r"\.svg$", "", str(text or "").strip(), flags=re.I).split("/")[-1].split("\\")[-1]
    base = re.sub(r"[^A-Za-z0-9_.\-]+", "-", base.lower()).strip("-.")
    return base[:60] or "icon"


def _unique(names, wanted: str) -> str:
    if wanted not in names:
        return wanted
    n = 2
    while "%s-%d" % (wanted, n) in names:
        n += 1
    return "%s-%d" % (wanted, n)


def place_icon(doc, name: str, made: dict) -> None:
    for i in range(len(doc.data["masters"])):
        g = copy.deepcopy(doc.data["masters"][i]["glyphs"][name])
        if made["stroke"]:
            icon = dict(g.get("icon") or {})
            icon["stroke"] = made["stroke"]
            g["icon"] = icon
            g["contours"] = model.clean_contours(generate(doc.data, made["stroke"]))
        else:
            g["contours"] = model.clean_contours(made["contours"])
        doc.set(("masters", i, "glyphs", name), g)


@command("icon.import_svg", "Import SVG Icons",
         "Add icons from SVG documents: give svg for one, or files as a JSON list of {name, svg} for many. Names come from the given name, the SVG's title or the file name. Transforms, arcs and use are resolved and editor leftovers dropped; an icon drawn only with strokes of one width comes in as a live stroke.",
         params=(Param("svg", "string", "One SVG document.", False, svgimport.SVG_MAX), Param("name", "string", "The icon's name, for one SVG.", False, 120),
                 Param("files", "string", "Many SVGs as a JSON list of {name, svg}.", False, 40_000_000),
                 Param("fit", "boolean", "true scales the SVG's viewBox to the artboard; false keeps one SVG unit as one font unit. true when left out.", False),
                 Param("live", "boolean", "false expands strokes into plain contours; true when left out.", False)),
         destructive=False, idempotent=False)
def import_svg(doc, svg: str = "", name: str = "", files: str = "", fit: bool = True, live: bool = True) -> dict:
    data = _icons(doc)
    items = []
    if files.strip():
        try:
            given = json.loads(files)
        except ValueError:
            raise CommandError("files is not valid JSON.") from None
        if not isinstance(given, list) or not given or len(given) > IMPORT_MAX:
            raise CommandError("files is a list of 1 to %d {name, svg} objects." % IMPORT_MAX)
        items = [(str(f.get("name") or ""), str(f.get("svg") or "")) for f in given if isinstance(f, dict)]
    elif svg.strip():
        items = [(name, svg)]
    else:
        raise CommandError("Give svg, or files as a JSON list of {name, svg}.")
    upm = data["masters"][0]["info"].get("unitsPerEm", 1000)
    cell = model.cell(data)
    added, skipped = [], []
    for given_name, text in items:
        try:
            art = svgimport.parse(text)
            made = svgimport.to_icon(art, upm, cell, fit, live)
        except ModelError as exc:
            skipped.append({"name": given_name or "(unnamed)", "reason": str(exc)})
            continue
        wanted = icon_name(given_name or art["title"] or "icon")
        final = _unique(set(doc.data["masters"][0]["glyphs"]), wanted)
        add_glyph(doc, name=final, width=upm)
        place_icon(doc, final, made)
        added.append({"name": final, "live": bool(made["stroke"]), "dropped": art["dropped"]})
    if not added:
        raise CommandError("No icon came in: %s" % "; ".join("%s: %s" % (s["name"], s["reason"]) for s in skipped[:5]))
    return {"added": added, "skipped": skipped}


@command("icon.fonts", "Installed Fonts", "List the fonts installed on this computer by name, for icon.text; filter narrows the list.",
         params=(Param("filter", "string", "Only names containing this text.", False, 63),), read_only=True, destructive=False, idempotent=True)
def fonts(doc, filter: str = "") -> dict:
    names = sorted(n for n in textoutline.installed() if filter.lower() in n.lower())
    return {"fonts": names[:500], "count": len(names)}


@command("icon.text", "Text to Outlines",
         "Draw text into an icon as outlines, from an installed font by name or a font file path, fitted inside the padding. The glyph is added if it is missing; its contours are replaced.",
         params=(NAME, Param("text", "string", "1 to 64 characters.", True, 64), Param("font", "string", "An installed font's name, as icon.fonts lists it, or a font file path.", True, 400), MASTER),
         destructive=False, idempotent=False)
def text_outlines(doc, name: str, text: str, font: str, master: str = "") -> dict:
    data = _icons(doc)
    if name not in data["masters"][0]["glyphs"]:
        add_glyph(doc, name=name, width=data["masters"][0]["info"].get("unitsPerEm", 1000))
    try:
        drawn = textoutline.outlines(text, font)
    except ModelError as exc:
        raise CommandError(str(exc)) from None
    placed = textoutline.fit(drawn, data["masters"][0]["info"].get("unitsPerEm", 1000), model.icons_settings(data)["padding"] * model.cell(data))
    i = model.master_index(data, master or None)
    g = copy.deepcopy(doc.data["masters"][i]["glyphs"][name])
    g["contours"] = model.clean_contours(placed)
    doc.set(("masters", i, "glyphs", name), g)
    return {"name": name, "contours": len(placed)}
