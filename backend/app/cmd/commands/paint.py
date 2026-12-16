import base64
import copy
import json
from pathlib import Path

from app.cmd.commands.glyph import MASTER, NAME, _have
from app.cmd.registry import CommandError, Param, command
from app.doc import model, outline, svgsource, trace
from app.doc import paint as paintlib
from app.doc.model import ModelError

BITMAP_SIZES = (8, 512)
BITMAP_BYTES = 4_000_000
BITMAP_SIDE = 1024
LAYER = Param("layer", "integer", "The colour layer's number, from 0 at the bottom.", True)


def _icon(doc, name: str, i: int = 0) -> dict:
    return copy.deepcopy(doc.data["masters"][i]["glyphs"][name].get("icon") or {})


def _put(doc, name: str, icon: dict, i: int = 0) -> None:
    g = copy.deepcopy(doc.data["masters"][i]["glyphs"][name])
    if icon:
        g["icon"] = icon
    else:
        g.pop("icon", None)
    doc.set(("masters", i, "glyphs", name), g)


def _palette(data) -> list:
    return (model.icons_settings(data).get("palettes") or [["#000000"]])[0]


def _bitmaps(icon: dict) -> list:
    out = []
    for size, b64 in sorted((icon.get("bitmaps") or {}).items(), key=lambda kv: int(kv[0])):
        try:
            w, h, _ = trace.png_rgba(base64.b64decode(b64))
        except (ValueError, ModelError):
            continue
        out.append({"size": int(size), "width": w, "height": h, "png": "data:image/png;base64," + b64})
    return out


@command("colour.read", "Read Colour Glyph",
         "Read everything that colours a glyph: its colour layers with their paints (solid, linear, radial or sweep gradients) in one master, the palette, its bitmap strikes as PNG data URLs and its SVG source with the elements that carry colour.",
         params=(NAME, MASTER), read_only=True, destructive=False, idempotent=True)
def read(doc, name: str, master: str = "") -> dict:
    data = doc.need()
    _have(doc, name)
    i = model.master_index(data, master or None)
    glyphs = data["masters"][i]["glyphs"]
    pal = _palette(data)
    layers = []
    for lay in (glyphs[name].get("icon") or {}).get("layers") or []:
        g = glyphs.get(lay["glyph"])
        k = paintlib.fallback(lay)
        layers.append({**lay, "colour": pal[k] if k < len(pal) else "#000000", "svgPath": outline.svg_path(g, glyphs) if g else ""})
    first = _icon(doc, name)
    seen = {json.dumps([lay.get("paint") for lay in (m["glyphs"][name].get("icon") or {}).get("layers") or []], sort_keys=True) for m in data["masters"]}
    source = first.get("svg")
    svg = None
    if source:
        try:
            svg = {"source": source, "elements": svgsource.elements(source), "viewBox": list(svgsource.view_box(svgsource._read(source)))}
        except ModelError:
            svg = {"source": source, "elements": [], "viewBox": None}
    return {"name": name, "master": data["masters"][i]["name"], "palette": pal, "layers": layers, "varies": len(seen) > 1,
            "bitmaps": _bitmaps(first), "svg": svg}


@command("colour.set_paint", "Set Layer Paint",
         "Give one colour layer a paint as JSON: {\"type\": \"linear\", \"start\": [x, y], \"end\": [x, y], \"stops\": [{\"offset\": 0, \"palette\": 1, \"alpha\": 1}, ...], \"extend\": \"pad\"}; radial takes start, startRadius, end, endRadius; sweep takes centre, startAngle, endAngle; solid takes palette and alpha. Optional transform [xx, yx, xy, yy, dx, dy] and composite (multiply, screen and the other COLRv1 modes). Points are font units. With a master, only that master changes, so the paint varies over the axes; give the paint to every master first. An empty paint makes the layer flat again.",
         params=(NAME, LAYER, Param("paint", "string", "The paint as JSON; empty for a flat palette colour.", False, 20000), MASTER),
         destructive=False, idempotent=True)
def set_paint(doc, name: str, layer: int, paint: str = "", master: str = "") -> dict:
    data = doc.need()
    _have(doc, name)
    layers = (data["masters"][0]["glyphs"][name].get("icon") or {}).get("layers") or []
    if not 0 <= layer < len(layers):
        raise CommandError("%s has %d colour layers, numbered from 0." % (name, len(layers)))
    try:
        given = json.loads(paint) if paint.strip() else None
    except ValueError:
        raise CommandError("paint is not valid JSON.") from None
    try:
        cleaned = paintlib.clean(given, len(_palette(data)))
        which = [model.master_index(data, master)] if master else list(range(len(data["masters"])))
    except ModelError as exc:
        raise CommandError(str(exc)) from None
    target = layers[layer]["glyph"]
    if master and len(data["masters"]) > 1:
        for j, m in enumerate(data["masters"]):
            other = next((x for x in (m["glyphs"][name].get("icon") or {}).get("layers") or [] if x["glyph"] == target), {})
            if j not in which and paintlib.shape(other.get("paint")) != paintlib.shape(cleaned):
                raise CommandError("A paint that varies keeps its type, number of stops, extend, composite and transform in every master: set it for every master first (leave master out), then change its values in one master.")
    for j in which:
        icon = _icon(doc, name, j)
        new = []
        for lay in icon.get("layers") or []:
            lay = dict(lay)
            if lay["glyph"] == target:
                if cleaned:
                    lay["paint"] = cleaned
                else:
                    lay.pop("paint", None)
            new.append(lay)
        icon["layers"] = new
        _put(doc, name, icon, j)
    return {"name": name, "layer": layer, "paint": cleaned, "masters": [data["masters"][j]["name"] for j in which]}


