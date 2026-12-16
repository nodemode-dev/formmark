import copy
import json
import re

from app.cmd.commands.glyph import MASTER, NAME, _have
from app.cmd.commands.glyph import add as add_glyph
from app.cmd.commands.icon import _icons, _unique
from app.cmd.registry import CommandError, Param, command
from app.doc import model, outline, paint, trace
from app.doc.model import ModelError

HEX = re.compile(r"^#[0-9a-fA-F]{6}$")
PALETTE_MAX = 64


def _palettes(data) -> list:
    return copy.deepcopy(model.icons_settings(data)["palettes"])


def _colour_index(doc, colour) -> int:
    data = doc.data
    pals = _palettes(data)
    if isinstance(colour, int) or str(colour).isdigit():
        k = int(colour)
        if not 0 <= k < len(pals[0]):
            raise CommandError("The palette has %d colours, numbered from 0." % len(pals[0]))
        return k
    text = str(colour).strip().lower()
    if not HEX.match(text):
        raise CommandError("A colour is a palette number or a hex colour like #e8b546.")
    for k, c in enumerate(pals[0]):
        if c.lower() == text:
            return k
    if len(pals[0]) >= PALETTE_MAX:
        raise CommandError("The palette is full at %d colours." % PALETTE_MAX)
    for p in pals:
        p.append(text)
    s = model.icons_settings(data)
    s["palettes"] = pals
    doc.set(("icons",), s)
    return len(pals[0]) - 1


def _layers(g) -> list:
    return copy.deepcopy((g.get("icon") or {}).get("layers") or [])


def _write_layers(doc, name: str, layers: list) -> None:
    for i in range(len(doc.data["masters"])):
        g = copy.deepcopy(doc.data["masters"][i]["glyphs"][name])
        icon = dict(g.get("icon") or {})
        own = {lay["glyph"]: lay["paint"] for lay in icon.get("layers") or [] if lay.get("paint")} if i else {}
        if layers:
            icon["layers"] = [dict(lay, paint=own[lay["glyph"]]) if lay["glyph"] in own and paint.shape(own[lay["glyph"]]) == paint.shape(lay.get("paint")) else lay for lay in copy.deepcopy(layers)]
        else:
            icon.pop("layers", None)
        g["icon"] = icon
        keep = [c for c in g.get("components", []) if c["base"] not in {lay["glyph"] for lay in _layers(doc.data["masters"][i]["glyphs"][name])}]
        g["components"] = keep + [{"base": lay["glyph"], "transform": [1, 0, 0, 1, 0, 0]} for lay in layers]
        doc.set(("masters", i, "glyphs", name), g)


def _new_layer(doc, owner: str, contours_by_master: list) -> str:
    glyphs = doc.data["masters"][0]["glyphs"]
    layer = _unique(set(glyphs), "%s.layer%d" % (owner, len(_layers(glyphs[owner]))))
    add_glyph(doc, name=layer, width=glyphs[owner].get("width", 0), after=owner)
    for i, cs in enumerate(contours_by_master):
        g = copy.deepcopy(doc.data["masters"][i]["glyphs"][layer])
        g["contours"] = model.clean_contours(cs)
        g["icon"] = {"layerOf": owner}
        doc.set(("masters", i, "glyphs", layer), g)
    return layer


@command("icon.set_palette", "Set Palette",
         "Replace a palette of the icon set from a JSON list of hex colours, like [\"#1f2937\", \"#e8b546\"]; palette 0 is the one icons are drawn with, others are alternatives of the same length.",
         params=(Param("colours", "string", "The colours as a JSON list of hex values.", True, 4000), Param("palette", "integer", "Which palette, from 0; the next new one to add a palette.", False)),
         destructive=False, idempotent=True)
def set_palette(doc, colours: str, palette: int = 0) -> dict:
    data = doc.need()
    try:
        given = json.loads(colours)
    except ValueError:
        raise CommandError("colours is not valid JSON.") from None
    if not isinstance(given, list) or not 1 <= len(given) <= PALETTE_MAX or not all(isinstance(c, str) and HEX.match(c) for c in given):
        raise CommandError("colours is a list of 1 to %d hex colours like #e8b546." % PALETTE_MAX)
    pals = _palettes(data)
    if not 0 <= palette <= len(pals):
        raise CommandError("There are %d palettes; give 0 to %d." % (len(pals), len(pals)))
    used = 1 + max([k for m in data["masters"] for g in m["glyphs"].values() for lay in _layers(g) for k in paint.indices(lay)] or [-1])
    if len(given) < used:
        raise CommandError("Icons use %d colours of the palette; give at least that many." % used)
    if palette == len(pals):
        pals.append([c.lower() for c in given])
    else:
        pals[palette] = [c.lower() for c in given]
    if len({len(p) for p in pals}) != 1:
        width = max(len(p) for p in pals)
        pals = [p + [p[-1]] * (width - len(p)) for p in pals]
    s = model.icons_settings(data)
    s["palettes"] = pals
    doc.set(("icons",), s)
    return {"palettes": pals}


