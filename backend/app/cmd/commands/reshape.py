import copy

from app.cmd.commands.glyph import MASTER, NAME, _have
from app.cmd.commands.icon import _restroke
from app.cmd.registry import CommandError, Param, command
from app.doc import model, outline, reshape

POINTS_MAX = 60000


def _numbers(text: str, contours: list) -> set:
    try:
        found = {int(w) for w in text.replace(" ", "").split(",") if w}
    except ValueError:
        raise CommandError("contours is a list of numbers like 0,2.") from None
    if any(c < 0 or c >= len(contours) for c in found):
        raise CommandError("The glyph has %d contours, numbered from 0." % len(contours))
    return {(c, i) for c in found for i in range(len(contours[c]))}


def _pairs(text: str, contours: list) -> set:
    out = set()
    for word in text.replace(" ", "").split(","):
        if not word:
            continue
        try:
            c, i = (int(v) for v in word.split(":"))
        except ValueError:
            raise CommandError("points is a list of contour:point pairs like 0:3,1:7.") from None
        if not (0 <= c < len(contours) and 0 <= i < len(contours[c])):
            raise CommandError("There is no point %s; glyph.get lists the points, numbered from 0." % word)
        out.add((c, i))
    return out


def _shape(contours: list) -> list:
    return [[bool(p.get("type")) for p in c] for c in contours]


def _stroke(glyph: dict) -> dict | None:
    return (glyph.get("icon") or {}).get("stroke")


def _lines(glyph: dict) -> list:
    stroke = _stroke(glyph)
    return stroke["source"] if stroke else glyph.get("contours", [])


@command("path.transform", "Transform Contours",
         "Flip (mirror), scale, slant and rotate the chosen contours or points about their own centre, in that order, as one undo step; with none chosen, the whole glyph with its components and anchors. A flipped contour keeps its path direction, so counters stay open; a live stroke icon is changed by its centre lines. The advance width stays as it is; glyph.transform scales it too.",
         params=(NAME, Param("flip", "string", "horizontal mirrors left to right, vertical top to bottom.", False, 10),
                 Param("scale_x", "number", "Horizontal scale in percent, like 90; 100 when left out.", False),
                 Param("scale_y", "number", "Vertical scale in percent; the horizontal scale when left out.", False),
                 Param("slant", "number", "Degrees to lean right (negative leans left); 0 when left out.", False),
                 Param("rotate", "number", "Degrees to rotate counter-clockwise; 0 when left out.", False),
                 Param("contours", "string", "Contour numbers separated by commas, like 0,2.", False, 2000),
                 Param("points", "string", "Points as contour:point pairs separated by commas, like 0:3,1:7; their handles follow them.", False, POINTS_MAX),
                 Param("origin", "string", "centre, bottom, baseline or origin: the point it all happens about, the middle of the chosen points' box, the middle of its bottom edge, its middle on the baseline, or 0, 0; centre when left out.", False, 10),
                 Param("all_masters", "boolean", "true does the same in every master, each about its own centre; masters whose points differ are left alone and named.", False),
                 MASTER),
         destructive=False, idempotent=False)
def transform(doc, name: str, flip: str = "", scale_x: float = 100, scale_y: float | None = None, slant: float = 0, rotate: float = 0,
              contours: str = "", points: str = "", origin: str = "centre", all_masters: bool = False, master: str = "") -> dict:
    data = doc.need()
    _have(doc, name)
    sy = scale_x if scale_y is None else scale_y
    if flip not in reshape.FLIPS:
        raise CommandError("flip is horizontal or vertical.")
    if origin not in reshape.PIVOTS:
        raise CommandError("origin is centre, bottom, baseline or origin.")
    if not (0 < abs(scale_x) <= 10000 and 0 < abs(sy) <= 10000):
        raise CommandError("A scale is a percentage between -10000 and 10000, not 0.")
    if not -85 <= slant <= 85:
        raise CommandError("A slant is between -85 and 85 degrees.")
    if not flip and scale_x == 100 and sy == 100 and not slant and not rotate:
        raise CommandError("Say what to do: flip, scale_x, scale_y, slant or rotate.")
    first = model.master_index(data, master or None)
    base = _lines(data["masters"][first]["glyphs"][name])
    picks = _numbers(contours, base) | _pairs(points, base)
    chosen = bool(contours.strip() or points.strip())
    if chosen and not picks:
        raise CommandError("No contour or point was chosen.")
    done, skipped, count, turned = [], [], 0, 0
    for i in [first] + [k for k in range(len(data["masters"])) if all_masters and k != first]:
        label, glyphs = data["masters"][i]["name"], data["masters"][i]["glyphs"]
        g = glyphs[name]
        own, stroke = _lines(g), _stroke(g)
        if chosen:
            if i != first and _shape(own) != _shape(base):
                skipped.append(label)
                continue
            mine = picks
            box = reshape.box_of([own[c][k] for c, k in sorted(picks)])
        else:
            mine = {(c, k) for c, contour in enumerate(own) for k in range(len(contour))}
            box = reshape.box_of([p for contour in own for p in contour]) if stroke else outline.bounds(g, glyphs)
        if box is None:
            if i == first:
                raise CommandError("%s has no outline in %s, so there is nothing to transform." % (name, label))
            skipped.append(label)
            continue
        m = reshape.matrix(box, flip, scale_x, sy, slant, rotate, origin)
        new = copy.deepcopy(g)
        lines, back = reshape.reshape(own, mine, m)
        if not stroke:
            new["contours"] = lines
        if not chosen:
            new["components"] = reshape.components(g.get("components", []), m)
            new["anchors"] = reshape.anchors(g.get("anchors", []), m)
        doc.set(("masters", i, "glyphs", name), new)
        if stroke:
            _restroke(doc, i, name, {**copy.deepcopy(stroke), "source": lines})
        done.append(label)
        if i == first:
            count, turned = len(mine), back
    return {"name": name, "master": data["masters"][first]["name"], "points": count, "reversed": turned, "masters": done, "skipped": skipped}
