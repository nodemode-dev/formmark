import copy
import json

from app.cmd.commands.glyph import MASTER, NAME, OUTLINE_MAX, _guides, _have
from app.cmd.registry import CommandError, Param, command
from app.doc import compare, glyphsets, model, stems, variation

PATH = Param("path", "string", "The other font: a .fmark project, a .ufo, .designspace or .glyphs source, or a built .otf, .ttf, .woff or .woff2 file.", True, 4096)
OTHER_MASTER = Param("other_master", "string", "The other font's master to compare with; the one with the same name, else its first, when left out.", False, 63)


@command("font.compare", "Compare Fonts",
         "Compare the open font with another project or a built font file: glyphs only in one of them, glyphs whose outlines, widths, components, anchors or Unicode values differ, and kerning, group and feature differences. A built file is compared as drawn (components drawn through, a small tolerance for TrueType curves).",
         params=(PATH, MASTER, OTHER_MASTER), read_only=True, destructive=False, idempotent=True)
def font_compare(doc, path: str, master: str = "", other_master: str = "") -> dict:
    data = doc.need()
    return compare.compare(data, model.master_index(data, master or None), path, other_master)


@command("font.compare_glyph", "Compare Glyph Outlines",
         "Answer one glyph from the open font and from the other font as SVG path data in font units (y up), with widths and bounds, to draw the two over each other.",
         params=(PATH, NAME, MASTER, OTHER_MASTER), read_only=True, destructive=False, idempotent=True)
def font_compare_glyph(doc, path: str, name: str, master: str = "", other_master: str = "") -> dict:
    data = doc.need()
    return compare.glyph_pair(data, model.master_index(data, master or None), path, name, other_master)


@command("font.glyph_sets", "Glyph Set Lists",
         "List the built-in lists a glyph set can be checked against: Unicode blocks (block:...) and the letters languages need (lang:...), with how many characters each holds.",
         params=(), read_only=True, destructive=False, idempotent=True)
def font_glyph_sets(doc) -> dict:
    return {"sets": glyphsets.listing()}


@command("font.check_glyph_set", "Check Glyph Set",
         "Check the font's glyphs against a list: a built-in set (font.glyph_sets) or your own list of glyph names, characters and U+ values, or a sample text. Answers what is missing from the font and which glyphs the list does not name.",
         params=(Param("set", "string", "A built-in list, like lang:pl or block:latin-1.", False, 40),
                 Param("list", "string", "Your own list: glyph names, single characters and U+ values separated by spaces, commas or new lines.", False, 200000),
                 Param("mode", "string", "auto reads list as names, characters and U+ values; text takes every character of list. auto when left out.", False, 10),
                 MASTER), read_only=True, destructive=False, idempotent=True)
def font_check_glyph_set(doc, set: str = "", list: str = "", mode: str = "auto", master: str = "") -> dict:
    data = doc.need()
    if mode not in ("auto", "text"):
        raise CommandError("mode is auto or text.")
    if bool(set.strip()) == bool(list.strip()):
        raise CommandError("Give a built-in set or your own list, one of the two.")
    if set.strip():
        codes = glyphsets.codes_of(set.strip())
        if codes is None:
            raise CommandError("There is no list %s; font.glyph_sets lists them." % set.strip())
        items = [glyphsets.by_code(c) for c in codes]
    else:
        items = glyphsets.parse(list, mode)
        if not items:
            raise CommandError("The list names nothing.")
    return {"set": set.strip(), **glyphsets.check(data, items, model.master_index(data, master or None))}


@command("font.stems", "Stem Analytics",
         "Measure the vertical and horizontal stems of every glyph in each master: a histogram of widths per master, the dominant stems, and the glyphs whose stems stray from the nearest dominant stem by more than a threshold.",
         params=(Param("master", "string", "One master; every master when left out.", False, 63),
                 Param("threshold", "number", "How far a stem may stray from the nearest dominant stem, in units; 4 percent of that stem (at least 2) when left out.", False),
                 Param("step", "number", "The histogram's bin width in units; the em divided by 250 when left out.", False)),
         read_only=True, destructive=False, idempotent=True)
def font_stems(doc, master: str = "", threshold: float = 0, step: float = 0) -> dict:
    data = doc.need()
    if threshold < 0 or step < 0:
        raise CommandError("threshold and step are positive.")
    which = [model.master_index(data, master)] if master else list(range(len(data["masters"])))
    return stems.analyse(data, doc.revision, which, threshold, step)


