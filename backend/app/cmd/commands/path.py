import copy
import json

from app.cmd.registry import CommandError, Param, command
from app.doc import model, outline, paths

NAME = Param("name", "string", "The glyph's name.", True, 63)
MASTER = Param("master", "string", "The master's name; the first master when left out.", False, 63)
CONTOURS = Param("contours", "string", "Contour indexes separated by commas, like 0,2; every contour when left out.", False, 2000)
POINTS = Param("points", "string", "Points as contour:point pairs separated by commas, like 0:3,1:7; every eligible point when left out.", False, 4000)


def _indexes(text: str, count: int) -> list[int]:
    if not text.strip():
        return list(range(count))
    try:
        out = sorted({int(w) for w in text.replace(" ", "").split(",") if w})
    except ValueError:
        raise CommandError("contours is a list of numbers like 0,2.") from None
    if any(i < 0 or i >= count for i in out):
        raise CommandError("The glyph has %d contours, numbered from 0." % count)
    return out


def _picks(text: str):
    if not text.strip():
        return None
    try:
        return {tuple(int(v) for v in w.split(":")) for w in text.replace(" ", "").split(",") if w}
    except ValueError:
        raise CommandError("points is a list of contour:point pairs like 0:3,1:7.") from None


def _split(contours, chosen):
    picked = [contours[i] for i in chosen]
    rest = [c for i, c in enumerate(contours) if i not in chosen]
    return picked, rest


def _ops():
    def overlap(cs, p):
        chosen = _indexes(p.get("contours", ""), len(cs))
        picked, rest = _split(cs, chosen)
        return rest + paths.remove_overlap(picked)

    def boolean(cs, p):
        op = str(p.get("op", "")).lower()
        chosen = _indexes(p.get("contours", ""), len(cs))
        if len(chosen) == len(cs) and op != "union":
            raise CommandError("Select the contours to %s with; the others are what they act on." % op)
        picked, rest = _split(cs, chosen)
        if not rest:
            return paths.remove_overlap(picked)
        return [c for c in rest if c[0].get("type") == "move"] + paths.boolean(rest, picked, op)

    def direction(cs, p):
        return paths.correct_direction(cs)[0]

    def extremes(cs, p):
        chosen = set(_indexes(p.get("contours", ""), len(cs)))
        done = paths.add_extremes([c for i, c in enumerate(cs) if i in chosen])[0]
        it = iter(done)
        return [next(it) if i in chosen else c for i, c in enumerate(cs)]

    def redundant(cs, p):
        return paths.remove_redundant(cs, float(p.get("tolerance", 0.5)))[0]

    def simplify(cs, p):
        chosen = set(_indexes(p.get("contours", ""), len(cs)))
        done = paths.simplify([c for i, c in enumerate(cs) if i in chosen], float(p.get("tolerance", 2)))[0]
        it = iter(done)
        return [next(it) if i in chosen else c for i, c in enumerate(cs)]

    def offset(cs, p):
        chosen = _indexes(p.get("contours", ""), len(cs))
        picked, rest = _split(cs, chosen)
        return rest + paths.offset(picked, float(p.get("distance", 10)), str(p.get("join", "round")))

    def stroke(cs, p):
        chosen = _indexes(p.get("contours", ""), len(cs))
        picked, rest = _split(cs, chosen)
        dash = [float(v) for v in str(p.get("dash", "")).replace(",", " ").split()] or None
        made = paths.stroke(picked, float(p.get("width", 20)), str(p.get("cap", "butt")), str(p.get("join", "miter")), float(p.get("miter", 4)), dash)
        return (cs if p.get("keep_original") else rest) + made

    def corners(cs, p):
        return paths.round_corners(cs, float(p.get("radius", 20)), _picks(p.get("points", "")), bool(p.get("smooth")))[0]

    def trap(cs, p):
        picks = _picks(p.get("points", ""))
        if not picks:
            raise CommandError("Choose the corners for ink traps with points, like 0:3.")
        return paths.ink_trap(cs, picks, float(p.get("depth", 30)), float(p.get("width", 20)))[0]

    def slant(cs, p):
        return paths.transform(cs, paths.slant_matrix(float(p.get("angle", 10)), bool(p.get("correct"))))

    def knife(cs, p):
        try:
            a, b = (float(p["x1"]), float(p["y1"])), (float(p["x2"]), float(p["y2"]))
        except (KeyError, TypeError, ValueError):
            raise CommandError("The knife needs x1, y1, x2 and y2.") from None
        out, cuts = paths.knife(cs, a, b)
        if not cuts:
            raise CommandError("The knife did not cross the outline.")
        return out

    def corner(cs, p):
        return paths.corner(cs, p.get("_shape") or [], _picks(p.get("points", "")), str(p.get("mode", "add")), float(p.get("scale", 1)))[0]

    return {"knife": knife, "corner": corner,"remove_overlap": overlap, "boolean": boolean, "correct_direction": direction, "add_extremes": extremes,
            "remove_redundant": redundant, "simplify": simplify, "offset": offset, "stroke": stroke, "round_corners": corners,
            "ink_trap": trap, "slant": slant}


