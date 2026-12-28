import json
import re
import zipfile
from itertools import chain, count
from pathlib import Path

from fontTools.pens.basePen import BasePen
from fontTools.pens.pointPen import PointToSegmentPen
from fontTools.pens.svgPathPen import SVGPathPen

from app.doc import interp, model, outline, svgimport
from app.export import raster

FORMATS = ("svg", "png", "webp", "jpg", "pdf", "ico", "icns", "xcode", "android", "adaptive", "sfsymbols", "ts", "react", "vue", "svelte", "sprite", "web")
CASES = ("kebab", "snake", "camel", "pascal", "keep")
NAMED = 10


def _num(v: float, precision: int) -> str:
    s = ("%." + str(precision) + "f") % v
    return s.rstrip("0").rstrip(".") if "." in s else s


def path_d(contours: list, precision: int = 2) -> str:
    pen = SVGPathPen(None, ntos=lambda v: _num(v, precision))
    pp = PointToSegmentPen(pen)
    for c in contours:
        pp.beginPath()
        for p in c:
            pp.addPoint((p["x"], p["y"]), segmentType=p.get("type"), smooth=bool(p.get("smooth")))
        pp.endPath()
    return pen.getCommands()


def _flatten(glyph: dict, glyphs: dict) -> list:
    from app.doc.outline import Collect
    from fontTools.pens.pointPen import SegmentToPointPen

    collect = Collect()
    outline.draw(glyph, glyphs, SegmentToPointPen(collect))
    return collect.contours


def project_records(project: dict, names: list, master: int = 0, location: dict | None = None) -> list:
    m = project["masters"][master]
    info = m["info"]
    top = float(info.get("ascender", 1000))
    bottom = float(info.get("descender", 0))
    if project.get("kind") == "icons":
        top, bottom = float(info.get("unitsPerEm", 1000)), 0.0
    glyphs = m["glyphs"]
    pal = (model.icons_settings(project).get("palettes") or [["#000000"]])[0] if project.get("kind") == "icons" else ["#000000"]
    out = []
    for n in names:
        g = glyphs[n]
        if location:
            g = interp.instance_glyph(project, n, location)
        flip = lambda cs: [[{**p, "x": p["x"], "y": top - p["y"]} for p in c] for c in cs]
        width = float(g.get("width") or info.get("unitsPerEm", 1000))
        rec = {"name": n, "contours": flip(_flatten(g, glyphs)), "view": (0.0, 0.0, width, top - bottom)}
        layers = (g.get("icon") or {}).get("layers") or []
        if layers:
            rec["layers"] = [(flip(_flatten(glyphs[l["glyph"]], glyphs)), pal[l.get("palette", 0)] if l.get("palette", 0) < len(pal) else "#000000") for l in layers if l.get("glyph") in glyphs]
        out.append(rec)
    return out


def library_records(items: list) -> list:
    from app.library import index

    out = []
    for icon_id in items:
        item = index.icon(index.find(icon_id) if isinstance(icon_id, str) and not icon_id.isdigit() else int(icon_id))
        art = svgimport.parse(item["svg"])
        view = art["view"] or (0, 0, 24, 24)
        made = svgimport.to_icon(art, view[3], 1.0, False, live=False)
        contours = [[{**p, "y": view[3] - p["y"] + view[1], "x": p["x"]} for p in c] for c in made["contours"]]
        out.append({"name": item["name"], "set": item["set"], "contours": contours,"view": (view[0], view[1], view[2], view[3]), "licence": item.get("licence"), "credit": item.get("credit")})
    return out


def file_name(name: str, prefix: str = "", suffix: str = "", case: str = "kebab") -> str:
    words = [w for w in re.split(r"[^A-Za-z0-9]+|(?<=[a-z0-9])(?=[A-Z])", name) if w]
    if case == "snake":
        base = "_".join(w.lower() for w in words)
    elif case == "camel":
        base = words[0].lower() + "".join(w.capitalize() for w in words[1:]) if words else name
    elif case == "pascal":
        base = "".join(w.capitalize() for w in words)
    elif case == "keep":
        base = re.sub(r"[^A-Za-z0-9._-]+", "-", name)
    else:
        base = "-".join(w.lower() for w in words)
    return "%s%s%s" % (prefix, base or "icon", suffix)


def _pascal(name: str) -> str:
    out = file_name(name, case="pascal")
    return ("Icon" + out) if out[:1].isdigit() else out


