import hashlib
import re
import xml.etree.ElementTree as ET

from app.doc import svgsource, svgstyle

KEEP = {"svg", "g", "path", "rect", "circle", "ellipse", "line", "polyline", "polygon", "text", "tspan", "textPath", "defs", "use", "symbol", "switch",
        "clipPath", "mask", "pattern", "linearGradient", "radialGradient", "stop", "filter", "marker", "image"}
WRAP = ("fill", "stroke", "stroke-width", "stroke-linecap", "stroke-linejoin", "stroke-miterlimit", "stroke-dasharray", "fill-rule", "clip-rule", "style", "color", "opacity")
STYLES = svgstyle.PRESENTATION | {"mix-blend-mode", "isolation", "transform", "transform-origin", "transform-box", "mask-type", "marker", "font", "white-space",
                                  "shape-rendering", "text-rendering", "image-rendering"}
PAGE = {"class", "role", "tabindex", "name", "lang", "autofocus", "accesskey", "popover", "slot", "part"}
FETCHES = re.compile(r"\\|(?:image-set|cross-fade|image|element|src|paint)\(", re.I)
LOCAL = re.compile(r"url\(\s*(['\"]?)#([^)'\"]+)\1\s*\)", re.I)


def _local(el) -> None:
    ns, _, tag = el.tag[1:].partition("}") if el.tag.startswith("{") else (svgsource.SVG_NS, "", el.tag)
    el.tag = ("g" if tag == "a" else tag) if ns == svgsource.SVG_NS else ""
    for k in list(el.attrib):
        name = k.split("}", 1)[-1]
        if "}" in k:
            value = el.attrib.pop(k)
            if name == "href":
                el.attrib.setdefault("href", value)
        elif name.lower() in PAGE or name.lower().startswith(("on", "data-", "aria-")):
            del el.attrib[k]
    if tag == "a":
        el.attrib.pop("href", None)


def clean(root) -> None:
    svgstyle.inline(root)
    salt = "i" + hashlib.sha1(ET.tostring(root)).hexdigest()[:10]
    ids: dict = {}
    new = lambda old: ids.setdefault(old.strip(), "%s-%d" % (salt, len(ids) + 1))
    for el in root.iter():
        _local(el)
        if "style" in el.attrib:
            kept = ";".join("%s:%s" % (k, v) for k, v, _ in svgstyle.declarations(el.attrib.pop("style")) if k in STYLES and not FETCHES.search(v) and ("url(" not in v.lower() or LOCAL.search(v)))
            if kept:
                el.attrib["style"] = kept
        for k, v in list(el.attrib.items()):
            if FETCHES.search(v):
                del el.attrib[k]
            elif k == "href" and v.strip().startswith("#"):
                el.attrib[k] = "#" + new(v.strip()[1:])
            else:
                el.attrib[k] = LOCAL.sub(lambda m: "url(#%s)" % new(m.group(2)), v)
    for el in root.iter():
        if "id" in el.attrib:
            name = ids.get(el.attrib.pop("id").strip())
            if name:
                el.attrib["id"] = name
    svgsource._scrub(root)
    for parent in list(root.iter()):
        for child in list(parent):
            if child.tag not in KEEP and not child.tag.startswith("fe"):
                parent.remove(child)


def body(el, view) -> str:
    children = list(el)
    wrap = {k: v for k, v in el.attrib.items() if k in WRAP}
    if wrap:
        group = ET.Element("g", wrap)
        group.extend(children)
        children = [group]
    out = "".join(ET.tostring(c, encoding="unicode") for c in children)
    if view[0] or view[1]:
        out = '<g transform="translate(%s %s)">%s</g>' % (-view[0], -view[1], out)
    return out


def clean_body(text: str) -> str:
    spaces = "".join(' xmlns:%s="urn:%s"' % (p, p) for p in sorted(set(re.findall(r"[\s</]([A-Za-z_][\w.-]*):[A-Za-z_]", text)) - {"xlink", "xml", "xmlns"}))
    try:
        root = ET.fromstring('<svg xmlns="%s" xmlns:xlink="%s"%s>%s</svg>' % (svgsource.SVG_NS, svgsource.XLINK_NS, spaces, text))
    except ET.ParseError:
        return ""
    clean(root)
    return body(root, (0, 0))
