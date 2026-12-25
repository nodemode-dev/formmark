import html
import json
import unicodedata
from itertools import chain
from pathlib import Path

import ufo2ft
from fontTools.ttLib import TTFont

from app.build import colour, fonts
from app.doc import features, model

PUA_START = 0xE001
PUA_END = 0xF8FF
ENDINGS = ("ttf", "woff2", "woff", "json", "css", "html")


def icon_names(project: dict) -> list:
    glyphs = project["masters"][0]["glyphs"]
    layer_glyphs = {l["glyph"] for g in glyphs.values() for l in (g.get("icon") or {}).get("layers") or []}
    return [n for n in project["glyphOrder"] if n not in (".notdef", "space") and n not in layer_glyphs and glyphs[n].get("export") is not False
            and (glyphs[n].get("contours") or glyphs[n].get("components"))]


def assign(project: dict, names: list) -> dict:
    kept = dict(model.icons_settings(project).get("codepoints") or {})
    glyphs = project["masters"][0]["glyphs"]
    given = set(kept.values())
    used = given | {u for g in glyphs.values() for u in g.get("unicodes") or []}
    after = max([PUA_START - 1] + [v for v in given if PUA_START <= v <= PUA_END]) + 1
    free = (v for v in chain(range(after, PUA_END + 1), range(PUA_START, after)) if v not in used)
    for n in names:
        if n in kept:
            continue
        own = next((u for u in glyphs[n].get("unicodes") or [] if unicodedata.category(chr(u)) == "Co" and u not in given), None)
        kept[n] = own or next(free, None)
        if kept[n] is None:
            raise model.ModelError("The Private Use Area is full.")
        given.add(kept[n])
    return kept


def class_names(names: list) -> dict:
    out, taken = {}, set()
    for n in sorted(names, key=lambda n: "." in n):
        word, k = n.replace(".", "-"), 2
        while word in taken:
            word, k = "%s-%d" % (n.replace(".", "-"), k), k + 1
        taken.add(word)
        out[n] = word
    return out


def build(project: dict, folder: Path, prefix: str = "icon", colour_version: int | None = 0, svg_table: bool = False, progress=None) -> dict:
    if project.get("kind") != "icons":
        raise model.ModelError("An icon font is built from an icon set.")
    names = icon_names(project)
    if not names:
        raise model.ModelError("The set has no drawn icons.")
    points = assign(project, names)
    fam = fonts.family(project)
    base = fonts.safe(fam)
    if progress:
        progress("Building the icon font")
    ufo = fonts.ufo_for(project, 0, "Regular")
    own = {n: [points[n]] for n in names}
    mapped = {points[n] for n in names}
    for n in names + [n for n in ufo.keys() if n not in own]:
        g = ufo[n]
        extra = [u for u in dict.fromkeys(g.unicodes) if u not in mapped]
        mapped.update(extra)
        g.unicodes = own.get(n, []) + extra
    upm = int(project["masters"][0]["info"].get("unitsPerEm", 1000))
    for name, code in features.icon_letters(project).items():
        if name not in ufo and code not in mapped:
            g = ufo.newGlyph(name)
            g.width = upm // 2
            g.unicodes = [code]
    ufo.lib["public.glyphOrder"] = list(ufo.lib["public.glyphOrder"]) + [n for n in ufo.keys() if n not in ufo.lib["public.glyphOrder"]]
    font = ufo2ft.compileTTF(ufo, removeOverlaps=False, featureWriters=[])
    tables = colour.add_colour(font, project, colour_version, svg_table) if colour_version is not None else []
    ttf = folder / ("%s.ttf" % base)
    font.save(ttf)
    files = [ttf]
    for flavor in ("woff2", "woff"):
        f = TTFont(ttf)
        f.flavor = flavor
        out = ttf.with_suffix("." + flavor)
        f.save(out)
        files.append(out)
    mapping = {n: "%04x" % points[n] for n in names}
    words = {n: features.icon_ligature_text(n, project["masters"][0]["glyphs"][n]) for n in names}
    (folder / ("%s.json" % base)).write_text(json.dumps({"family": fam, "prefix": prefix, "codepoints": mapping, "ligatures": words}, indent=2) + "\n", encoding="utf-8")
    classes = class_names(names)
    (folder / ("%s.css" % base)).write_text(css(fam, base, prefix, mapping, classes), encoding="utf-8")
    (folder / ("%s.html" % base)).write_text(cheatsheet(fam, base, prefix, mapping, words, classes), encoding="utf-8")
    files += [folder / ("%s.%s" % (base, x)) for x in ("json", "css", "html")]
    return {"files": [str(f) for f in files], "codepoints": points, "icons": len(names), "colour": tables}


