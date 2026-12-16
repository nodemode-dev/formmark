import copy
import re

from app.cmd.commands.component import _align
from app.cmd.commands.glyph import _owner_of
from app.cmd.commands.glyph import add as add_glyph
from app.cmd.registry import CommandError, Param, command
from app.doc import kerning, model, namegen

MAX = 2000


def _names(text: str) -> list:
    return list(dict.fromkeys(n for n in re.split(r"[\s,;]+", text or "") if n))


def _cmap(doc) -> dict:
    out = {}
    for name, g in doc.data["masters"][0]["glyphs"].items():
        for u in g.get("unicodes", []):
            out.setdefault(u, name)
    return out


def _make(doc, p: dict) -> dict:
    data = doc.data
    name = p["name"]
    code = int(p["unicode"], 16) if p.get("unicode") else None
    if code is not None:
        other = _owner_of(doc, code)
        if other:
            p = p | {"unicode": "", "note": ("%s; " % p["note"] if p.get("note") else "") + "U+%04X already belongs to %s" % (code, other)}
            code = None
    add_glyph(doc, name=name, unicodes="%04X" % code if code is not None else "")
    if code is None and data["masters"][0]["glyphs"][name].get("unicodes"):
        for i in range(len(data["masters"])):
            g = copy.deepcopy(data["masters"][i]["glyphs"][name])
            g["unicodes"] = []
            doc.set(("masters", i, "glyphs", name), g)
    kind = p["kind"]
    for i in range(len(data["masters"])):
        mg = data["masters"][i]["glyphs"]
        g = copy.deepcopy(mg[name])
        if kind == "composite":
            g["components"] = [{"base": b, "transform": [1, 0, 0, 1, 0, 0]} for b in p["parts"]]
            g["width"] = mg[p["parts"][0]].get("width", 0)
            _align(mg, data["masters"][i]["info"], g)
        elif kind == "ligature":
            order = list(reversed(p["parts"])) if kerning.direction_of(p["parts"][0], mg) == "rtl" else p["parts"]
            x, comps = 0, []
            for b in order:
                comps.append({"base": b, "transform": [1, 0, 0, 1, x, 0]})
                x += mg[b].get("width", 0)
            g["components"], g["width"] = comps, x
        elif kind == "copy":
            src = mg[p["from"]]
            for key in ("contours", "components", "anchors", "guidelines", "width"):
                g[key] = copy.deepcopy(src.get(key, [] if key != "width" else 0))
            if src.get("metricsKeys"):
                g["metricsKeys"] = copy.deepcopy(src["metricsKeys"])
        else:
            continue
        doc.set(("masters", i, "glyphs", name), g)
    return p


@command("font.generate_glyphs", "Generate Glyphs from Names",
         "Make glyphs from their names, with the right Unicode values: accented letters like aacute or uni0108 as components of base and marks placed by anchors (dotless i and j under marks above, .case marks on capitals, spacing accents when a combining mark is missing), ligatures like f_f_i or lam_alef-ar as their parts side by side, small caps like a.sc as an editable copy of the capital, and alternates like A.alt or one.tf as an editable copy of the base. Names already in the font are skipped; dry_run answers the plan without changing anything.",
         params=(Param("names", "string", "Glyph names separated by spaces, commas or new lines.", True, 200000),
                 Param("dry_run", "boolean", "true answers what would be made, changing nothing.", False)),
         destructive=False, idempotent=False)
def generate(doc, names: str, dry_run: bool = False) -> dict:
    data = doc.need()
    if data["kind"] != "font":
        raise CommandError("Glyphs are generated from names in a font project.")
    wanted = _names(names)
    if not wanted:
        raise CommandError("Give at least one glyph name.")
    if len(wanted) > MAX:
        raise CommandError("At most %d names at once." % MAX)
    have = set(data["masters"][0]["glyphs"])
    skipped, bad, pending = [], [], []
    for n in wanted:
        try:
            model.check_glyph_name(n)
        except Exception as exc:
            bad.append({"name": n, "note": str(exc)})
            continue
        (skipped if n in have else pending).append(n)
    cmap = _cmap(doc)
    made: list = []
    force = False
    while pending:
        progress = False
        for name in list(pending):
            p = namegen.plan(name, cmap, have)
            if p.get("waits") and not force and any(w != name for w in pending):
                continue
            p.pop("waits", None)
            if not dry_run:
                p = _make(doc, p)
            elif p.get("unicode") and int(p["unicode"], 16) in cmap:
                p = p | {"unicode": "", "note": "U+%s already belongs to %s" % (p["unicode"], cmap[int(p["unicode"], 16)])}
            made.append(p)
            have.add(name)
            if p.get("unicode"):
                cmap.setdefault(int(p["unicode"], 16), name)
            pending.remove(name)
            progress = True
        if not progress:
            force = True
    counts: dict = {}
    for p in made:
        counts[p["kind"]] = counts.get(p["kind"], 0) + 1
    return {"made": made, "counts": counts, "skipped": skipped, "invalid": bad, "dryRun": bool(dry_run)}