OPS = _ops()


def compute(doc, name: str, master: str, op: str, params: dict):
    data = doc.need()
    if name not in data["masters"][0]["glyphs"]:
        raise CommandError("There is no glyph %s." % name)
    if op not in OPS:
        raise CommandError("There is no path operation %s; they are %s." % (op, ", ".join(OPS)))
    i = model.master_index(data, master or None)
    g = data["masters"][i]["glyphs"][name]
    if op == "corner":
        shape = data["masters"][i]["glyphs"].get(str(params.get("corner", "")))
        if shape is None:
            raise CommandError("There is no corner glyph %s." % params.get("corner", ""))
        params = {**params, "_shape": copy.deepcopy(shape.get("contours", []))}
    contours = OPS[op](copy.deepcopy(g.get("contours", [])), params)
    return i, g, model.clean_contours(contours) if contours else []


def apply(doc, name: str, master: str, op: str, params: dict) -> dict:
    i, g, contours = compute(doc, name, master, op, params)
    fresh = copy.deepcopy(g)
    fresh["contours"] = contours
    doc.set(("masters", i, "glyphs", name), fresh)
    return {"name": name, "master": doc.data["masters"][i]["name"], "contours": len(contours), "points": sum(len(c) for c in contours)}


@command("path.remove_overlap", "Remove Overlap", "Merge the overlapping parts of a glyph's contours (or the given ones) into clean outlines, keeping curves.",
         params=(NAME, CONTOURS, MASTER), destructive=False, idempotent=True)
def remove_overlap(doc, name: str, contours: str = "", master: str = "") -> dict:
    return apply(doc, name, master, "remove_overlap", {"contours": contours})


@command("path.boolean", "Combine Contours",
         "Combine contours: op union joins the given contours with the rest; subtract cuts the given contours out of the rest; intersect keeps where they overlap; exclude keeps where only one of them is.",
         params=(NAME, Param("op", "string", "union, subtract, intersect or exclude.", True, 10), CONTOURS, MASTER), destructive=False, idempotent=False)
def boolean(doc, name: str, op: str, contours: str = "", master: str = "") -> dict:
    return apply(doc, name, master, "boolean", {"op": op, "contours": contours})


@command("path.correct_direction", "Correct Path Direction", "Turn outer contours counter-clockwise and counters clockwise, without moving a point.",
         params=(NAME, MASTER), destructive=False, idempotent=True)
def correct_direction(doc, name: str, master: str = "") -> dict:
    return apply(doc, name, master, "correct_direction", {})


@command("path.add_extremes", "Add Extremes", "Add points at the horizontal and vertical extremes of curves, as font hinting and many tools expect.",
         params=(NAME, CONTOURS, MASTER), destructive=False, idempotent=True)
def add_extremes(doc, name: str, contours: str = "", master: str = "") -> dict:
    return apply(doc, name, master, "add_extremes", {"contours": contours})


@command("path.remove_redundant", "Remove Redundant Points", "Remove points that sit on a straight line between their neighbours or on top of the point before.",
         params=(NAME, Param("tolerance", "number", "How far off the line a point may be and still go, in units; 0.5 when left out.", False), MASTER),
         destructive=False, idempotent=True)
def remove_redundant(doc, name: str, tolerance: float = 0.5, master: str = "") -> dict:
    return apply(doc, name, master, "remove_redundant", {"tolerance": tolerance})


@command("path.simplify", "Simplify", "Merge neighbouring curves across smooth points where one curve stays within the tolerance of both.",
         params=(NAME, Param("tolerance", "number", "The largest change allowed, in units; 2 when left out.", False), CONTOURS, MASTER),
         destructive=False, idempotent=False)
def simplify(doc, name: str, tolerance: float = 2.0, contours: str = "", master: str = "") -> dict:
    return apply(doc, name, master, "simplify", {"tolerance": tolerance, "contours": contours})


@command("path.offset", "Offset Outline", "Grow contours outward (a positive distance) or shrink them inward (negative), with round, miter or bevel joins.",
         params=(NAME, Param("distance", "number", "Units outward, or inward when negative.", True), Param("join", "string", "round, miter or bevel; round when left out.", False, 6),
                 CONTOURS, MASTER), destructive=False, idempotent=False)
def offset(doc, name: str, distance: float, join: str = "round", contours: str = "", master: str = "") -> dict:
    return apply(doc, name, master, "offset", {"distance": distance, "join": join, "contours": contours})


@command("path.stroke", "Outline Stroke", "Turn contours (open ones too) into the outline of a stroke of the given width, with caps, joins, a miter limit and dashes.",
         params=(NAME, Param("width", "number", "The stroke's width in units.", True), Param("cap", "string", "butt, round or square.", False, 6),
                 Param("join", "string", "miter, round or bevel.", False, 6), Param("miter", "number", "Miter limit; 4 when left out.", False),
                 Param("dash", "string", "Dash and gap lengths, like 40 20; solid when left out.", False, 200),
                 Param("keep_original", "boolean", "true keeps the contours that were stroked.", False), CONTOURS, MASTER),
         destructive=False, idempotent=False)
