import base64
import hashlib
import os
import plistlib
import re
import struct
import xml.etree.ElementTree as ET
from pathlib import Path

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.ttLib import TTFont, TTLibError

from app.doc import outline, paths, svgimport
from app.doc.model import ModelError
from app.library import index

FILE_MAX = 2_000_000
FOLDER_MAX = 5000
SIG = 16
TAG_ATTR = "com.apple.metadata:_kMDItemUserTags"
PRESENTATION = ("fill", "stroke", "stroke-width", "stroke-linecap", "stroke-linejoin", "stroke-miterlimit", "fill-rule", "clip-rule", "style", "color", "opacity")


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9_.-]+", "-", text.lower()).strip("-.") or "icon"


def finder_tags(path: Path) -> list:
    getx = getattr(os, "getxattr", None)
    raw = None
    try:
        if getx:
            raw = getx(str(path), TAG_ATTR)
        else:
            import ctypes
            import ctypes.util

            lib = ctypes.CDLL(ctypes.util.find_library("c"))
            size = lib.getxattr(str(path).encode(), TAG_ATTR.encode(), None, 0, 0, 0)
            if size > 0:
                buf = ctypes.create_string_buffer(size)
                lib.getxattr(str(path).encode(), TAG_ATTR.encode(), buf, size, 0, 0)
                raw = buf.raw
    except (OSError, AttributeError, TypeError):
        return []
    if not raw:
        return []
    try:
        return [_slug(str(t).split("\n")[0]) for t in plistlib.loads(raw)]
    except Exception:
        return []


def _svg_row(name: str, text: str, tags=()) -> dict:
    root = ET.fromstring(text.encode("utf-8"))
    view = outline.svg_view_box(text) or (0, 0, 24, 24)
    body = "".join(ET.tostring(child, encoding="unicode") for child in root if not str(child.tag).endswith(("metadata", "title", "desc")))
    body = re.sub(r'\sxmlns(:\w+)?="[^"]*"', "", body).replace("ns0:", "")
    inherited = " ".join('%s="%s"' % (k, v.replace('"', "&quot;")) for k, v in root.attrib.items() if k in PRESENTATION)
    if inherited:
        body = "<g %s>%s</g>" % (inherited, body)
    if view[0] or view[1]:
        body = '<g transform="translate(%s %s)">%s</g>' % (-view[0], -view[1], body)
    return {"name": name, "body": body, "w": view[2], "h": view[3], "tags": list(tags), "format": "svg"}


def _png_row(name: str, raw: bytes, tags=()) -> dict:
    if raw[:8] != b"\x89PNG\r\n\x1a\n" or len(raw) < 24:
        raise ModelError("%s is not a PNG." % name)
    w, h = struct.unpack(">II", raw[16:24])
    data = base64.b64encode(raw).decode()
    return {"name": name, "body": '<image width="%d" height="%d" href="data:image/png;base64,%s"/>' % (w, h, data), "w": w, "h": h, "tags": list(tags), "format": "png"}


def import_folder(folder: str, name: str = "", licence: str = "", group: str = "My icons") -> dict:
    root = Path(folder).expanduser()
    if not root.is_dir():
        raise ModelError("%s is not a folder." % folder)
    files = sorted(p for p in root.rglob("*") if p.suffix.lower() in (".svg", ".png", ".pdf") and p.is_file())[:FOLDER_MAX]
    if not files:
        raise ModelError("The folder has no SVG or PNG icons.")
    rows, skipped, seen = [], [], set()
    for p in files:
        if p.suffix.lower() == ".pdf":
            skipped.append({"file": p.name, "reason": "PDF icons are not read yet; export them as SVG."})
            continue
        if p.stat().st_size > FILE_MAX:
            skipped.append({"file": p.name, "reason": "larger than 2 MB"})
            continue
        base = _slug(str(p.relative_to(root).with_suffix("")).replace(os.sep, "-"))
        icon_name, n = base, 2
        while icon_name in seen:
            icon_name, n = "%s-%d" % (base, n), n + 1
        seen.add(icon_name)
        tags = finder_tags(p) + [_slug(part) for part in p.relative_to(root).parts[:-1]]
        try:
            if p.suffix.lower() == ".svg":
                text = p.read_text("utf-8", errors="replace")
                svgimport.parse(text)
                rows.append(_svg_row(icon_name, text, tags))
            else:
                rows.append(_png_row(icon_name, p.read_bytes(), tags))
        except (ModelError, ET.ParseError, OSError) as exc:
            skipped.append({"file": p.name, "reason": str(exc)})
    if not rows:
        raise ModelError("No icon in the folder could be read.")
    sid = index.add_set(name or root.name, name or root.name, "import", licence, group)
    index.add_icons(sid, rows)
    return {"set": sid, "added": len(rows), "skipped": skipped}


