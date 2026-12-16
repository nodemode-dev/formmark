import base64
import io
from xml.sax.saxutils import quoteattr

from fontTools.ttLib import newTable
from fontTools.ttLib.tables.sbixGlyph import Glyph as SbixGlyph
from fontTools.ttLib.tables.sbixStrike import Strike as SbixStrike

from app.doc import trace


def strikes(project: dict, order: list) -> dict:
    glyphs = project["masters"][0]["glyphs"]
    out: dict = {}
    for name in order:
        for size, data in ((glyphs.get(name) or {}).get("icon") or {}).get("bitmaps", {}).items():
            try:
                png = base64.b64decode(data)
                w, h, _ = trace.png_rgba(png)
            except Exception:
                continue
            out.setdefault(int(size), {})[name] = (png, w, h)
    return dict(sorted(out.items()))


def _metrics(project: dict, ppem: int, name: str, w: int, h: int) -> dict:
    info = project["masters"][0]["info"]
    upm = float(info.get("unitsPerEm", 1000))
    k = ppem / upm
    desc = float(info.get("descender", 0))
    width = float(project["masters"][0]["glyphs"][name].get("width", 0)) or w / k
    return {"bearingX": 0, "bearingY": round(desc * k) + h, "advance": max(0, min(255, round(width * k))), "originY": round(desc * k)}


def add_sbix(font, project: dict, table: dict) -> None:
    sbix = newTable("sbix")
    sbix.version = 1
    sbix.flags = 1
    sbix.strikes = {}
    for ppem, items in table.items():
        strike = SbixStrike(ppem=ppem, resolution=72)
        for name, (png, w, h) in items.items():
            m = _metrics(project, ppem, name, w, h)
            strike.glyphs[name] = SbixGlyph(glyphName=name, graphicType="png ", imageData=png, originOffsetX=0, originOffsetY=m["originY"])
        sbix.strikes[ppem] = strike
    font["sbix"] = sbix


def _line(direction: str, asc: int, desc: int, widest: int) -> str:
    vals = {"ascender": asc, "descender": desc, "widthMax": widest, "caretSlopeNumerator": 0, "caretSlopeDenominator": 0, "caretOffset": 0,
            "minOriginSB": 0, "minAdvanceSB": 0, "maxBeforeBL": 0, "minAfterBL": 0, "pad1": 0, "pad2": 0}
    return '<sbitLineMetrics direction="%s">%s</sbitLineMetrics>' % (direction, "".join('<%s value="%d"/>' % kv for kv in vals.items()))


def _runs(ids: list) -> list:
    runs: list = []
    for gid in sorted(ids):
        if runs and gid == runs[-1][-1] + 1:
            runs[-1].append(gid)
        else:
            runs.append([gid])
    return runs


def add_cbdt(font, project: dict, table: dict) -> None:
    rev = font.getReverseGlyphMap()
    order = font.getGlyphOrder()
    info = project["masters"][0]["info"]
    upm = float(info.get("unitsPerEm", 1000))
    data, loc = [], []
    for index, (ppem, items) in enumerate(table.items()):
        k = ppem / upm
        asc, desc = max(-128, min(127, round(float(info.get("ascender", upm)) * k))), max(-128, min(127, round(float(info.get("descender", 0)) * k)))
        glyph_xml = []
        for name, (png, w, h) in items.items():
            m = _metrics(project, ppem, name, w, h)
            glyph_xml.append('<cbdt_bitmap_format_17 name=%s><SmallGlyphMetrics><height value="%d"/><width value="%d"/><BearingX value="%d"/><BearingY value="%d"/><Advance value="%d"/></SmallGlyphMetrics><rawimagedata>%s</rawimagedata></cbdt_bitmap_format_17>'
                             % (quoteattr(name), min(255, h), min(255, w), m["bearingX"], max(-128, min(127, m["bearingY"])), m["advance"], png.hex()))
        data.append('<strikedata index="%d">%s</strikedata>' % (index, "".join(glyph_xml)))
        subs = "".join('<eblc_index_sub_table_1 imageFormat="17" firstGlyphIndex="%d" lastGlyphIndex="%d">%s</eblc_index_sub_table_1>' % (
            run[0], run[-1], "".join('<glyphLoc id="%d" name=%s/>' % (g, quoteattr(order[g])) for g in run)) for run in _runs([rev[n] for n in items]))
        widest = min(255, max(w for _, w, _ in items.values()))
        loc.append('<strike index="%d"><bitmapSizeTable>%s%s<colorRef value="0"/><startGlyphIndex value="0"/><endGlyphIndex value="0"/><ppemX value="%d"/><ppemY value="%d"/><bitDepth value="32"/><flags value="1"/></bitmapSizeTable>%s</strike>'
                   % (index, _line("hori", asc, desc, widest), _line("vert", asc, desc, widest), min(255, ppem), min(255, ppem), subs))
    xml = '<?xml version="1.0" encoding="UTF-8"?><ttFont><CBDT><header version="3.0"/>%s</CBDT><CBLC><header version="3.0"/>%s</CBLC></ttFont>' % ("".join(data), "".join(loc))
    font.importXML(io.BytesIO(xml.encode("utf-8")))


def add_bitmaps(font, project: dict) -> list:
    order = set(font.getGlyphOrder())
    table = strikes(project, [n for n in project["glyphOrder"] if n in order])
    if not table:
        return []
    add_sbix(font, project, table)
    tables = ["sbix"]
    small = {ppem: items for ppem, items in table.items() if ppem <= 255 and all(w <= 255 and h <= 255 for _, w, h in items.values())}
    if small:
        add_cbdt(font, project, small)
        tables.append("CBDT")
        tables.append("CBLC")
    return tables
