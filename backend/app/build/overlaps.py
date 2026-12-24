from ufo2ft.filters.removeOverlaps import RemoveOverlapsFilter
from ufo2ft.preProcessor import OTFPreProcessor, TTFPreProcessor

from app.doc import outline, paths
from app.doc.model import ModelError

BASES = {"otf": OTFPreProcessor, "ttf": TTFPreProcessor}


def _straight(contour: list) -> list:
    return [{**p, "type": "line"} if p.get("type") in ("curve", "qcurve") and contour[i - 1].get("type") else p for i, p in enumerate(contour)]


class MergeOverlaps(RemoveOverlapsFilter):
    _args = ("kept",)

    def filter(self, glyph):
        collect = outline.Collect()
        for c in glyph:
            c.drawPoints(collect)
        if not outline.has_quadratic({"contours": collect.contours}):
            return super().filter(glyph)
        contours = [_straight(c) for c in collect.contours]
        try:
            merged = paths.merge_overlaps(contours)
        except ModelError:
            merged = paths.correct_direction(contours)[0]
            self.options.kept.append(glyph.name)
        glyph.clearContours()
        outline.draw_points({"contours": merged}, glyph.getPointPen())
        return True


def pre_processor(fmt: str, kept: list):
    class Merged(BASES[fmt]):
        def process(self):
            self.defaultFilters = [MergeOverlaps(kept) if isinstance(f, RemoveOverlapsFilter) else f for f in self.defaultFilters]
            return super().process()

    return Merged


def note(name: str, kept: list) -> str:
    names = sorted(set(kept))
    more = " and %d more" % (len(names) - 12) if len(names) > 12 else ""
    return "%s keeps the overlaps of %s%s: they could not be merged" % (name, ", ".join(names[:12]), more)
