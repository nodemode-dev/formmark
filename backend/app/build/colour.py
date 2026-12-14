from fontTools.colorLib.builder import buildCOLR, buildCPAL
from fontTools.ttLib import newTable
from fontTools.ttLib.tables import otTables as ot
from fontTools.ttLib.tables.S_V_G_ import SVGDocument

from app.doc import model, outline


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
    pals = (model.icons_settings(project).get("palettes") or [["#000000"]]) if project.get("kind") == "icons" else [["#000000"]]
    width = max(len(p) for p in pals)
    return [[_rgba(c) for c in p] + [(0, 0, 0, 1)] * (width - len(p)) for p in pals]


def add_colour(font, project: dict, version: int = 0, svg: bool = False) -> list:
    layers = layered(project)
    if not layers:
        return []
    order = set(font.getGlyphOrder())
    layers = {b: [(g, i) for g, i in ls if g in order] for b, ls in layers.items() if b in order}
    font["CPAL"] = buildCPAL(palettes(project))
    if version == 1:
        paints = {}
        for base, ls in layers.items():
            paints[base] = (ot.PaintFormat.PaintColrLayers, [
                {"Format": ot.PaintFormat.PaintGlyph, "Paint": {"Format": ot.PaintFormat.PaintSolid, "PaletteIndex": i, "Alpha": 1.0}, "Glyph": g} for g, i in ls])
        font["COLR"] = buildCOLR(paints, version=1, glyphMap=font.getReverseGlyphMap())
    else:
        font["COLR"] = buildCOLR(layers)
    tables = ["COLR v%d" % version, "CPAL"]
    if svg:
        add_svg(font, project, layers)
        tables.append("SVG")
    return tables


def add_svg(font, project: dict, layers: dict) -> None:
    glyphs = project["masters"][0]["glyphs"]
    pal = model.icons_settings(project).get("palettes", [["#000000"]])[0] if project.get("kind") == "icons" else ["#000000"]
    docs = []
    rev = font.getReverseGlyphMap()
    for base, ls in layers.items():
        gid = rev[base]
        paths = "".join('<path fill="%s" d="%s"/>' % (pal[i] if i < len(pal) else "#000000", outline.svg_path(glyphs[g], glyphs)) for g, i in ls)
        docs.append(SVGDocument('<svg xmlns="http://www.w3.org/2000/svg"><g id="glyph%d" transform="scale(1,-1)">%s</g></svg>' % (gid, paths), gid, gid, False))
    table = newTable("SVG ")
    table.docList = docs
    font["SVG "] = table
