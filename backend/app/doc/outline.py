from contextvars import ContextVar

from fontTools.pens.basePen import BasePen
from fontTools.pens.boundsPen import ControlBoundsPen
from fontTools.pens.pointPen import AbstractPointPen, PointToSegmentPen, SegmentToPointPen
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.svgLib.path import parse_path

from app.doc.model import ModelError, clean_contours

IDENTITY = [1, 0, 0, 1, 0, 0]
DEPTH = 32
FONT: ContextVar = ContextVar("formmark_font", default=None)


class Collect(AbstractPointPen):
    def __init__(self) -> None:
        self.contours: list[list[dict]] = []
        self.components: list[dict] = []
        self._points: list[dict] | None = None

    def beginPath(self, identifier=None, **kwargs) -> None:
        self._points = []

    def endPath(self) -> None:
        if self._points:
            self.contours.append(self._points)
        self._points = None

    def addPoint(self, pt, segmentType=None, smooth=False, name=None, identifier=None, **kwargs) -> None:
        point = {"x": _num(pt[0]), "y": _num(pt[1])}
        if segmentType:
            point["type"] = segmentType
            if smooth:
                point["smooth"] = True
        self._points.append(point)

    def addComponent(self, baseGlyphName, transformation, identifier=None, **kwargs) -> None:
        self.components.append({"base": baseGlyphName, "transform": [_num(v) for v in transformation]})


def _num(v):
    f = float(v)
    return int(f) if f.is_integer() else round(f, 3)


class QuadToCubic(BasePen):
    def __init__(self, out) -> None:
        super().__init__(None)
        self.out = out

    def _moveTo(self, pt) -> None:
        self.out.moveTo(pt)

    def _lineTo(self, pt) -> None:
        self.out.lineTo(pt)

    def _curveToOne(self, p1, p2, p3) -> None:
        self.out.curveTo(p1, p2, p3)

    def _qCurveToOne(self, p1, p2) -> None:
        p0 = self._getCurrentPoint()
        c1 = (p0[0] + 2 / 3 * (p1[0] - p0[0]), p0[1] + 2 / 3 * (p1[1] - p0[1]))
        c2 = (p2[0] + 2 / 3 * (p1[0] - p2[0]), p2[1] + 2 / 3 * (p1[1] - p2[1]))
        self.out.curveTo(c1, c2, p2)

    def _closePath(self) -> None:
        self.out.closePath()

    def _endPath(self) -> None:
        self.out.endPath()

    def addComponent(self, glyphName, transformation) -> None:
        self.out.addComponent(glyphName, transformation)


def draw_points(glyph: dict, pen) -> None:
    for contour in glyph.get("contours", []):
        pen.beginPath()
        for p in contour:
            pen.addPoint((p["x"], p["y"]), segmentType=p.get("type"), smooth=bool(p.get("smooth")))
        pen.endPath()
    for c in glyph.get("components", []):
        pen.addComponent(c["base"], tuple(c.get("transform") or IDENTITY))


def draw(glyph: dict, glyphs: dict, pen, depth: int = 0) -> None:
    if depth > DEPTH:
        raise ModelError("Components nest too deeply or refer back to themselves.")
    if glyph.get("booleans"):
        from app.doc import booleans

        try:
            glyph = booleans.flat(glyph, glyphs, depth)
        except ModelError as exc:
            if "nest too deeply" in str(exc):
                raise
    point_pen = PointToSegmentPen(pen)
    skinned = {s.get("contour") for s in glyph.get("skins") or []} if "skinOutline" in glyph else set()
    contours = [c for i, c in enumerate(glyph.get("contours", [])) if i not in skinned] + (glyph.get("skinOutline") or [] if skinned else [])
    for contour in contours:
        point_pen.beginPath()
        for p in contour:
            point_pen.addPoint((p["x"], p["y"]), segmentType=p.get("type"), smooth=bool(p.get("smooth")))
        point_pen.endPath()
    for c in glyph.get("components", []):
        base = glyphs.get(c["base"])
        if base is not None and (c.get("location") or base.get("axes")):
            from app.doc import varc

            base = varc.component_glyph(c, glyphs)
        if base is not None:
            draw(base, glyphs, TransformPen(pen, tuple(c.get("transform") or IDENTITY)), depth + 1)