def import_font(path: str, name: str = "", licence: str = "", group: str = "My icons") -> dict:
    p = Path(path).expanduser()
    try:
        font = TTFont(str(p), fontNumber=0)
    except (TTLibError, OSError) as exc:
        raise ModelError("The font could not be read: %s" % exc) from None
    cmap = font.getBestCmap() or {}
    gs = font.getGlyphSet()
    upm = font["head"].unitsPerEm
    asc = font["hhea"].ascent if "hhea" in font else upm
    desc = font["hhea"].descent if "hhea" in font else 0
    height = asc - desc
    rows, seen = [], set()
    for code, gname in sorted(cmap.items()):
        if code < 0x21 or gname in seen:
            continue
        seen.add(gname)
        pen = SVGPathPen(gs)
        gs[gname].draw(pen)
        d = pen.getCommands()
        if not d:
            continue
        width = max(1, gs[gname].width or upm)
        rows.append({"name": _slug(gname), "body": '<path transform="matrix(1 0 0 -1 0 %d)" d="%s" fill="currentColor"/>' % (asc, d),
                     "w": width, "h": height, "codepoint": "%04X" % code, "tags": [], "format": "svg"})
    if not rows:
        raise ModelError("The font has no drawn glyphs with Unicode values.")
    label = name or (font["name"].getBestFamilyName() or p.stem)
    sid = index.add_set(label, label, "import", licence, group)
    index.add_icons(sid, rows)
    return {"set": sid, "added": len(rows)}