def _png(image: str) -> bytes:
    text = image.strip()
    if text.startswith("data:"):
        head, _, body = text.partition(",")
        if "image/png" not in head or "base64" not in head:
            raise CommandError("Give the bitmap as a PNG data URL or a PNG file path.")
        try:
            return base64.b64decode(body, validate=True)
        except ValueError:
            raise CommandError("The data URL is not base64.") from None
    try:
        return Path(text).expanduser().read_bytes()
    except OSError as exc:
        raise CommandError("The image could not be read: %s" % exc.strerror) from None


@command("colour.set_bitmap", "Set Bitmap Strike",
         "Give a glyph a colour bitmap for one pixel size (a strike): a PNG file path or PNG data URL. One em is size pixels; the image's bottom sits on the descender and its left on the glyph's origin. Colour builds write the strikes as sbix and CBDT/CBLC tables.",
         params=(NAME, Param("size", "integer", "Pixels per em of the strike, 8 to 512, like 64 or 128.", True),
                 Param("image", "string", "A PNG file path or a PNG data URL.", True, 6_000_000)),
         destructive=False, idempotent=True)
def set_bitmap(doc, name: str, size: int, image: str) -> dict:
    doc.need()
    _have(doc, name)
    if not BITMAP_SIZES[0] <= size <= BITMAP_SIZES[1]:
        raise CommandError("A strike's size is %d to %d pixels per em." % BITMAP_SIZES)
    raw = _png(image)
    if len(raw) > BITMAP_BYTES:
        raise CommandError("A bitmap is at most 4 MB.")
    try:
        w, h, _ = trace.png_rgba(raw)
    except (ModelError, ValueError) as exc:
        raise CommandError(str(exc) or "The image is not a PNG FormMark can read.") from None
    if w > BITMAP_SIDE or h > BITMAP_SIDE:
        raise CommandError("A bitmap is at most %d pixels on a side." % BITMAP_SIDE)
    icon = _icon(doc, name)
    icon["bitmaps"] = dict(icon.get("bitmaps") or {}, **{str(size): base64.b64encode(raw).decode("ascii")})
    _put(doc, name, icon)
    return {"name": name, "size": size, "width": w, "height": h, "sizes": sorted(int(s) for s in icon["bitmaps"])}


@command("colour.remove_bitmap", "Remove Bitmap Strike", "Remove a glyph's colour bitmap at one pixel size.",
         params=(NAME, Param("size", "integer", "The strike's pixels per em.", True)), destructive=True, idempotent=True)
def remove_bitmap(doc, name: str, size: int) -> dict:
    doc.need()
    _have(doc, name)
    icon = _icon(doc, name)
    left = {k: v for k, v in (icon.get("bitmaps") or {}).items() if int(k) != size}
    if left:
        icon["bitmaps"] = left
    else:
        icon.pop("bitmaps", None)
    _put(doc, name, icon)
    return {"name": name, "sizes": sorted(int(s) for s in left)}


@command("colour.set_svg", "Set SVG Source",
         "Keep an SVG document as a glyph's colour source, edited in FormMark and built into the SVG table: the SVG text, or a path to an .svg file. Its viewBox spans the ascender to the descender; scripts, event attributes and outside links are removed.",
         params=(NAME, Param("svg", "string", "The SVG document, or a path to an .svg file.", True, 1_000_000)),
         destructive=False, idempotent=True)
def set_svg(doc, name: str, svg: str) -> dict:
    doc.need()
    _have(doc, name)
    text = svg.strip()
    if not text.startswith("<"):
        try:
            text = Path(text).expanduser().read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            raise CommandError("The SVG file could not be read: %s" % (getattr(exc, "strerror", None) or exc)) from None
    try:
        cleaned = svgsource.clean(text)
        elements = svgsource.elements(cleaned)
    except ModelError as exc:
        raise CommandError(str(exc)) from None
    icon = _icon(doc, name)
    icon["svg"] = cleaned
    _put(doc, name, icon)
    return {"name": name, "elements": elements}


@command("colour.remove_svg", "Remove SVG Source", "Remove a glyph's SVG colour source.",
         params=(NAME,), destructive=True, idempotent=True)
def remove_svg(doc, name: str) -> dict:
    doc.need()
    _have(doc, name)
    icon = _icon(doc, name)
    icon.pop("svg", None)
    _put(doc, name, icon)
    return {"name": name}


@command("colour.set_svg_colour", "Recolour SVG Element",
         "Change the fill, stroke or stop-color of one element of a glyph's SVG source, by the element's index as colour.read lists it.",
         params=(NAME, Param("element", "integer", "The element's index from colour.read.", True),
                 Param("colour", "string", "A hex colour like #e8b546, or none.", True, 10),
                 Param("property", "string", "fill, stroke or stop-color; fill when left out.", False, 12)),
         destructive=False, idempotent=True)
def set_svg_colour(doc, name: str, element: int, colour: str, property: str = "fill") -> dict:
    doc.need()
    _have(doc, name)
    icon = _icon(doc, name)
    if not icon.get("svg"):
        raise CommandError("%s has no SVG source; give it one with colour.set_svg." % name)
    try:
        icon["svg"] = svgsource.set_colour(icon["svg"], element, property, colour)
        elements = svgsource.elements(icon["svg"])
    except ModelError as exc:
        raise CommandError(str(exc)) from None
    _put(doc, name, icon)
    return {"name": name, "elements": elements}