def has_quadratic(glyph: dict) -> bool:
    return any(p.get("type") == "qcurve" for c in glyph.get("contours", []) for p in c) or any(c and not any(p.get("type") for p in c) for c in glyph.get("contours", []))


def to_cubic(glyph: dict) -> dict:
    if not has_quadratic(glyph):
        return glyph
    collect = Collect()
    point_pen = PointToSegmentPen(QuadToCubic(SegmentToPointPen(collect)))
    for contour in glyph.get("contours", []):
        point_pen.beginPath()
        for p in contour:
            point_pen.addPoint((p["x"], p["y"]), segmentType=p.get("type"), smooth=bool(p.get("smooth")))
        point_pen.endPath()
    return {**glyph, "contours": collect.contours}


def svg_path(glyph: dict, glyphs: dict) -> str:
    pen = SVGPathPen(None)
    draw(glyph, glyphs, pen)
    return pen.getCommands()


def bounds(glyph: dict, glyphs: dict):
    pen = ControlBoundsPen(None)
    draw(glyph, glyphs, pen)
    return list(pen.bounds) if pen.bounds else None


def svg_view_box(text: str):
    import re

    head = re.search(r"<svg\b[^>]*>", text, re.S)
    if not head:
        return None
    found = re.search(r'viewBox\s*=\s*["\']\s*([-\d.eE]+)[\s,]+([-\d.eE]+)[\s,]+([-\d.eE]+)[\s,]+([-\d.eE]+)', head.group(0))
    if found:
        try:
            x, y, w, h = (float(v) for v in found.groups())
        except ValueError:
            return None
        return (x, y, w, h) if w > 0 and h > 0 else None
    size = [re.search(r'\b%s\s*=\s*["\']\s*([\d.]+)' % a, head.group(0)) for a in ("width", "height")]
    if all(size):
        return (0.0, 0.0, float(size[0].group(1)), float(size[1].group(1)))
    return None


def from_svg_document(text: str) -> list[list[dict]]:
    from fontTools.svgLib import SVGPath

    collect = Collect()
    try:
        SVGPath.fromstring(text.encode("utf-8")).draw(SegmentToPointPen(collect))
    except Exception as exc:
        raise ModelError("The SVG could not be read: %s" % exc) from None
    if not collect.contours:
        raise ModelError("The SVG has no paths FormMark can read.")
    return clean_contours(collect.contours)


def flip_and_place(contours: list[list[dict]], top: float, bottom: float, fit: bool, box=None) -> list[list[dict]]:
    pts = [p for c in contours for p in c]
    y0, y1 = min(p["y"] for p in pts), max(p["y"] for p in pts)
    x0 = min(p["x"] for p in pts)
    if box is None:
        box = (x0, y0, max(p["x"] for p in pts) - x0, y1 - y0)
    if fit:
        k = (top - bottom) / max(1e-9, box[3])
        out = [[{**p, "x": _num(round((p["x"] - box[0]) * k, 3)), "y": _num(round((box[1] + box[3] - p["y"]) * k + bottom, 3))} for p in c] for c in contours]
    else:
        out = [[{**p, "y": _num(round(top - p["y"], 3))} for p in c] for c in contours]
    return [reversed_direction(c) for c in out]


def reversed_direction(points: list[dict]) -> list[dict]:
    collect = Collect()
    from fontTools.pens.reverseContourPen import ReverseContourPen

    pen = PointToSegmentPen(ReverseContourPen(SegmentToPointPen(collect)))
    pen.beginPath()
    for p in points:
        pen.addPoint((p["x"], p["y"]), segmentType=p.get("type"), smooth=bool(p.get("smooth")))
    pen.endPath()
    return collect.contours[0] if collect.contours else points


def from_svg(path: str, top: float | None) -> list[list[dict]]:
    collect = Collect()
    pen = SegmentToPointPen(collect)
    target = pen if top is None else TransformPen(pen, (1, 0, 0, -1, 0, top))
    try:
        parse_path(path, target)
    except Exception as exc:
        raise ModelError("The SVG path could not be read: %s" % exc) from None
    if not collect.contours:
        raise ModelError("The SVG path draws nothing.")
    return clean_contours(collect.contours)
