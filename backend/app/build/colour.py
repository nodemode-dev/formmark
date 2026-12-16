from fontTools.colorLib.builder import buildCOLR, buildCPAL
from fontTools.ttLib import newTable
from fontTools.ttLib.tables.S_V_G_ import SVGDocument

from app.build import bitmaps
from app.doc import model, outline, paint, svgsource


def _rgba(hexcolour: str) -> tuple:
    h = hexcolour.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    r, g, b = (int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
    a = int(h[6:8], 16) / 255 if len(h) == 8 else 1.0
    return (r, g, b, a)


def layered(project: dict) -> dict:
    glyphs = project["masters"][0]["glyphs"]
    out = {}
    for name in project["glyphOrder"]:
        layers = (glyphs[name].get("icon") or {}).get("layers") or []
        good = [(l["glyph"], int(l.get("palette", 0))) for l in layers if l.get("glyph") in glyphs]
        if good:
            out[name] = good
    return out


def palettes(project: dict) -> list:
    pals = model.icons_settings(project).get("palettes") or [["#000000"]]
    width = max(len(p) for p in pals)
    return [[_rgba(c) for c in p] + [(0, 0, 0, 1)] * (width - len(p)) for p in pals]


def lib_keys(project: dict, master_index: int, version: int, order: set) -> dict:
    glyphs = paint.colour_glyphs(project, master_index, version, order)
    if not glyphs:
        return {}
    return {"com.github.googlei18n.ufo2ft.colorPalettes": palettes(project), "com.github.googlei18n.ufo2ft.colorLayers": glyphs}


def add_colour(font, project: dict, version: int = 0, svg: bool = False, master_index: int = 0, colr: bool = True) -> list:
    order = set(font.getGlyphOrder())
    tables = []
    layers = layered(project)
    layers = {b: [(g, i) for g, i in ls if g in order] for b, ls in layers.items() if b in order}
    if colr:
        glyphs = paint.colour_glyphs(project, master_index, version, order)
        if glyphs:
            font["CPAL"] = buildCPAL(palettes(project))
            font["COLR"] = buildCOLR(glyphs, glyphMap=font.getReverseGlyphMap(), version=None if version == 1 else 0)
            tables += ["COLR v%d" % font["COLR"].version, "CPAL"]
    if add_svg(font, project, layers if svg else {}, master_index):
        tables.append("SVG")
    tables += bitmaps.add_bitmaps(font, project)
    return tables


def _stops(p: dict, pal: list) -> str:
    return "".join('<stop offset="%s" stop-color="%s" stop-opacity="%s"/>' % (s["offset"], pal[s["palette"]] if s["palette"] < len(pal) else "#000000", s["alpha"]) for s in p["stops"])


def _layer_svg(k: str, lay: dict, d: str, pal: list) -> str:
    p = lay.get("paint")
    colour = lambda i: pal[i] if i < len(pal) else "#000000"
    if not p or p["type"] == "sweep":
        return '<path fill="%s" d="%s"/>' % (colour(paint.fallback(lay)), d)
    if p["type"] == "solid":
        return '<path fill="%s" fill-opacity="%s" d="%s"/>' % (colour(p["palette"]), p["alpha"], d)
    tr = ' gradientTransform="matrix(%s)"' % " ".join(str(v) for v in p["transform"]) if "transform" in p else ""
    if p["type"] == "linear":
        (x1, y1), (x2, y2) = p["start"], p["end"]
        grad = '<linearGradient id="p%s" gradientUnits="userSpaceOnUse" spreadMethod="%s" x1="%s" y1="%s" x2="%s" y2="%s"%s>%s</linearGradient>' % (k, p["extend"], x1, y1, x2, y2, tr, _stops(p, pal))
    else:
        grad = '<radialGradient id="p%s" gradientUnits="userSpaceOnUse" spreadMethod="%s" fx="%s" fy="%s" fr="%s" cx="%s" cy="%s" r="%s"%s>%s</radialGradient>' % (
            k, p["extend"], p["start"][0], p["start"][1], p["startRadius"], p["end"][0], p["end"][1], p["endRadius"], tr, _stops(p, pal))
    return '<defs>%s</defs><path fill="url(#p%s)" d="%s"/>' % (grad, k, d)


def add_svg(font, project: dict, layers: dict, master_index: int = 0) -> bool:
    glyphs = project["masters"][master_index]["glyphs"]
    first = project["masters"][0]["glyphs"]
    info = project["masters"][0]["info"]
    pal = (model.icons_settings(project).get("palettes") or [["#000000"]])[0]
    rev = font.getReverseGlyphMap()
    docs = {}
    for base in layers:
        gid = rev[base]
        own = (glyphs[base].get("icon") or {}).get("layers") or []
        paths = "".join(_layer_svg("%d-%d" % (gid, k), lay, outline.svg_path(glyphs[lay["glyph"]], glyphs), pal) for k, lay in enumerate(own) if lay.get("glyph") in glyphs and lay["glyph"] in rev)
        docs[gid] = '<svg xmlns="http://www.w3.org/2000/svg"><g id="glyph%d" transform="scale(1,-1)">%s</g></svg>' % (gid, paths)
    for name in project["glyphOrder"]:
        source = (first.get(name, {}).get("icon") or {}).get("svg")
        if source and name in rev:
            docs[rev[name]] = svgsource.table_document(source, rev[name], float(info.get("ascender", 1000)), float(info.get("descender", 0)))
    if not docs:
        return False
    table = newTable("SVG ")
    table.docList = [SVGDocument(docs[gid], gid, gid, False) for gid in sorted(docs)]
    font["SVG "] = table
    return True