def _distinct(recs: list, form, fold=str.lower) -> list:
    out, taken = [form(r["name"]) for r in recs], set()
    mixed = len({r["set"] for r in recs if r.get("set")}) > 1
    late = []
    for i in sorted(range(len(recs)), key=lambda i: recs[i]["name"] not in out[i]):
        if fold(out[i]) in taken:
            late.append(i)
        taken.add(fold(out[i]))
    for i in late:
        name, source = recs[i]["name"], recs[i].get("set")
        stem = name if re.search(r"[A-Za-z0-9]", name) else "icon"
        tries = chain(["%s-%s" % (source, stem)] if mixed and source else [], ("%s-%d" % (stem, n) for n in count(2)))
        out[i] = next(v for v in map(form, tries) if fold(v) not in taken)
        taken.add(fold(out[i]))
    return out


def svg_doc(rec: dict, precision: int = 2, current_colour: bool = True, size: int | None = None) -> str:
    x, y, w, h = rec["view"]
    dims = ' width="%d" height="%d"' % (size, size) if size else ""
    fill = "currentColor" if current_colour else "#000000"
    if rec.get("layers"):
        body = "".join('<path fill="%s" d="%s"/>' % (c if not current_colour or i else "currentColor", path_d(cs, precision)) for i, (cs, c) in enumerate(rec["layers"]))
    else:
        body = '<path d="%s"/>' % path_d(rec["contours"], precision)
    return '<svg xmlns="http://www.w3.org/2000/svg" viewBox="%s %s %s %s"%s fill="%s">%s</svg>' % (_num(x, 3), _num(y, 3), _num(w, 3), _num(h, 3), dims, fill, body)


class _PdfPen(BasePen):
    def __init__(self, place) -> None:
        super().__init__(None)
        self.place = place
        self.ops: list[str] = []
        self._start = None

    def _write(self, op: str, *pts) -> None:
        self.ops.append(" ".join(["%.3f %.3f" % self.place(*p) for p in pts] + [op]))

    def _moveTo(self, pt) -> None:
        self._start = pt
        self._write("m", pt)

    def _lineTo(self, pt) -> None:
        self._write("l", pt)

    def _curveToOne(self, p1, p2, p3) -> None:
        self._write("c", p1, p2, p3)

    def _closePath(self) -> None:
        self._write("h")

    def _endPath(self) -> None:
        self._write("l", self._start)
        self._write("h")


def pdf_doc(rec: dict, size: float = 24.0) -> bytes:
    x0, y0, w, h = rec["view"]
    k = size / max(w, h)
    pen = _PdfPen(lambda px, py: ((px - x0) * k, (h - (py - y0)) * k))
    pp = PointToSegmentPen(pen, outputImpliedClosingLine=True)
    for c in rec["contours"]:
        pp.beginPath()
        for p in c:
            pp.addPoint((p["x"], p["y"]), segmentType=p.get("type"), smooth=bool(p.get("smooth")))
        pp.endPath()
    stream = ("0 g\n" + "\n".join(pen.ops) + "\nf\n").encode("ascii")
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            ("<< /Type /Page /Parent 2 0 R /MediaBox [0 0 %.3f %.3f] /Contents 4 0 R >>" % (size, size)).encode("ascii"),
            b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"endstream"]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for i, o in enumerate(objs, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % i + o + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1) + b"".join(b"%010d 00000 n \n" % off for off in offsets)
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, xref)
    return bytes(out)


def _contents(images: list, props: dict | None = None) -> str:
    data = {"images": images, "info": {"author": "xcode", "version": 1}}
    if props:
        data["properties"] = props
    return json.dumps(data, indent=2) + "\n"


def android_vector(rec: dict, dp: int = 24, colour: str = "#FF000000", inset: float = 0.0) -> str:
    x, y, w, h = rec["view"]
    side = max(w, h)
    pad = side * inset / (1 - 2 * inset) if inset else 0
    vw, vh = side + 2 * pad, side + 2 * pad
    group = '<group android:translateX="%s" android:translateY="%s">' % (_num(pad - x + (side - w) / 2, 2), _num(pad - y + (side - h) / 2, 2))
    return ('<vector xmlns:android="http://schemas.android.com/apk/res/android"\n    android:width="%ddp"\n    android:height="%ddp"\n    android:viewportWidth="%s"\n    android:viewportHeight="%s">\n'
            '  %s\n    <path android:fillColor="%s" android:pathData="%s"/>\n  </group>\n</vector>\n') % (dp, dp, _num(vw, 2), _num(vh, 2), group, colour, path_d(rec["contours"]))


SF_COLUMNS = {"Ultralight-S": 559.0, "Regular-S": 1449.0, "Black-S": 2359.0}
SF_BASE, SF_CAP = 696.0, 625.541