@command("icon.swap_palette", "Use Palette", "Make another palette the one icons are drawn with, moving the current one to its place.",
         params=(Param("palette", "integer", "The palette to use, from 1.", True),), destructive=False, idempotent=False)
def swap_palette(doc, palette: int) -> dict:
    data = _icons(doc)
    pals = _palettes(data)
    if not 1 <= palette < len(pals):
        raise CommandError("There are %d palettes; give 1 to %d." % (len(pals), len(pals) - 1))
    pals[0], pals[palette] = pals[palette], pals[0]
    s = model.icons_settings(data)
    s["palettes"] = pals
    doc.set(("icons",), s)
    return {"palettes": pals}


@command("icon.add_layer", "Make Colour Layer",
         "Move contours of an icon into a new colour layer: a glyph of its own, drawn in a palette colour, placed back in the icon as a component. With no contours given, every contour becomes the first layer.",
         params=(NAME, Param("contours", "string", "Contour numbers like 0,2; all when left out.", False, 2000),
                 Param("colour", "string", "A palette number or a hex colour, added to the palette when new; 0 when left out.", False, 10), MASTER),
         destructive=False, idempotent=False)
def add_layer(doc, name: str, contours: str = "", colour: str = "0", master: str = "") -> dict:
    data = doc.need()
    _have(doc, name)
    if (data["masters"][0]["glyphs"][name].get("icon") or {}).get("layerOf"):
        raise CommandError("%s is itself a colour layer." % name)
    k = _colour_index(doc, colour)
    first = data["masters"][0]["glyphs"][name]
    count = len(first.get("contours", []))
    if not count:
        raise CommandError("%s has no contours to move into a layer." % name)
    if contours.strip():
        try:
            chosen = sorted({int(w) for w in contours.replace(" ", "").split(",") if w})
        except ValueError:
            raise CommandError("contours is a list of numbers like 0,2.") from None
        if any(c < 0 or c >= count for c in chosen):
            raise CommandError("%s has %d contours, numbered from 0." % (name, count))
    else:
        chosen = list(range(count))
    per_master = []
    for i in range(len(data["masters"])):
        cs = data["masters"][i]["glyphs"][name].get("contours", [])
        per_master.append([cs[c] for c in chosen if c < len(cs)])
    layer = _new_layer(doc, name, per_master)
    for i in range(len(doc.data["masters"])):
        g = copy.deepcopy(doc.data["masters"][i]["glyphs"][name])
        g["contours"] = [c for j, c in enumerate(g.get("contours", [])) if j not in chosen]
        doc.set(("masters", i, "glyphs", name), g)
    layers = _layers(doc.data["masters"][0]["glyphs"][name]) + [{"glyph": layer, "palette": k}]
    _write_layers(doc, name, layers)
    return {"name": name, "layer": layer, "palette": k}


@command("icon.set_layer_colour", "Set Layer Colour", "Recolour one colour layer of an icon, by its number from the bottom, with a palette number or a hex colour.",
         params=(NAME, Param("layer", "integer", "The layer's number, from 0 at the bottom.", True), Param("colour", "string", "A palette number or a hex colour.", True, 10)),
         destructive=False, idempotent=True)
def set_layer_colour(doc, name: str, layer: int, colour: str) -> dict:
    data = doc.need()
    _have(doc, name)
    layers = _layers(data["masters"][0]["glyphs"][name])
    if not 0 <= layer < len(layers):
        raise CommandError("%s has %d colour layers, numbered from 0." % (name, len(layers)))
    layers[layer]["palette"] = _colour_index(doc, colour)
    _write_layers(doc, name, layers)
    return {"name": name, "layers": layers}


@command("icon.recolour", "Recolour Icons",
         "Change one palette colour to another across the whole set: every layer drawn in the first is drawn in the second.",
         params=(Param("old", "string", "The palette number or hex colour to replace.", True, 10), Param("new", "string", "The palette number or hex colour to use.", True, 10)),
         destructive=False, idempotent=True)
