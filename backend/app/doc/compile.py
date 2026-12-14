import io
import re

from fontTools.feaLib.builder import addOpenTypeFeaturesFromString
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.t2CharStringPen import T2CharStringPen

from app.doc import outline

POSITIONAL = ("isol", "init", "medi", "fina")


def _auto_features(order: list, features: str) -> str:
    have = set(order)
    out = []
    for tag in POSITIONAL:
        if re.search(r"\bfeature\s+%s\b" % tag, features or ""):
            continue
        subs = ["  sub %s by %s;" % (n[: -len(tag) - 1], n) for n in order if n.endswith("." + tag) and n[: -len(tag) - 1] in have]
        if subs:
            out.append("feature %s {\n  lookupflag IgnoreMarks;\n%s\n} %s;" % (tag, "\n".join(subs), tag))
    return "\n".join(out)


def _kern(master: dict, order: list, groups: dict) -> str:
    have = set(order)
    lines = []
    for left, rights in sorted((master.get("kerning") or {}).items()):
        for right, value in sorted(rights.items()):
            l_ok = left in have or (left.startswith("public.kern1.") and left in groups)
            r_ok = right in have or (right.startswith("public.kern2.") and right in groups)
            if l_ok and r_ok and value:
                lines.append("  pos %s %s %d;" % ("@" + _cls(left) if left in groups else left, "@" + _cls(right) if right in groups else right, round(value)))
    if not lines:
        return ""
    classes = "\n".join("@%s = [%s];" % (_cls(g), " ".join(m for m in members if m in have)) for g, members in groups.items() if g.startswith("public.kern") and any(m in have for m in members))
    return "%s\nfeature kern {\n%s\n} kern;" % (classes, "\n".join(lines))


def _cls(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9_]", "_", name)


def metrics_font(project: dict, master_index: int = 0, outlines: bool = False):
    master = project["masters"][master_index]
    glyphs = master["glyphs"]
    info = master["info"]
    upm = int(info.get("unitsPerEm", 1000))
    order = [n for n in project["glyphOrder"] if n in glyphs]
    if ".notdef" in order:
        order.remove(".notdef")
    order = [".notdef"] + order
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
    fea = "\n".join(t for t in (project.get("features") or "", _auto_features(order, project.get("features") or ""), _kern(master, order, project.get("groups") or {})) if t.strip())
    warning = ""
    if fea.strip():
        try:
            addOpenTypeFeaturesFromString(fb.font, fea)
        except Exception as exc:
            warning = "The features could not be built for the preview: %s" % str(exc).splitlines()[0][:300]
    buf = io.BytesIO()
    fb.font.save(buf)
    return buf.getvalue(), order, warning