def import_sprite(path: str = "", svg: str = "", cell: int = 0, name: str = "", licence: str = "", group: str = "My icons") -> dict:
    p = Path(path).expanduser() if path else None
    if p and p.suffix.lower() == ".png":
        if cell <= 0:
            raise ModelError("A PNG sprite sheet needs cell, the size of one icon in pixels.")
        raw = p.read_bytes()
        if raw[:8] != b"\x89PNG\r\n\x1a\n":
            raise ModelError("The sprite sheet is not a PNG.")
        w, h = struct.unpack(">II", raw[16:24])
        data = base64.b64encode(raw).decode()
        rows = []
        for y in range(0, h - cell + 1, cell):
            for x in range(0, w - cell + 1, cell):
                rows.append({"name": "cell-%d-%d" % (y // cell, x // cell), "w": cell, "h": cell, "format": "png",
                             "body": '<image x="%d" y="%d" width="%d" height="%d" href="data:image/png;base64,%s"/>' % (-x, -y, w, h, data)})
        label = name or p.stem
    else:
        text = svg or (p.read_text("utf-8", errors="replace") if p else "")
        if not text.strip():
            raise ModelError("Give a sprite file path or SVG text.")
        if re.search(r"<!ENTITY", text, re.I):
            raise ModelError("The sprite declares entities, which FormMark does not read.")
        root = ET.fromstring(text.encode("utf-8"))
        rows = []
        for el in root.iter():
            if not str(el.tag).endswith("symbol") or not el.attrib.get("id"):
                continue
            vb = [float(v) for v in re.findall(r"[-+]?(?:\d+\.?\d*|\.\d+)", el.attrib.get("viewBox", "0 0 24 24"))][:4] or [0, 0, 24, 24]
            body = "".join(ET.tostring(child, encoding="unicode") for child in el)
            body = re.sub(r'\sxmlns(:\w+)?="[^"]*"', "", body).replace("ns0:", "")
            if vb[0] or vb[1]:
                body = '<g transform="translate(%s %s)">%s</g>' % (-vb[0], -vb[1], body)
            rows.append({"name": _slug(el.attrib["id"]), "body": body, "w": vb[2], "h": vb[3], "format": "svg"})
        label = name or (p.stem if p else "sprite")
    if not rows:
        raise ModelError("The sprite holds no symbols with ids, or the sheet is smaller than one cell.")
    sid = index.add_set(label, label, "import", licence, group)
    index.add_icons(sid, rows)
    return {"set": sid, "added": len(rows)}


def import_project(project: dict, licence: str = "", group: str = "My icons") -> dict:
    master = project["masters"][0]
    glyphs = master["glyphs"]
    upm = master["info"].get("unitsPerEm", 1000)
    asc = master["info"].get("ascender", upm)
    rows = []
    for name in project["glyphOrder"]:
        g = glyphs[name]
        if (g.get("icon") or {}).get("layerOf"):
            continue
        d = outline.svg_path(g, glyphs)
        if not d:
            continue
        rows.append({"name": _slug(name), "w": g.get("width") or upm, "h": upm, "format": "svg", "tags": [],
                     "codepoint": "%04X" % g["unicodes"][0] if g.get("unicodes") else "",
                     "body": '<path transform="matrix(1 0 0 -1 0 %s)" d="%s" fill="currentColor"/>' % (outline._num(asc), d)})
    if not rows:
        raise ModelError("The project has no drawn glyphs.")
    sid = index.add_set("project-" + project["name"], project["name"], "project", licence, group)
    index.add_icons(sid, rows)
    return {"set": sid, "added": len(rows)}


def _contours(row) -> list:
    art = svgimport.parse(index.svg_of(row))
    out = list(art["fills"])
    for s in art["strokes"]:
        out += paths.stroke(s["contours"], max(s["width"], 0.5), s["cap"], s["join"], 4.0)
    return out


def geometry(row) -> tuple:
    cs = _contours(row)
    pts = [(p["x"], p["y"]) for c in cs for p in c]
    if not pts:
        return "", ""
    x0, y0 = min(p[0] for p in pts), min(p[1] for p in pts)
    size = max(max(p[0] for p in pts) - x0, max(p[1] for p in pts) - y0) or 1
    norm = sorted(";".join("%.2f,%.2f" % ((p["x"] - x0) / size, (p["y"] - y0) / size) for p in c) for c in cs)
    geo = hashlib.sha1("|".join(norm).encode()).hexdigest()[:16]
    cx = (size - (max(p[0] for p in pts) - x0)) / 2
    cy = (size - (max(p[1] for p in pts) - y0)) / 2
    polys = [paths.flatten([{**p, "x": (p["x"] - x0 + cx) / size, "y": (p["y"] - y0 + cy) / size} for p in c], 6) for c in cs if c and c[0].get("type") != "move"]
    bits = []
    for gy in range(SIG):
        for gx in range(SIG):
            pt = ((gx + 0.5) / SIG, (gy + 0.5) / SIG)
            bits.append("1" if paths._winding(pt, polys) else "0")
    return geo, "".join(bits)


def ensure_shapes(rows) -> None:
    c = index.db()
    todo = [r for r in rows if not r["sig"]]
    for r in todo:
        try:
            geo, sig = geometry(r)
        except (ModelError, ET.ParseError, ValueError, ZeroDivisionError):
            geo, sig = "-", "0" * (SIG * SIG)
        with index._lock:
            c.execute("update icons set geo = ?, sig = ? where id = ?", (geo, sig, r["id"]))


def duplicates(set_ids: list) -> list:
    if not set_ids:
        raise ModelError("Choose the sets to look for duplicates in.")
    c = index.db()
    q = "select * from icons where set_id in (%s) and format = 'svg'" % ",".join("?" * len(set_ids))
    with index._lock:
        rows = c.execute(q, set_ids).fetchall()
    if len(rows) > 6000:
        raise ModelError("Pick fewer sets: %d icons is more than one duplicate search reads." % len(rows))
    ensure_shapes(rows)
    with index._lock:
        rows = c.execute(q.replace("select *", "select id, set_id, name, geo"), set_ids).fetchall()
    groups: dict = {}
    for r in rows:
        if r["geo"] and r["geo"] != "-":
            groups.setdefault(r["geo"], []).append({"id": r["id"], "set": r["set_id"], "name": r["name"]})
    return [g for g in groups.values() if len(g) > 1]


def similar(icon_id: int, limit: int = 24) -> list:
    c = index.db()
    with index._lock:
        me = c.execute("select * from icons where id = ?", (int(icon_id),)).fetchone()
    if me is None:
        raise ModelError("There is no library icon %s." % icon_id)
    ensure_shapes([me])
    with index._lock:
        me = c.execute("select * from icons where id = ?", (int(icon_id),)).fetchone()
        pool = c.execute("select * from icons where id != ? and format = 'svg' and (category = ? or set_id = ?) limit 1500", (int(icon_id), me["category"] or "", me["set_id"])).fetchall()
    ensure_shapes(pool)
    with index._lock:
        pool = c.execute("select icons.*, sets.name as set_name, sets.licence as licence, sets.credit as credit from icons join sets on sets.id = icons.set_id"
                         " where icons.id != ? and icons.format = 'svg' and (icons.category = ? or icons.set_id = ?) and icons.sig is not null limit 1500",
                         (int(icon_id), me["category"] or "", me["set_id"])).fetchall()
    def grow(sig):
        on = {i for i, b in enumerate(sig) if b == "1"}
        out = set(on)
        for i in on:
            x, y = i % SIG, i // SIG
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                if 0 <= x + dx < SIG and 0 <= y + dy < SIG:
                    out.add((y + dy) * SIG + x + dx)
        return on, out

    mine, mine_wide = grow(me["sig"] or "")

    def score(sig):
        theirs, theirs_wide = grow(sig)
        if not mine or not theirs:
            return 0.0
        near = (len(mine & theirs_wide) / len(mine) + len(theirs & mine_wide) / len(theirs)) / 2
        return (near + len(mine & theirs) / len(mine | theirs)) / 2

    ranked = sorted(((score(r["sig"] or ""), r) for r in pool), key=lambda t: -t[0])[:max(1, min(100, int(limit)))]
    return [{**index.summary(r), "score": round(s, 3)} for s, r in ranked if s > 0]


def jsx(svg: str, name: str) -> str:
    comp = "".join(part.capitalize() for part in re.split(r"[^a-zA-Z0-9]+", name) if part) or "Icon"
    if comp[0].isdigit():
        comp = "Icon" + comp
    body = re.sub(r"\b(stroke|fill|clip|font|text)-(\w)", lambda m: m.group(1) + m.group(2).upper(), svg)
    body = body.replace('class="', 'className="').replace("<svg ", "<svg {...props} ", 1)
    return "export function %s(props) {\n  return (\n    %s\n  );\n}\n" % (comp, body)


def data_uri(svg: str) -> str:
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode("utf-8")).decode()