def recolour(doc, old: str, new: str) -> dict:
    _icons(doc)
    a, b = _colour_index(doc, old), _colour_index(doc, new)
    changed = 0
    for name in list(doc.data["glyphOrder"]):
        layers = _layers(doc.data["masters"][0]["glyphs"][name])
        if any(lay["palette"] == a for lay in layers):
            for lay in layers:
                if lay["palette"] == a:
                    lay["palette"] = b
            _write_layers(doc, name, layers)
            changed += 1
    return {"icons": changed}


@command("icon.trace", "Trace Image",
         "Trace a bitmap into an icon's outline: a PNG file path or PNG data URL in image, or raw RGBA in pixels with width and height. colours above 1 traces each colour into its own colour layer. The tracing is fitted inside the padding.",
         params=(NAME, Param("image", "string", "A PNG file path or a PNG data URL.", False, 12_000_000), Param("pixels", "string", "Raw RGBA bytes, base64.", False, 12_000_000),
                 Param("width", "integer", "Pixels across, with pixels.", False), Param("height", "integer", "Pixels down, with pixels.", False),
                 Param("threshold", "integer", "0 to 255: pixels darker than this are ink; 128 when left out.", False),
                 Param("invert", "boolean", "true traces light shapes on a dark background.", False),
                 Param("smooth", "integer", "0 keeps hard pixel corners; 3 when left out.", False),
                 Param("colours", "integer", "1 for one outline, 2 to 8 for colour layers; 1 when left out.", False)),
         destructive=False, idempotent=False)
def trace_image(doc, name: str, image: str = "", pixels: str = "", width: int = 0, height: int = 0, threshold: int = 128, invert: bool = False, smooth: int = 3, colours: int = 1) -> dict:
    data = _icons(doc)
    if name not in data["masters"][0]["glyphs"]:
        add_glyph(doc, name=name, width=data["masters"][0]["info"].get("unitsPerEm", 1000))
    try:
        w, h, rgba = trace.decode(image, pixels, width, height)
    except ModelError as exc:
        raise CommandError(str(exc)) from None
    upm = data["masters"][0]["info"].get("unitsPerEm", 1000)
    pad = model.icons_settings(data)["padding"] * model.cell(data)
    smooth = max(0, min(6, int(smooth)))
    if colours <= 1:
        cs, rings = trace.trace(w, h, rgba, max(0, min(255, int(threshold))), invert, smooth)
        placed = trace.place(cs, trace.bounds(rings), upm, pad)
        if not placed:
            raise CommandError("Nothing in the image is darker than the threshold.")
        for i in range(len(doc.data["masters"])):
            g = copy.deepcopy(doc.data["masters"][i]["glyphs"][name])
            g["contours"] = model.clean_contours(placed)
            doc.set(("masters", i, "glyphs", name), g)
        return {"name": name, "contours": len(placed)}
    layers = trace.trace_colours(w, h, rgba, int(colours), smooth)
    if not layers:
        raise CommandError("No colour areas were found apart from the background.")
    box = trace.bounds([r for lay in layers for r in lay["rings"]])
    made = []
    for lay in layers:
        k = _colour_index(doc, lay["colour"])
        placed = trace.place(lay["contours"], box, upm, pad)
        layer = _new_layer(doc, name, [placed] * len(doc.data["masters"]))
        made.append({"glyph": layer, "palette": k})
    _write_layers(doc, name, _layers(doc.data["masters"][0]["glyphs"][name]) + made)
    return {"name": name, "layers": made}


@command("icon.layers", "Read Colour Layers", "Read an icon's colour layers with their palette colours and outlines as SVG path data in font units (y up).",
         params=(NAME, MASTER), read_only=True, destructive=False, idempotent=True)
def layers_of(doc, name: str, master: str = "") -> dict:
    data = doc.need()
    _have(doc, name)
    i = model.master_index(data, master or None)
    glyphs = data["masters"][i]["glyphs"]
    pal = _palettes(data)[0]
    out = []
    for lay in _layers(glyphs[name]):
        g = glyphs.get(lay["glyph"])
        out.append({**lay, "colour": pal[lay["palette"]] if lay["palette"] < len(pal) else "#000000", "svgPath": outline.svg_path(g, glyphs) if g else ""})
    return {"name": name, "layers": out, "palette": pal}
