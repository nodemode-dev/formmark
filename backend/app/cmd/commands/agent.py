import re
import threading
import time

from app.cmd.registry import CommandError, Param, command
from app.doc import model
from app.doc import outline as shapes

MASTER = Param("master", "string", "The master's name; the first master when left out.", False, 63)
NAMES_MAX = 2000
_window = {"glyph": None, "selection": [], "master": None, "view": None, "at": None}
_lock = threading.Lock()


def _names(data: dict, i: int, names: str) -> list:
    glyphs = data["masters"][i]["glyphs"]
    if not names.strip():
        return [n for n in data["glyphOrder"] if n in glyphs][:NAMES_MAX]
    wanted = [n for n in re.split(r"[\s,]+", names) if n]
    missing = [n for n in wanted if n not in glyphs]
    if missing:
        raise CommandError("There is no glyph %s. agent.glyphs with no names lists every glyph." % ", ".join(missing[:10]))
    return wanted[:NAMES_MAX]


def _round(d: str) -> str:
    return re.sub(r"-?\d+\.\d+", lambda m: str(round(float(m.group(0)))), d)


@command("agent.glyphs", "Compact Glyphs",
         "Answer glyphs in a compact form for agents, one line per glyph: name, unicodes, advance width, left and right sidebearings, and with outline true the SVG path in font units (y up) rounded to whole units. Far smaller than glyph.get for reading many glyphs.",
         params=(Param("names", "string", "Glyph names separated by spaces or commas; every glyph, up to 2,000, when left out.", False, 40000),
                 Param("outline", "boolean", "true adds each glyph's SVG path.", False), MASTER),
         read_only=True, destructive=False, idempotent=True)
def agent_glyphs(doc, names: str = "", outline: bool = False, master: str = "") -> dict:
    data = doc.need()
    i = model.master_index(data, master or None)
    glyphs = data["masters"][i]["glyphs"]
    lines = []
    for n in _names(data, i, names):
        g = glyphs[n]
        w = round(float(g.get("width", 0)))
        box = shapes.bounds(g, glyphs)
        sides = "%d %d" % (round(box[0]), round(w - box[2])) if box else "- -"
        codes = ",".join("%04X" % u for u in g.get("unicodes", [])) or "-"
        line = "%s %s %d %s" % (n, codes, w, sides)
        if outline:
            line += " " + (_round(shapes.svg_path(g, glyphs)) or "-")
        lines.append(line)
    return {"format": "name unicodes width left right" + (" path" if outline else ""), "count": len(lines), "glyphs": "\n".join(lines)}


@command("agent.kerning", "Compact Kerning",
         "Answer a master's kerning in a compact form for agents, one pair per line as left right value, with the groups as one line each: group members.",
         params=(MASTER, Param("filter", "string", "Only pairs and groups with this text in a name.", False, 80)),
         read_only=True, destructive=False, idempotent=True)
def agent_kerning(doc, master: str = "", filter: str = "") -> dict:
    data = doc.need()
    i = model.master_index(data, master or None)
    low = filter.lower()
    pairs = ["%s %s %s" % (l, r, round(v)) for l, rs in data["masters"][i].get("kerning", {}).items() for r, v in rs.items() if not low or low in l.lower() or low in r.lower()]
    groups = ["%s %s" % (g, " ".join(m)) for g, m in data["masters"][i].get("groups", {}).items() if g.startswith("public.kern") and (not low or low in g.lower() or any(low in x.lower() for x in m))]
    return {"pairs": "\n".join(pairs), "pairCount": len(pairs), "groups": "\n".join(groups), "groupCount": len(groups)}


@command("agent.metrics", "Compact Metrics",
         "Answer the vertical metrics of every master in one compact object: units per em, ascender, descender, x-height, cap height, italic angle, and the master's location on the axes.",
         read_only=True, destructive=False, idempotent=True)
def agent_metrics(doc) -> dict:
    data = doc.need()
    keys = ("unitsPerEm", "ascender", "descender", "xHeight", "capHeight", "italicAngle")
    return {"kind": data.get("kind"), "masters": [{"name": m.get("name"), "location": m.get("location") or {}, **{k: m["info"].get(k) for k in keys if m["info"].get(k) is not None}} for m in data["masters"]]}


@command("window.report", "Report Window State",
         "The window tells the engine which glyph is open, what is selected, which master shows and which view is up, so agents can read it with agent.window.",
         params=(Param("glyph", "string", "The open glyph.", False, 63), Param("selection", "string", "Selected glyph names separated by spaces.", False, 20000),
                 Param("master", "string", "The master that shows.", False, 63), Param("view", "string", "The view that is up, like glyph, overview, kerning or features.", False, 40)),
         read_only=True, window_only=True, destructive=False, idempotent=True)
def window_report(doc, glyph: str = "", selection: str = "", master: str = "", view: str = "") -> dict:
    with _lock:
        _window.update({"glyph": glyph or None, "selection": [n for n in selection.split() if n][:500], "master": master or None, "view": view or None, "at": time.time()})
    return {"ok": True}


@command("agent.window", "What the Person Sees",
         "Answer what the person has in front of them in the FormMark window: the open glyph, the selected glyphs, the master and the view, and how many seconds ago the window said so. Nothing is known when no window is open.",
         read_only=True, destructive=False, idempotent=True)
def agent_window(doc) -> dict:
    with _lock:
        w = dict(_window)
    if w["at"] is None:
        return {"window": False, "note": "No FormMark window has reported yet; the person may be using only an agent."}
    w["window"] = True
    w["secondsAgo"] = round(time.time() - w.pop("at"), 1)
    return w
