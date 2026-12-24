import copy
import re

from app.cmd.commands.glyph import MASTER, NAME, _have
from app.cmd.commands.icon import _restroke
from app.cmd.commands.reshape import _lines, _stroke
from app.cmd.registry import CommandError, Param, command
from app.doc import audit, model

CHECKS = Param("checks", "string", "Only these checks, separated by commas: %s; every check when left out." % ", ".join(audit.CHECKS), False, 400)
NAMES = Param("names", "string", "Only these glyphs, separated by spaces or commas; every glyph when left out.", False, 40000)
LISTED = 2000


def _checks(text: str) -> set:
    found = {w for w in re.split(r"[\s,]+", text or "") if w}
    wrong = sorted(found - set(audit.CHECKS))
    if wrong:
        raise CommandError("There is no check %s; they are %s." % (", ".join(wrong), ", ".join(audit.CHECKS)))
    return found


def _drawn(glyph: dict) -> dict:
    return {**glyph, "contours": _lines(glyph)}


def _kind(data: dict, glyph: dict) -> str:
    return "stroke" if _stroke(glyph) else data["kind"]


def _find(data: dict, i: int, name: str, checks: set, side: int) -> list:
    m = data["masters"][i]
    g = m["glyphs"][name]
    out = audit.find(_drawn(g), m["info"], _kind(data, g), checks or None, side)
    return [x for x in out if x["check"] not in ("open", "direction")] if _stroke(g) else out


@command("audit.glyph", "Check Outline",
         "Look for drawing problems in a glyph's outline in one master: missing extreme points, curves that bend both ways, handles that are too long, uneven, of no length or almost straight, almost smooth points, almost straight lines, flat edges just off a metric line, doubled or needless points, wrong contour directions and coordinates between units. Each one says where it is and whether audit.fix can repair it.",
         params=(NAME, CHECKS, MASTER), read_only=True, destructive=False, idempotent=True)
def audit_glyph(doc, name: str, checks: str = "", master: str = "") -> dict:
    data = doc.need()
    _have(doc, name)
    i = model.master_index(data, master or None)
    found = _find(data, i, name, _checks(checks), audit.way(data["masters"][i]["glyphs"]))
    return {"name": name, "master": data["masters"][i]["name"], "count": len(found), "issues": found,
            "titles": {x["check"]: audit.CHECKS[x["check"]][0] for x in found}}


@command("audit.font", "Outline Audit",
         "Run the outline check over the whole font in one master, and answer how many problems of each kind there are and which glyphs have them. Coordinates between units are counted only when checks asks for fraction.",
         params=(NAMES, CHECKS, MASTER), read_only=True, destructive=False, idempotent=True)
def audit_font(doc, names: str = "", checks: str = "", master: str = "") -> dict:
    data = doc.need()
    i = model.master_index(data, master or None)
    wanted = _checks(checks)
    targets = [_have(doc, n) for n in re.split(r"[\s,]+", names) if n] or data["glyphOrder"]
    count: dict = {}
    glyphs, total, side = [], 0, audit.way(data["masters"][i]["glyphs"])
    for n in targets:
        found = [x for x in _find(data, i, n, wanted, side) if wanted or x["check"] not in audit.QUIET]
        if not found:
            continue
        total += len(found)
        for x in found:
            count[x["check"]] = count.get(x["check"], 0) + 1
        glyphs.append({"name": n, "count": len(found), "fixable": sum(1 for x in found if x["fix"]), "checks": sorted({x["check"] for x in found}, key=list(audit.CHECKS).index)})
    return {"master": data["masters"][i]["name"], "glyphs": len(targets), "clean": len(targets) - len(glyphs), "count": total,
            "checks": [{"check": k, "title": v[0], "summary": v[1], "count": count[k], "fix": v[2]} for k, v in audit.CHECKS.items() if k in count],
            "report": glyphs[:LISTED]}


@command("audit.fix", "Fix Outline",
         "Repair what the outline check found, in one glyph or many, as one undo step. A repair that adds or removes a point is made in every master whose points match, so the masters still interpolate. Without checks, coordinates between units are left as they are.",
         params=(NAMES, CHECKS, Param("point", "string", "Only the problem at this point, as contour:point like 0:3, in one glyph.", False, 20), MASTER),
         destructive=False, idempotent=False)
def audit_fix(doc, names: str = "", checks: str = "", point: str = "", master: str = "") -> dict:
    data = doc.need()
    i = model.master_index(data, master or None)
    wanted = _checks(checks)
    targets = [_have(doc, n) for n in re.split(r"[\s,]+", names) if n] or data["glyphOrder"]
    at = None
    if point:
        try:
            at = tuple(int(v) for v in point.split(":"))
        except ValueError:
            at = ()
        if len(at) != 2 or len(targets) != 1:
            raise CommandError("point is contour:point, like 0:3, in one glyph.")
    infos = [m["info"] for m in data["masters"]]
    done, count, side = [], 0, audit.way(data["masters"][i]["glyphs"])
    for n in targets:
        many = [m["glyphs"][n] for m in data["masters"]]
        if any(p.get("type") == "qcurve" for c in _lines(many[i]) for p in c):
            continue
        live = [_stroke(g) for g in many]
        only = wanted or ({k for k in audit.CHECKS if k not in ("open", "direction", *audit.QUIET)} if live[i] else None)
        changed, repairs = audit.fix([_drawn(g) for g in many], i, infos, _kind(data, many[i]), only, at, side)
        for m, g in changed.items():
            if live[m]:
                _restroke(doc, m, n, {**copy.deepcopy(live[m]), "source": g["contours"]})
            else:
                doc.set(("masters", m, "glyphs", n), g)
        if repairs:
            count += len(repairs)
            done.append({"name": n, "repairs": repairs[:200], "masters": [data["masters"][m]["name"] for m in sorted(changed)]})
    return {"master": data["masters"][i]["name"], "repaired": count, "glyphs": done[:LISTED]}
