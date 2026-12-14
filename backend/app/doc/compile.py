import io
import re

from fontTools.feaLib.builder import addOpenTypeFeaturesFromString
from fontTools.feaLib.error import FeatureLibError
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.t2CharStringPen import T2CharStringPen

from app.doc import features, outline


def _where(exc: Exception) -> tuple:
    loc = getattr(exc, "location", None)
    line = getattr(loc, "line", None)
    column = getattr(loc, "column", None)
    if line is None:
        m = re.search(r":(\d+):(\d+)", str(exc))
        if m:
            line, column = int(m.group(1)), int(m.group(2))
    lines = [x.strip() for x in str(exc).splitlines() if x.strip()]
    message = re.sub(r"^[^:]*:\d+:\d+:\s*", "", " ".join(lines)) if lines else exc.__class__.__name__
    message = re.sub(r"\s+at\s+\S+:\d+:\d+", "", message)
    return line, column, message[:400]


def metrics_font(project: dict, master_index: int = 0, outlines: bool = False, text: str | None = None):
    built = build_font(project, master_index, outlines, text)
    return built["data"], built["order"], built["warning"]


def build_font(project: dict, master_index: int = 0, outlines: bool = False, text: str | None = None) -> dict:
    master = project["masters"][master_index]
    glyphs = dict(master["glyphs"])
    info = master["info"]
    upm = int(info.get("unitsPerEm", 1000))
    order = [n for n in project["glyphOrder"] if n in glyphs]
    if ".notdef" in order:
        order.remove(".notdef")
    order = [".notdef"] + order
    if project.get("kind") == "icons":
        for name, code in features.icon_letters(project, master_index).items():
            if name not in glyphs:
                glyphs[name] = {"width": upm // 2, "unicodes": [code], "contours": [], "components": []}
                order.append(name)
    fb = FontBuilder(upm, isTTF=False)
    fb.setupGlyphOrder(order)
    cmap = {}
    for n in order:
        for u in glyphs.get(n, {}).get("unicodes", []):
            cmap.setdefault(u, n)
    fb.setupCharacterMap(cmap)
    charstrings, hmtx = {}, {}
    for n in order:
        g = glyphs.get(n) or {"width": upm // 2, "contours": [], "components": []}
        width = int(round(g.get("width", 0)))
        pen = T2CharStringPen(width, None)
        if outlines:
            outline.draw(g, glyphs, pen)
        charstrings[n] = pen.getCharString()
        box = outline.bounds(g, glyphs) if outlines else None
        hmtx[n] = (width, int(round(box[0])) if box else 0)
    ps = re.sub(r"[^A-Za-z0-9-]", "", "%s-%s" % (info.get("familyName", project["name"]), info.get("styleName", "Regular"))) or "FormMarkPreview"
    fb.setupCFF(ps, {"FullName": ps}, charstrings, {})
    fb.setupHorizontalMetrics(hmtx)
    asc, desc = int(info.get("ascender", upm * 0.8)), int(info.get("descender", -upm * 0.2))
    fb.setupHorizontalHeader(ascent=asc, descent=desc)
    fb.setupNameTable({"familyName": str(info.get("familyName", project["name"])), "styleName": str(info.get("styleName", "Regular"))})
    fb.setupOS2(sTypoAscender=asc, sTypoDescender=desc, usWinAscent=max(asc, 0), usWinDescent=max(-desc, 0))
    fb.setupPost()
    fea, head, mine, used, _ = features.build(project, master_index, text)
    warning = ""
    error = None
    if fea.strip():
        try:
            addOpenTypeFeaturesFromString(fb.font, fea)
        except (FeatureLibError, Exception) as exc:
            line, column, message = _where(exc)
            if line is not None and head < line <= head + mine + 1 and mine:
                error = {"line": min(line - head, mine), "column": column if line - head <= mine else None, "message": message, "in": "features"}
            else:
                error = {"line": None, "column": column, "message": message, "in": "generated"}
            warning = "The features could not be built for the preview: %s" % message[:300]
    buf = io.BytesIO()
    fb.font.recalcBBoxes = outlines
    if not outlines:
        fb.font["hhea"].advanceWidthMax = max((m[0] for m in fb.font["hmtx"].metrics.values()), default=0)
    fb.font.save(buf)
    return {"data": buf.getvalue(), "order": order, "warning": warning, "error": error, "generated": used, "font": fb.font}


def check_features(project: dict, master_index: int = 0, text: str | None = None) -> dict:
    last = build_font(project, master_index, text=text)
    font = last["font"]
    tags = set()
    for table in ("GSUB", "GPOS"):
        if table in font:
            fl = font[table].table.FeatureList
            tags.update(r.FeatureTag for r in (fl.FeatureRecord if fl else []))
    return {"ok": last["error"] is None, "error": last["error"], "generated": last["generated"], "features": sorted(tags)}