def css(fam: str, base: str, prefix: str, mapping: dict, classes: dict) -> str:
    head = ('@font-face {\n  font-family: "%s";\n  src: url("%s.woff2") format("woff2"), url("%s.woff") format("woff"), url("%s.ttf") format("truetype");\n'
            '  font-weight: normal;\n  font-style: normal;\n  font-display: block;\n}\n\n'
            '.%s {\n  font-family: "%s" !important;\n  font-style: normal;\n  font-weight: normal;\n  font-variant: normal;\n  line-height: 1;\n  speak: never;\n'
            '  text-transform: none;\n  -webkit-font-smoothing: antialiased;\n  -moz-osx-font-smoothing: grayscale;\n  font-feature-settings: "liga";\n}\n\n') % (fam, base, base, base, prefix, fam)
    return head + "".join('.%s-%s::before { content: "\\%s"; }\n' % (prefix, classes[n], cp) for n, cp in mapping.items())


def cheatsheet(fam: str, base: str, prefix: str, mapping: dict, words: dict, classes: dict) -> str:
    cards = "".join('<button class="c" data-n="%s" data-k="%s" data-w="%s"><i class="%s %s-%s"></i><b>%s</b><small>U+%s</small></button>' % (
        html.escape(n), cp, html.escape(words.get(n, "")), prefix, prefix, html.escape(classes[n]), html.escape(n), cp.upper()) for n, cp in mapping.items())
    return ('<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>%s</title>'
            '<link rel="stylesheet" href="%s.css"><style>body{margin:0;font:14px system-ui,sans-serif;background:#111;color:#eee}header{position:sticky;top:0;padding:16px;background:#111;display:flex;gap:12px;align-items:center}'
            'input{flex:1;max-width:420px;padding:8px 10px;border-radius:8px;border:1px solid #333;background:#1a1a1a;color:#eee}main{display:grid;grid-template-columns:repeat(auto-fill,minmax(120px,1fr));gap:8px;padding:0 16px 16px}'
            '.c{display:grid;gap:6px;justify-items:center;padding:14px 8px;border:1px solid #2a2a2a;border-radius:10px;background:#181818;color:inherit;cursor:pointer}.c:hover{border-color:#e8b546}.c i{font-size:32px}.c b{font-weight:500;font-size:12px;word-break:break-all}'
            '.c small{color:#888}#t{position:fixed;bottom:16px;left:50%%;transform:translateX(-50%%);padding:8px 12px;border-radius:8px;background:#e8b546;color:#111;opacity:0;transition:opacity .2s}</style></head>'
            '<body><header><strong>%s</strong><input id="q" placeholder="Search %d icons" autofocus><span>Click to copy the class</span></header><main id="g">%s</main><div id="t"></div>'
            '<script>const q=document.getElementById("q"),t=document.getElementById("t");q.addEventListener("input",()=>{const v=q.value.toLowerCase();for(const c of document.querySelectorAll(".c"))c.hidden=!!v&&!c.dataset.n.toLowerCase().includes(v)&&!c.dataset.w.includes(v)});'
            'document.getElementById("g").addEventListener("click",e=>{const c=e.target.closest(".c");if(!c)return;const s=c.firstElementChild.className;navigator.clipboard&&navigator.clipboard.writeText(s);t.textContent="Copied "+s;t.style.opacity=1;setTimeout(()=>t.style.opacity=0,1200)});</script></body></html>\n'
            ) % (html.escape(fam), base, html.escape(fam), len(mapping), cards)