@command("glyph.stems", "Glyph Stems",
         "Measure one glyph's vertical and horizontal stems in one master, each with where it was measured, and how far it strays from the master's dominant stems.",
         params=(NAME, MASTER), read_only=True, destructive=False, idempotent=True)
def glyph_stems(doc, name: str, master: str = "") -> dict:
    data = doc.need()
    _have(doc, name)
    i = model.master_index(data, master or None)
    glyphs = data["masters"][i]["glyphs"]
    doms = stems.family_dominant(data, doc.revision, i)
    out = []
    for s in stems.glyph_stems(glyphs[name], glyphs, float(data["masters"][i]["info"].get("unitsPerEm", 1000))):
        near, dev = stems.deviation(s["width"], doms[s["dir"]])
        out.append({**s, "nearest": near, "deviation": dev, "off": near is not None and abs(dev) > stems.auto_threshold(near)})
    return {"name": name, "master": data["masters"][i]["name"], "stems": out, "dominant": {"vertical": doms["v"], "horizontal": doms["h"]}}


def _shape(contours: list) -> list:
    return [[p.get("type") is not None for p in c] for c in contours]


def _box(points: list) -> tuple:
    xs, ys = [p["x"] for p in points], [p["y"] for p in points]
    return max(xs) - min(xs), max(ys) - min(ys)


def _num(v: float, whole: bool):
    r = round(v) if whole else round(v, 3)
    return int(r) if float(r).is_integer() else r


@command("glyph.match_moves", "Match Moves",
         "Set a glyph's outline in one master and move the same points by the same amount in every other master whose outline matches point for point, as one undo step; scaled moves each point by the size of its contour in that master. Masters whose points differ are left as they are and named.",
         params=(NAME, Param("points", "string", "The moved contours as JSON, [[[x, y, type, smooth], ...], ...], with the same points as the master has now.", True, OUTLINE_MAX),
                 MASTER, Param("scaled", "boolean", "true scales each move by the contour's size in the other master; the same move when left out.", False),
                 Param("sidebearings", "boolean", "true keeps each master's left and right sidebearings: the widths follow the outlines.", False),
                 Param("guidelines", "string", "The named master's guidelines as JSON, set in the same undo step; they stay when left out.", False, 20000)),
         destructive=False, idempotent=False)
def glyph_match_moves(doc, name: str, points: str, master: str = "", scaled: bool = False, sidebearings: bool = False, guidelines: str = "") -> dict:
    data = doc.need()
    _have(doc, name)
    i = model.master_index(data, master or None)
    try:
        moved = model.clean_contours(json.loads(points))
    except ValueError:
        raise CommandError("points is not valid JSON contours.") from None
    before = data["masters"][i]["glyphs"][name]["contours"]
    if _shape(moved) != _shape(before):
        raise CommandError("Match Moves needs the same points as before; adding or removing points is not a move.")
    deltas = [[(b["x"] - a["x"], b["y"] - a["y"]) for a, b in zip(ca, cb)] for ca, cb in zip(before, moved)]
    count = sum(1 for c in deltas for d in c if d != (0, 0))
    g = copy.deepcopy(data["masters"][i]["glyphs"][name])
    g["contours"] = moved
    if guidelines:
        g["guidelines"] = _guides(guidelines)
    settle = lambda k, old, new: variation.keep_sidebearings(old, new, data["masters"][k]["glyphs"]) if sidebearings else new
    doc.set(("masters", i, "glyphs", name), settle(i, data["masters"][i]["glyphs"][name], g))
    done, skipped = [], []
    for j, m in enumerate(data["masters"]):
        if j == i:
            continue
        other = m["glyphs"][name]
        if _shape(other["contours"]) != _shape(before):
            skipped.append(m["name"])
            continue
        fresh = copy.deepcopy(other)
        for ci, (src, dst) in enumerate(zip(before, fresh["contours"])):
            sw, sh = _box(src)
            tw, th = _box(dst)
            kx = tw / sw if scaled and sw else 1.0
            ky = th / sh if scaled and sh else 1.0
            for pi, p in enumerate(dst):
                dx, dy = deltas[ci][pi]
                if dx or dy:
                    whole = isinstance(p["x"], int) and isinstance(p["y"], int) and float(dx).is_integer() and float(dy).is_integer()
                    p["x"] = _num(p["x"] + dx * kx, whole)
                    p["y"] = _num(p["y"] + dy * ky, whole)
        if fresh != other:
            doc.set(("masters", j, "glyphs", name), settle(j, other, fresh))
        done.append(m["name"])
    return {"name": name, "master": data["masters"][i]["name"], "points": count, "matched": done, "skipped": skipped, "scaled": scaled}
