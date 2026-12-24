from app.cmd.commands.draw import CORNER, TOLERANCE, _points, _xy
from app.cmd.commands.glyph import MASTER, NAME, OUTLINE_MAX, _have
from app.cmd.commands.handles import _cubic_only, _put
from app.cmd.commands.reshape import _lines
from app.cmd.registry import CommandError, Param, command
from app.doc import model, redraw


@command("path.redraw", "Redraw Part of an Outline",
         "Draw into a glyph's outline as a pencil does: a stroke that starts and ends on an outline replaces the part it runs along, one that starts at the end of an open contour carries it on, and one between two open ends joins or closes them. The rest of the outline stays exactly as it is. Refused when the stroke touches no outline; path.draw adds a new contour.",
         params=(NAME, Param("points", "string", "The stroke as JSON: [[x, y], ...] in font units, y up, in drawing order.", True, OUTLINE_MAX),
                 Param("reach", "number", "How near the stroke's ends have to be to an outline, in units; 12 when left out.", False), TOLERANCE, CORNER, MASTER),
         destructive=False, idempotent=False)
def path_redraw(doc, name: str, points: str, reach: float = 12.0, tolerance: float = 2.0, corner: float = 60.0, master: str = "") -> dict:
    data = doc.need()
    _have(doc, name)
    i = model.master_index(data, master or None)
    own = _lines(data["masters"][i]["glyphs"][name])
    _cubic_only(own)
    stroke = _xy(_points(points, "points"))
    if len(stroke) < 2:
        raise CommandError("A stroke needs two points.")
    made = redraw.redraw(own, stroke, max(0.5, min(500.0, float(reach))), max(0.05, float(tolerance or 2.0)), max(5.0, min(175.0, float(corner))))
    if made is None:
        raise CommandError("The stroke does not start and end on an outline of %s, or at the end of an open contour." % name)
    did, contour, fresh = made
    _put(doc, i, name, fresh)
    return {"name": name, "master": data["masters"][i]["name"], "did": did, "contour": contour, "points": len(fresh[contour])}