def sf_template(recs_by_weight: dict, name: str) -> str:
    groups = []
    for wid, rec in recs_by_weight.items():
        x0, y0, w, h = rec["view"]
        k = (SF_BASE - SF_CAP) / (h * 0.75)
        tx = SF_COLUMNS[wid] - (w * k) / 2
        ty = SF_BASE - h * k * 0.875
        groups.append('<g id="%s" transform="matrix(%s 0 0 %s %s %s)"><path d="%s"/></g>' % (wid, _num(k, 5), _num(k, 5), _num(tx - x0 * k, 3), _num(ty - y0 * k, 3), path_d(rec["contours"])))
        groups.append('<line id="left-margin-%s" fill="none" stroke="#00AEEF" stroke-width="0.5" x1="%s" x2="%s" y1="600.785" y2="720.121"/>' % (wid, _num(tx, 3), _num(tx, 3)))
        groups.append('<line id="right-margin-%s" fill="none" stroke="#00AEEF" stroke-width="0.5" x1="%s" x2="%s" y1="600.785" y2="720.121"/>' % (wid, _num(tx + w * k, 3), _num(tx + w * k, 3)))
    guides = ('<g id="Guides"><g id="H-reference" style="fill:#27AAE1;stroke:none;" transform="matrix(1 0 0 1 339 696)"><path d="M0.993654 0L3.63775 0L29.3281-67.1323L30.0303-67.1323L30.0303-70.459L28.1226-70.459ZM11.6885-24.4799L46.9815-24.4799L46.2315-26.7285L12.4385-26.7285ZM55.1196 0L57.7637 0L30.6382-70.459L29.4326-70.459L29.4326-67.1323Z"/></g>'
              '<line id="Baseline-S" fill="none" stroke="#27AAE1" stroke-width="0.577" x1="263" x2="3036" y1="696" y2="696"/><line id="Capline-S" fill="none" stroke="#27AAE1" stroke-width="0.577" x1="263" x2="3036" y1="625.541" y2="625.541"/>'
              '<line id="Baseline-M" fill="none" stroke="#27AAE1" stroke-width="0.577" x1="263" x2="3036" y1="1126" y2="1126"/><line id="Capline-M" fill="none" stroke="#27AAE1" stroke-width="0.577" x1="263" x2="3036" y1="1055.54" y2="1055.54"/>'
              '<line id="Baseline-L" fill="none" stroke="#27AAE1" stroke-width="0.577" x1="263" x2="3036" y1="1556" y2="1556"/><line id="Capline-L" fill="none" stroke="#27AAE1" stroke-width="0.577" x1="263" x2="3036" y1="1485.54" y2="1485.54"/></g>')
    notes = '<g id="Notes"><text id="template-version" style="stroke:none;fill:black;font-family:sans-serif;font-size:13;text-anchor:end;" transform="matrix(1 0 0 1 3036 1933)">Template v.4.0</text><text style="stroke:none;fill:black;font-family:sans-serif;font-size:13;" transform="matrix(1 0 0 1 263 1933)">%s, exported by FormMark</text></g>' % name
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE svg PUBLIC "-//W3C//DTD SVG 1.1//EN" "http://www.w3.org/Graphics/SVG/1.1/DTD/svg11.dtd">\n'
            '<svg version="1.1" xmlns="http://www.w3.org/2000/svg" width="3300" height="2200">%s%s<g id="Symbols">%s</g></svg>\n') % (notes, guides, "".join(groups))


