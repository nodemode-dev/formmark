import base64
import html
import io
import re

from app.doc import model
from app.doc.project import project as document
from app.export import icons as export_icons
from app.export import raster

PNG_SIZES = (16, 24, 32, 48, 64, 128, 256, 512)
PROOF_MAX = 600
TEMPLATES = [
    {"uriTemplate": "formmark://icon/{name}.svg", "name": "icon-svg", "title": "An icon of the open set as SVG", "mimeType": "image/svg+xml"},
    {"uriTemplate": "formmark://glyph/{name}.svg", "name": "glyph-svg", "title": "Any glyph of the open project as SVG on its advance width, for fonts and icon sets", "mimeType": "image/svg+xml"},
    {"uriTemplate": "formmark://png/{size}/{name}.png", "name": "glyph-png", "title": "A glyph or icon drawn as a PNG, size one of %s" % ", ".join(map(str, PNG_SIZES)), "mimeType": "image/png"},
    {"uriTemplate": "formmark://proof.html", "name": "proof", "title": "A proof page of every glyph, with names, as one HTML document", "mimeType": "text/html"},
    {"uriTemplate": "formmark://library/{set}/{name}.svg", "name": "library-svg", "title": "A library icon as SVG, like formmark://library/lucide/arrow-left.svg", "mimeType": "image/svg+xml"},
]
GLYPH = re.compile(r"^formmark://glyph/(.+)\.svg$")
PNG = re.compile(r"^formmark://png/(\d+)/(.+)\.png$")


def _record(name: str) -> dict:
    doc = document()
    with doc.lock:
        data = doc.need()
        i = model.master_index(data, None)
        if name not in data["masters"][i]["glyphs"]:
            raise LookupError("There is no glyph %s in the open project. formmark_get_doc lists the glyphs." % name)
        return export_icons.project_records(data, [name], i)[0]


def read(uri: str) -> dict | None:
    g = GLYPH.match(uri)
    if g:
        return {"uri": uri, "mimeType": "image/svg+xml", "text": export_icons.svg_doc(_record(g.group(1)))}
    p = PNG.match(uri)
    if p:
        size = int(p.group(1))
        if size not in PNG_SIZES:
            raise ValueError("A PNG size is one of %s; %d is not." % (", ".join(map(str, PNG_SIZES)), size))
        img = raster.render(_record(p.group(2)), size, "#000000", "#ffffff")
        buf = io.BytesIO()
        img.save(buf, "PNG")
        return {"uri": uri, "mimeType": "image/png", "blob": base64.b64encode(buf.getvalue()).decode("ascii")}
    if uri == "formmark://proof.html":
        return {"uri": uri, "mimeType": "text/html", "text": proof()}
    return None


def proof() -> str:
    doc = document()
    with doc.lock:
        data = doc.need()
        i = model.master_index(data, None)
        names = [n for n in (data.get("glyphOrder") or list(data["masters"][i]["glyphs"])) if n in data["masters"][i]["glyphs"]]
        shown = names[:PROOF_MAX]
        recs = export_icons.project_records(data, shown, i)
        family = data["masters"][i]["info"].get("familyName") or "FormMark project"
    cells = "".join('<figure>%s<figcaption>%s</figcaption></figure>' % (export_icons.svg_doc(r, 1), html.escape(r["name"])) for r in recs)
    more = "<p>%d more glyphs are not shown.</p>" % (len(names) - len(shown)) if len(names) > len(shown) else ""
    return (
        "<!DOCTYPE html><html><head><meta charset=\"utf-8\"><title>%s proof</title><style>"
        "body{font:13px system-ui,sans-serif;margin:24px;color:#111;background:#fff}"
        "main{display:grid;grid-template-columns:repeat(auto-fill,minmax(88px,1fr));gap:12px}"
        "figure{margin:0;text-align:center}svg{height:64px;width:auto;max-width:100%%;display:block;margin:0 auto 4px}"
        "figcaption{font-size:11px;color:#555;overflow-wrap:anywhere}</style></head>"
        "<body><h1>%s</h1><p>%d glyphs, revision %d.</p><main>%s</main>%s</body></html>"
    ) % (html.escape(family), html.escape(family), len(names), doc.revision, cells, more)