def stroke(doc, name: str, width: float, cap: str = "butt", join: str = "miter", miter: float = 4.0, dash: str = "", keep_original: bool = False,
           contours: str = "", master: str = "") -> dict:
    return apply(doc, name, master, "stroke", {"width": width, "cap": cap, "join": join, "miter": miter, "dash": dash, "keep_original": keep_original, "contours": contours})


@command("path.round_corners", "Round Corners", "Round corners between straight lines with circular fillets, or smooth ones with longer handles.",
         params=(NAME, Param("radius", "number", "The fillet's radius in units.", True), POINTS, Param("smooth", "boolean", "true for a softer, curvature-continuous fillet.", False), MASTER),
         destructive=False, idempotent=False)
def round_corners(doc, name: str, radius: float, points: str = "", smooth: bool = False, master: str = "") -> dict:
    return apply(doc, name, master, "round_corners", {"radius": radius, "points": points, "smooth": smooth})


@command("path.ink_trap", "Ink Trap", "Cut a notch into the given corners, so ink spreading at small sizes does not fill them.",
         params=(NAME, Param("points", "string", "The corners, as contour:point pairs like 0:3.", True, 4000),
                 Param("depth", "number", "How deep the notch goes, in units; 30 when left out.", False),
                 Param("width", "number", "How far back along each side it starts, in units; 20 when left out.", False), MASTER),
         destructive=False, idempotent=False)
def ink_trap(doc, name: str, points: str, depth: float = 30, width: float = 20, master: str = "") -> dict:
    return apply(doc, name, master, "ink_trap", {"points": points, "depth": depth, "width": width})


@command("path.slant", "Slant", "Lean a glyph about the baseline by an angle, for an oblique; correct keeps horizontals and stems closer to upright weight.",
         params=(NAME, Param("angle", "number", "Degrees to lean right (negative leans left).", True), Param("correct", "boolean", "true adds the rotation correction.", False), MASTER),
         destructive=False, idempotent=False)
def slant(doc, name: str, angle: float, correct: bool = False, master: str = "") -> dict:
    return apply(doc, name, master, "slant", {"angle": angle, "correct": correct})


@command("path.knife", "Knife", "Cut the filled outline along a straight line from x1, y1 to x2, y2; both ends lie outside the fill, and the pieces share the cut exactly.",
         params=(NAME, Param("x1", "number", "Where the cut starts, units from the left.", True), Param("y1", "number", "Where it starts, units above the baseline.", True),
                 Param("x2", "number", "Where the cut ends, from the left.", True), Param("y2", "number", "Where it ends, above the baseline.", True), MASTER),
         destructive=False, idempotent=False)
def knife(doc, name: str, x1: float, y1: float, x2: float, y2: float, master: str = "") -> dict:
    return apply(doc, name, master, "knife", {"x1": x1, "y1": y1, "x2": x2, "y2": y2})


@command("path.apply_corner", "Apply Corner Component",
         "Place a corner glyph's shape at chosen corners, its origin on the corner and its x axis along the outgoing segment, then add it to the outline or cut it away: for flared, notched or rounded corners drawn once and reused. Name corner glyphs like _corner.flare.",
         params=(NAME, Param("corner", "string", "The glyph holding the corner shape.", True, 63), POINTS,
                 Param("mode", "string", "add joins the shape to the outline; cut removes it. add when left out.", False, 4),
                 Param("scale", "number", "Size of the shape, 1 as drawn.", False), MASTER),
         destructive=False, idempotent=False)
def apply_corner(doc, name: str, corner: str, points: str = "", mode: str = "add", scale: float = 1.0, master: str = "") -> dict:
    return apply(doc, name, master, "corner", {"corner": corner, "points": points, "mode": mode, "scale": scale})


@command("path.preview", "Preview Path Operation",
         "Answer what a path operation would make, as SVG path data in font units (y up) with its contour and point counts, without changing anything. params is the operation's parameters as JSON.",
         params=(NAME, Param("op", "string", "remove_overlap, boolean, correct_direction, add_extremes, remove_redundant, simplify, offset, stroke, round_corners, ink_trap or slant.", True, 40),
                 Param("params", "string", "The operation's parameters as a JSON object.", False, 8000), MASTER),
         read_only=True, destructive=False, idempotent=True)
def preview(doc, name: str, op: str, params: str = "", master: str = "") -> dict:
    try:
        given = json.loads(params) if params.strip() else {}
    except ValueError:
        raise CommandError("params is not valid JSON.") from None
    if not isinstance(given, dict):
        raise CommandError("params is a JSON object.")
    _, _, contours = compute(doc, name, master, op, given)
    return {"svgPath": outline.svg_path({"contours": contours, "components": []}, {}), "contours": len(contours), "points": sum(len(c) for c in contours), "outline": contours}