def export(recs: list, folder: Path, formats: list, options: dict, sf_weights: dict | None = None) -> dict:
    prefix, suffix, case = options.get("prefix", ""), options.get("suffix", ""), options.get("case", "kebab")
    precision = int(options.get("precision", 2))
    current = options.get("currentColour", True)
    colour = options.get("colour", "#000000")
    sizes = list(dict.fromkeys(int(s) for s in options.get("sizes", [24])))
    scales = list(dict.fromkeys(int(s) for s in options.get("scales", [1])))
    written = []

    def put(rel: str, data) -> None:
        p = folder / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(data, (bytes, bytearray)):
            p.write_bytes(data)
        else:
            p.write_text(data, encoding="utf-8")
        written.append(str(p))

    for fmt in formats:
        if fmt not in FORMATS:
            raise model.ModelError("Unknown export format %s; choose from %s." % (fmt, ", ".join(FORMATS)))
    plain = {"file": lambda n: file_name(n, prefix, suffix, case), "drawable": lambda n: file_name(n, "ic_", "", "snake"),
             "const": lambda n: file_name(n, "icon", "", "pascal"), "component": lambda n: _pascal(n) + "Icon"}
    given = {k: _distinct(recs, form) for k, form in plain.items()}
    given["key"] = _distinct(recs, str, str)
    recs = [{**r, **{k: v[i] for k, v in given.items()}} for i, r in enumerate(recs)]
    for fmt in formats:
        if fmt == "svg":
            for r in recs:
                put("svg/%s.svg" % r["file"], svg_doc(r, precision, current) + "\n")
        if fmt in ("png", "webp", "jpg"):
            for r in recs:
                for s in sizes:
                    for sc in scales:
                        img = raster.render(r, s * sc, colour, "#ffffff" if fmt == "jpg" else None)
                        tail = "" if sc == 1 else "@%dx" % sc
                        rel = "%s/%s-%d%s.%s" % (fmt, r["file"], s, tail, fmt)
                        (folder / rel).parent.mkdir(parents=True, exist_ok=True)
                        if fmt == "jpg":
                            img.convert("RGB").save(folder / rel, quality=92)
                        elif fmt == "webp":
                            raster.save_webp(img, folder / rel)
                        else:
                            img.save(folder / rel)
                        written.append(str(folder / rel))
        if fmt == "pdf":
            for r in recs:
                put("pdf/%s.pdf" % r["file"], pdf_doc(r, float(sizes[0])))
        if fmt in ("ico", "icns"):
            for r in recs:
                big = raster.render(r, 1024, colour)
                rel = "%s/%s.%s" % (fmt, r["file"], fmt)
                (folder / rel).parent.mkdir(parents=True, exist_ok=True)
                if fmt == "ico":
                    big.save(folder / rel, sizes=[(s, s) for s in (16, 24, 32, 48, 64, 128, 256)])
                else:
                    big.save(folder / rel)
                written.append(str(folder / rel))
        if fmt == "xcode":
            put("xcode/Icons.xcassets/Contents.json", _contents([]))
            for r in recs:
                n = r["file"]
                put("xcode/Icons.xcassets/%s.imageset/%s.pdf" % (n, n), pdf_doc(r, float(sizes[0])))
                put("xcode/Icons.xcassets/%s.imageset/Contents.json" % n, _contents([{"idiom": "universal", "filename": "%s.pdf" % n}],
                                                                                    {"preserves-vector-representation": True, "template-rendering-intent": "template"}))
            first = recs[0]
            img = raster.render(first, 1024, colour, options.get("background", "#ffffff"), 0.12)
            (folder / "xcode/Icons.xcassets/AppIcon.appiconset").mkdir(parents=True, exist_ok=True)
            img.convert("RGB").save(folder / "xcode/Icons.xcassets/AppIcon.appiconset/AppIcon-1024.png")
            written.append(str(folder / "xcode/Icons.xcassets/AppIcon.appiconset/AppIcon-1024.png"))
            put("xcode/Icons.xcassets/AppIcon.appiconset/Contents.json", _contents([{"filename": "AppIcon-1024.png", "idiom": "universal", "platform": "ios", "size": "1024x1024"}]))
        if fmt == "android":
            for r in recs:
                put("android/res/drawable/%s.xml" % r["drawable"], android_vector(r, sizes[0]))
        if fmt == "adaptive":
            r = recs[0]
            put("android/res/drawable/ic_launcher_foreground.xml", android_vector(r, 108, "#FFFFFFFF", 0.25))
            put("android/res/values/ic_launcher_background.xml", '<?xml version="1.0" encoding="utf-8"?>\n<resources>\n    <color name="ic_launcher_background">%s</color>\n</resources>\n' % options.get("background", "#1F2937"))
            adaptive = '<?xml version="1.0" encoding="utf-8"?>\n<adaptive-icon xmlns:android="http://schemas.android.com/apk/res/android">\n    <background android:drawable="@color/ic_launcher_background"/>\n    <foreground android:drawable="@drawable/ic_launcher_foreground"/>\n    <monochrome android:drawable="@drawable/ic_launcher_foreground"/>\n</adaptive-icon>\n'
            put("android/res/mipmap-anydpi-v26/ic_launcher.xml", adaptive)
            put("android/res/mipmap-anydpi-v26/ic_launcher_round.xml", adaptive)
        if fmt == "sfsymbols":
            for r in recs:
                weights = (sf_weights or {}).get(r["name"]) or {"Ultralight-S": r, "Regular-S": r, "Black-S": r}
                put("sfsymbols/%s.svg" % r["file"], sf_template(weights, r["name"]))
        if fmt == "ts":
            body = "".join("export const %s = { name: %s, viewBox: %s, d: %s } as const;\n" % (
                r["const"], json.dumps(r["name"]), json.dumps(" ".join(_num(v, 3) for v in r["view"])), json.dumps(path_d(r["contours"], precision))) for r in recs)
            body += "\nexport const icons = { %s } as const;\nexport type IconName = keyof typeof icons;\n" % ", ".join("%s: %s" % (json.dumps(r["key"]), r["const"]) for r in recs)
            put("ts/icons.ts", body)
        if fmt == "react":
            for r in recs:
                comp = r["component"]
                put("react/%s.tsx" % comp, "import type { SVGProps } from 'react';\n\nexport function %s(props: SVGProps<SVGSVGElement>) {\n  return (\n    <svg xmlns=\"http://www.w3.org/2000/svg\" viewBox=\"%s\" fill=\"currentColor\" width=\"1em\" height=\"1em\" aria-hidden=\"true\" {...props}>\n      <path d=\"%s\" />\n    </svg>\n  );\n}\n" % (comp, " ".join(_num(v, 3) for v in r["view"]), path_d(r["contours"], precision)))
            put("react/index.ts", "".join("export { %s } from './%s';\n" % (r["component"], r["component"]) for r in recs))
        if fmt == "vue":
            for r in recs:
                put("vue/%s.vue" % r["component"],'<template>\n  <svg xmlns="http://www.w3.org/2000/svg" viewBox="%s" fill="currentColor" width="1em" height="1em" aria-hidden="true">\n    <path d="%s" />\n  </svg>\n</template>\n' % (" ".join(_num(v, 3) for v in r["view"]), path_d(r["contours"], precision)))
        if fmt == "svelte":
            for r in recs:
                put("svelte/%s.svelte" % r["component"],'<svg xmlns="http://www.w3.org/2000/svg" viewBox="%s" fill="currentColor" width="1em" height="1em" aria-hidden="true" {...$$restProps}>\n  <path d="%s" />\n</svg>\n' % (" ".join(_num(v, 3) for v in r["view"]), path_d(r["contours"], precision)))
        if fmt == "sprite":
            symbols = "".join('<symbol id="%s" viewBox="%s"><path d="%s"/></symbol>' % (r["file"], " ".join(_num(v, 3) for v in r["view"]), path_d(r["contours"], precision)) for r in recs)
            put("sprite/sprite.svg", '<svg xmlns="http://www.w3.org/2000/svg" style="display:none">%s</svg>\n' % symbols)
        if fmt == "web":
            r = recs[0]
            put("web/favicon.svg", svg_doc(r, precision, False) + "\n")
            raster.render(r, 256, colour).save(folder / "web/favicon.ico", sizes=[(16, 16), (32, 32), (48, 48)])
            written.append(str(folder / "web/favicon.ico"))
            for s, n in ((16, "favicon-16x16.png"), (32, "favicon-32x32.png"), (180, "apple-touch-icon.png"), (192, "icon-192.png"), (512, "icon-512.png")):
                bg = options.get("background", "#ffffff") if s == 180 else None
                raster.render(r, s, colour, bg, 0.1 if bg else 0.0).save(folder / "web" / n)
                written.append(str(folder / "web" / n))
            put("web/manifest.webmanifest", json.dumps({"name": options.get("appName", r["name"]), "icons": [{"src": "icon-192.png", "sizes": "192x192", "type": "image/png"}, {"src": "icon-512.png", "sizes": "512x512", "type": "image/png"}],
                                                       "theme_color": options.get("background", "#ffffff"), "background_color": options.get("background", "#ffffff"), "display": "standalone"}, indent=2) + "\n")
    credits = sorted({r["credit"] for r in recs if r.get("credit")})
    if credits:
        put("CREDITS.txt", "\n".join(credits) + "\n")
    out = {"files": written, "count": len(written)}
    kinds = {"android": "drawable", "ts": "const", "react": "component", "vue": "component", "svelte": "component"}
    used = list(dict.fromkeys(kinds.get(f, "file") for f in formats if f not in ("adaptive", "web")))
    renamed = [(r, next((r[k] for k in used if r[k] != plain[k](r["name"])), None)) for r in recs]
    told = ["%s as %s" % ("%s:%s" % (r["set"], r["name"]) if r.get("set") else r["name"], new) for r, new in renamed if new]
    if told:
        out["notes"] = ["Icons with the same file name got names of their own: %s%s" % (", ".join(told[:NAMED]), " and %d more" % (len(told) - NAMED) if len(told) > NAMED else "")]
    if options.get("zip"):
        archive = folder.with_name(folder.name + ".zip")
        with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as z:
            for f in written:
                z.write(f, Path(f).relative_to(folder))
        out["zip"] = str(archive)
    return out
