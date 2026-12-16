import re
import xml.etree.ElementTree as ET

from app.doc import outline
from app.doc.model import ModelError

SVG_NS = "http://www.w3.org/2000/svg"
XLINK_NS = "http://www.w3.org/1999/xlink"
SOURCE_MAX = 1_000_000
DROP = {"script", "foreignObject", "iframe", "embed", "object", "audio", "video", "animate", "animateMotion", "animateTransform", "set", "handler", "listener"}
SHAPES = {"path", "rect", "circle", "ellipse", "line", "polyline", "polygon", "text", "use"}
PROPS = ("fill", "stroke", "stop-color")
COLOUR = re.compile(r"^#[0-9a-fA-F]{6}$")
SAFE_HREF = re.compile(r"^(#[A-Za-z0-9_.:\-]+|data:image/(png|jpeg|webp);base64,[A-Za-z0-9+/=\s]+)$")

ET.register_namespace("", SVG_NS)
ET.register_namespace("xlink", XLINK_NS)


def _tag(el) -> str:
    return el.tag.split("}", 1)[1] if isinstance(el.tag, str) and "}" in el.tag else str(el.tag)


def _read(text: str):
    if not isinstance(text, str) or not text.strip():
        raise ModelError("The SVG source is empty.")
    if len(text) > SOURCE_MAX:
        raise ModelError("An SVG glyph source is at most 1 MB.")
    if re.search(r"<!ENTITY|<!DOCTYPE", text, re.I):
        raise ModelError("The SVG declares a document type or entities, which FormMark does not read.")
    try:
        root = ET.fromstring(text.strip().encode("utf-8"))
    except ET.ParseError as exc:
        raise ModelError("The SVG could not be read: %s" % exc) from None
    if _tag(root) != "svg":
        raise ModelError("The source is not an SVG document.")
    return root


def _scrub(root) -> None:
    for parent in list(root.iter()):
        for child in list(parent):
            if not isinstance(child.tag, str) or _tag(child) in DROP:
                parent.remove(child)
    for el in root.iter():
        for k in list(el.attrib):
            name = k.split("}", 1)[-1].lower()
            value = el.attrib[k]
            if name.startswith("on"):
                del el.attrib[k]
            elif name == "href" and not SAFE_HREF.match(value.strip()):
                del el.attrib[k]
            elif re.search(r"url\(\s*['\"]?(?!#)", value, re.I) or "javascript:" in value.lower():
                del el.attrib[k]
        if _tag(el) == "style" and el.text:
            el.text = re.sub(r"@import[^;]*;?|url\(\s*['\"]?(?!#)[^)]*\)", "", el.text, flags=re.I)


def _write(root) -> str:
    return ET.tostring(root, encoding="unicode")


def view_box(root) -> tuple:
    vb = root.attrib.get("viewBox")
    if vb:
        nums = [float(x) for x in re.split(r"[\s,]+", vb.strip()) if x]
        if len(nums) == 4 and nums[2] > 0 and nums[3] > 0:
            return tuple(nums)
    w = outline._num(_length(root.attrib.get("width")))
    h = outline._num(_length(root.attrib.get("height")))
    if w > 0 and h > 0:
        return (0.0, 0.0, float(w), float(h))
    raise ModelError("The SVG needs a viewBox, or a width and height.")


def _length(text) -> float:
    m = re.match(r"\s*([-+]?(?:\d+\.?\d*|\.\d+))", str(text or ""))
    return float(m.group(1)) if m else 0.0


def clean(text: str) -> str:
    root = _read(text)
    _scrub(root)
    view_box(root)
    return _write(root)


def _get(el, prop: str) -> str:
    style = el.attrib.get("style") or ""
    m = re.search(r"(?:^|;)\s*%s\s*:\s*([^;]+)" % re.escape(prop), style)
    if m:
        return m.group(1).strip()
    return el.attrib.get(prop, "")


def _set(el, prop: str, value: str) -> None:
    style = el.attrib.get("style") or ""
    pattern = r"((?:^|;)\s*%s\s*:\s*)([^;]+)" % re.escape(prop)
    if re.search(pattern, style):
        el.attrib["style"] = re.sub(pattern, lambda m: m.group(1) + value, style, count=1)
    else:
        el.attrib[prop] = value


def elements(text: str) -> list:
    root = _read(text)
    out = []
    for i, el in enumerate(root.iter()):
        tag = _tag(el)
        values = {p: _get(el, p) for p in PROPS}
        if tag in SHAPES or tag == "stop" or any(values.values()):
            row = {"index": i, "tag": tag}
            if el.attrib.get("id"):
                row["id"] = el.attrib["id"]
            for p, v in values.items():
                if v:
                    row[p] = v
            if tag in SHAPES and "fill" not in row:
                row["fill"] = "inherit"
            out.append(row)
    return out


def set_colour(text: str, index: int, prop: str, colour: str) -> str:
    if prop not in PROPS:
        raise ModelError("The property is fill, stroke or stop-color.")
    value = str(colour).strip()
    if not (COLOUR.match(value) or value == "none"):
        raise ModelError("A colour is a hex colour like #e8b546, or none.")
    root = _read(text)
    nodes = list(root.iter())
    if not 0 <= index < len(nodes):
        raise ModelError("The SVG has %d elements, numbered from 0." % len(nodes))
    _set(nodes[index], prop, value.lower())
    return _write(root)


def table_document(text: str, gid: int, ascender: float, descender: float) -> str:
    root = _read(text)
    _scrub(root)
    vx, vy, vw, vh = view_box(root)
    k = (ascender - descender) / vh
    group = ET.Element("{%s}g" % SVG_NS, {"id": "glyph%d" % gid, "transform": "translate(0,%s) scale(%s) translate(%s,%s)" % (
        outline._num(round(-ascender, 4)), outline._num(round(k, 6)), outline._num(round(-vx, 4)), outline._num(round(-vy, 4)))})
    for child in list(root):
        root.remove(child)
        group.append(child)
    for key in ("viewBox", "width", "height", "x", "y", "preserveAspectRatio"):
        root.attrib.pop(key, None)
    root.append(group)
    return _write(root)
