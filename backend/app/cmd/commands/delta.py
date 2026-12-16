import copy
import re

from app.cmd.registry import CommandError, Param, command
from app.doc import delta, model
from app.doc.model import ModelError


def _contours(text: str) -> list[int] | None:
    if not text.strip():
        return None
    try:
        return sorted({int(w) for w in re.split(r"[\s,]+", text.strip()) if w})
    except ValueError:
        raise CommandError("contours is a list of numbers like 0,2.") from None


@command("glyph.delta_transform", "Delta Transform",
         "Scale, condense or expand, and slant glyphs in every master while keeping their stem weights: each master's result is interpolated or extrapolated between the masters to the weight where the geometric scale brings the measured stems back to their targets (the source's own stems unless stem_v or stem_h say otherwise). For small caps from capitals, superiors and inferiors, and condensed or extended variants. keep both also holds horizontal stems (contrast), which needs a second axis. Every master changes at once; dry_run answers the plan and the stems before and after without changing anything.",
         params=(Param("names", "string", "Glyph names separated by commas or spaces.", True, 4000),
                 Param("scale_x", "number", "Horizontal scale in percent; 100 when left out.", False),
                 Param("scale_y", "number", "Vertical scale in percent; 100 when left out.", False),
                 Param("slant", "number", "Degrees to lean right (negative leans left); 0 when left out. Vertical stems keep their width measured across the slant.", False),
                 Param("keep", "string", "vertical (the default) keeps vertical stems, horizontal keeps horizontal stems, both keeps both and so the contrast.", False, 10),
                 Param("stem_v", "string", "Target vertical stem: units like 80, or a percentage of the source's like 90%; one value, or one per master in master order separated by commas; the source's stems when left out.", False, 400),
                 Param("stem_h", "string", "Target horizontal stem, written as stem_v is.", False, 400),
                 Param("axes", "string", "The axes the transform may move along, separated by commas; the weight axis (and one more for keep both) when left out.", False, 400),
                 Param("suffix", "string", "Write each result into a glyph named with this suffix, like .sc for A.sc, made when missing; the glyph itself changes when left out.", False, 31),
                 Param("into", "string", "For one glyph: the glyph to write the result into, made when missing.", False, 63),
                 Param("contours", "string", "For one glyph changed in place: only these contours, numbered from 0, like 0,2.", False, 2000),
                 Param("origin", "string", "origin scales about 0, 0 and scales the advance width too (the default for whole glyphs); center or bottom scale about the middle or bottom middle of what changes (the default for contours).", False, 10),
                 Param("dry_run", "boolean", "true only answers the plan.", False)),
         destructive=False, idempotent=False)
def delta_transform(doc, names: str, scale_x: float = 100.0, scale_y: float = 100.0, slant: float = 0.0, keep: str = "vertical", stem_v: str = "", stem_h: str = "",
                    axes: str = "", suffix: str = "", into: str = "", contours: str = "", origin: str = "", dry_run: bool = False) -> dict:
    data = doc.need()
    picked = [n for n in re.split(r"[\s,]+", names or "") if n]
    if not picked:
        raise CommandError("names lists the glyphs to transform.")
    for n in picked:
        if n not in data["masters"][0]["glyphs"]:
            raise CommandError("There is no glyph %s." % n)
    if into and len(picked) != 1:
        raise CommandError("into is for one glyph; use suffix for several.")
    if into and suffix:
        raise CommandError("Give into or suffix, not both.")
    chosen = _contours(contours)
    if chosen is not None and (len(picked) != 1 or into or suffix):
        raise CommandError("contours is for one glyph changed in place.")
    axis_names = [a.strip() for a in axes.split(",") if a.strip()] or None
    keep = (keep or "vertical").strip().lower()
    report = []
    writes = []
    try:
        for name in picked:
            target = into or (name + suffix if suffix else name)
            target = model.check_glyph_name(target)
            if chosen is not None:
                count = len(data["masters"][0]["glyphs"][name].get("contours", []))
                bad = [c for c in chosen if c >= count]
                if bad:
                    raise CommandError("%s has %d contours, numbered from 0." % (name, count))
            plan = delta.Plan(data, name, scale_x / 100.0, scale_y / 100.0, slant, keep, axis_names, stem_v, stem_h, chosen, origin)
            rows = [plan.master(i) for i in range(len(data["masters"]))]
            writes.append((name, target, rows))
            report.append({"name": name, "into": target, "masters": [{k: v for k, v in r.items() if k != "glyph"} for r in rows]})
    except ModelError as exc:
        raise CommandError(str(exc)) from None
    made = []
    if not dry_run:
        for name, target, rows in writes:
            exists = target in doc.data["masters"][0]["glyphs"]
            for i, r in enumerate(rows):
                g = copy.deepcopy(r["glyph"])
                if target != name:
                    old = doc.data["masters"][i]["glyphs"].get(target)
                    g["unicodes"] = list(old.get("unicodes", [])) if old else []
                    g.pop("metricsKeys", None)
                    if old is not None:
                        for k in ("note", "mark", "export"):
                            if k in old:
                                g[k] = old[k]
                            else:
                                g.pop(k, None)
                doc.set(("masters", i, "glyphs", target), g)
            if not exists:
                order = list(doc.data["glyphOrder"])
                order.insert(order.index(name) + 1 if name in order else len(order), target)
                doc.set(("glyphOrder",), order)
                made.append(target)
    return {"glyphs": report, "made": made, "dryRun": dry_run, "scale": [scale_x, scale_y], "slant": slant, "keep": keep}
