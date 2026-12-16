import copy
import json

from app.cmd.commands.glyph import MASTER, NAME, _have
from app.cmd.registry import CommandError, Param, command
from app.doc import model, outline, paths, skins
from app.doc.model import ModelError

SKIN = Param("skin", "string", "The skin's name, as skin.list gives it.", True, 40)
CONTOURS = Param("contours", "string", "Contour numbers counting from 0, separated by commas; every open contour when left out.", False, 2000)


def _defs(doc) -> list:
    return copy.deepcopy(doc.need().get("skins") or [])


def _need_skin(doc, name: str) -> dict:
    found = skins.find(doc.need(), name)
    if found is None:
        raise CommandError("There is no skin %s; skin.list gives the font's skins." % name)
    return found


def _values(width, angle, contrast) -> dict:
    given = {k: v for k, v in (("width", width), ("angle", angle), ("contrast", contrast)) if v is not None}
    try:
        return skins.clean_values(given)
    except ModelError as exc:
        raise CommandError(str(exc)) from None


def _pick(g: dict, contours: str, open_only: bool = True) -> list:
    cs = g.get("contours", [])
    if contours.strip():
        try:
            picked = sorted({int(x) for x in contours.replace(" ", "").split(",") if x})
        except ValueError:
            raise CommandError("contours is contour numbers separated by commas, like 0,2.") from None
        bad = [i for i in picked if not 0 <= i < len(cs)]
        if bad:
            raise CommandError("The glyph has %d contours; there is no contour %d." % (len(cs), bad[0]))
        return picked
    return [i for i, c in enumerate(cs) if c and (c[0].get("type") == "move" or not open_only)]


def _uses(data: dict, name: str) -> list:
    out = []
    for n in data["glyphOrder"]:
        if any(s["skin"] == name for m in data["masters"] for s in m["glyphs"][n].get("skins") or []):
            out.append(n)
    return out


@command("skin.list", "Skins", "List the font's skins: reusable stroke styles for skeleton paths, with nib width, angle, contrast, caps, joins, width profile, the values each master changes, and the glyphs that use each.",
         params=(), read_only=True, destructive=False, idempotent=True)
def skin_list(doc) -> dict:
    data = doc.need()
    return {"skins": [dict(copy.deepcopy(s), glyphs=_uses(data, s["name"])) for s in data.get("skins") or []], "caps": list(skins.CAPS), "joins": list(skins.JOINS)}


@command("skin.add", "Add Skin",
         "Add a skin to the font: a reusable stroke style that expands open skeleton paths into filled outlines live, with an elliptical nib (width, angle, contrast; contrast 0 is a round brush), caps, joins and a width profile along the path. Copies another skin when from is given.",
         params=(Param("name", "string", "The new skin's name, like Pen or Brush.", True, 40), Param("width", "number", "Nib width in units; 80 when left out.", False),
                 Param("angle", "number", "Nib angle in degrees; 30 when left out.", False), Param("contrast", "number", "0 for an even stroke up to 0.95 for a flat broad nib; 0 when left out.", False),
                 Param("cap", "string", "round, butt or square; round when left out.", False, 6), Param("join", "string", "round, miter or bevel; round when left out.", False, 6),
                 Param("profile", "string", "Width along the path as position:factor pairs from 0 to 1, like 0:0.3, 0.5:1, 1:0.3; even when left out.", False, 2000),
                 Param("source", "string", "Copy this skin's settings.", False, 40)), destructive=False, idempotent=False)
def skin_add(doc, name: str, width: float | None = None, angle: float | None = None, contrast: float | None = None, cap: str = "", join: str = "", profile: str = "", source: str = "") -> dict:
    data = doc.need()
    name = name.strip()
    if not skins.NAME.match(name):
        raise CommandError("A skin's name is 1 to 40 letters, digits, spaces, periods, hyphens or underscores.")
    if skins.find(data, name):
        raise CommandError("There is already a skin %s." % name)
    if len(data.get("skins") or []) >= skins.SKINS_MAX:
        raise CommandError("A font has at most %d skins." % skins.SKINS_MAX)
    new = dict(copy.deepcopy(_need_skin(doc, source)), name=name) if source else skins.default_skin(name)
    new.update(_values(width, angle, contrast))
    if cap:
        if cap not in skins.CAPS:
            raise CommandError("Caps are round, butt or square.")
        new["cap"] = cap
    if join:
        if join not in skins.JOINS:
            raise CommandError("Joins are round, miter or bevel.")
        new["join"] = join
    if profile.strip():
        try:
            new["profile"] = skins.clean_profile(profile)
        except ModelError as exc:
            raise CommandError(str(exc)) from None
    doc.set(("skins",), _defs(doc) + [new])
    return {"skin": new}


@command("skin.set", "Change Skin",
         "Change a skin; every glyph that uses it is redrawn. Width, angle and contrast given with master apply to that master only, so a skin can be heavier in a bold master; without master they are the values every other master uses. Caps, joins and the width profile are shared by every master.",
         params=(SKIN, Param("new_name", "string", "A new name; glyphs that use it follow.", False, 40), Param("width", "number", "Nib width in units.", False),
                 Param("angle", "number", "Nib angle in degrees.", False), Param("contrast", "number", "0 to 0.95.", False),
                 Param("cap", "string", "round, butt or square.", False, 6), Param("join", "string", "round, miter or bevel.", False, 6),
                 Param("profile", "string", "Width along the path as position:factor pairs, like 0:0.3, 0.5:1, 1:0.3; even for an even width.", False, 2000),
                 Param("clear_master", "boolean", "true drops the given master's own values so it uses the shared ones.", False), MASTER),
         destructive=False, idempotent=True)
def skin_set(doc, skin: str, new_name: str = "", width: float | None = None, angle: float | None = None, contrast: float | None = None, cap: str = "",
             join: str = "", profile: str = "", clear_master: bool = False, master: str = "") -> dict:
    data = doc.need()
    _need_skin(doc, skin)
    defs = _defs(doc)
    s = next(x for x in defs if x["name"] == skin)
    values = _values(width, angle, contrast)
    if master:
        mname = data["masters"][model.master_index(data, master)]["name"]
        own = dict((s.get("masters") or {}).get(mname) or {})
        if clear_master:
            own = {}
        own.update(values)
        s.setdefault("masters", {})
        if own:
            s["masters"][mname] = own
        else:
            s["masters"].pop(mname, None)
    else:
        s.update(values)
    if cap:
        if cap not in skins.CAPS:
            raise CommandError("Caps are round, butt or square.")
        s["cap"] = cap
    if join:
        if join not in skins.JOINS:
            raise CommandError("Joins are round, miter or bevel.")
        s["join"] = join
    if profile.strip():
        try:
            s["profile"] = [[0, 1], [1, 1]] if profile.strip() == "even" else skins.clean_profile(profile)
        except ModelError as exc:
            raise CommandError(str(exc)) from None
    renamed = new_name.strip()
    if renamed and renamed != skin:
        if not skins.NAME.match(renamed) or skins.find(data, renamed):
            raise CommandError("%s is not free as a skin name." % renamed)
        s["name"] = renamed
        for i, m in enumerate(data["masters"]):
            for n, g in m["glyphs"].items():
                if any(x["skin"] == skin for x in g.get("skins") or []):
                    gg = copy.deepcopy(g)
                    gg["skins"] = [dict(x, skin=renamed) if x["skin"] == skin else x for x in gg["skins"]]
                    doc.set(("masters", i, "glyphs", n), gg)
    doc.set(("skins",), defs)
    return {"skin": s, "glyphs": _uses(doc.data, s["name"])}


@command("skin.remove", "Remove Skin", "Remove a skin from the font; the glyphs that used it keep their skeleton paths, open and unskinned.",
         params=(SKIN,), destructive=True, idempotent=False)
def skin_remove(doc, skin: str) -> dict:
    data = doc.need()
    _need_skin(doc, skin)
    users = _uses(data, skin)
    for i, m in enumerate(data["masters"]):
        for n in users:
            gg = copy.deepcopy(m["glyphs"][n])
            gg["skins"] = [x for x in gg.get("skins") or [] if x["skin"] != skin]
            doc.set(("masters", i, "glyphs", n), gg)
    doc.set(("skins",), [s for s in _defs(doc) if s["name"] != skin])
    return {"removed": skin, "glyphs": users}


@command("skin.apply", "Apply Skin",
         "Give contours of a glyph a skin, in every master: each skeleton path is drawn as the skin's filled outline, live, and stays editable as a path. Every open contour when contours is left out.",
         params=(NAME, SKIN, CONTOURS), destructive=False, idempotent=True)
def skin_apply(doc, name: str, skin: str, contours: str = "") -> dict:
    data = doc.need()
    _have(doc, name)
    _need_skin(doc, skin)
    picked = _pick(data["masters"][0]["glyphs"][name], contours)
    if not picked:
        raise CommandError("%s has no open contours to skin; draw a skeleton path with the pen, or give contours." % name)
    for i, m in enumerate(data["masters"]):
        gg = copy.deepcopy(m["glyphs"][name])
        count = len(gg.get("contours", []))
        keep = [x for x in gg.get("skins") or [] if x["contour"] not in picked]
        gg["skins"] = sorted(keep + [{"contour": c, "skin": skin} for c in picked if c < count], key=lambda x: x["contour"])
        doc.set(("masters", i, "glyphs", name), gg)
    return {"name": name, "skin": skin, "contours": picked}


@command("skin.clear", "Remove Skin from Contours", "Stop contours of a glyph using a skin, in every master; they stay as plain paths. Every skinned contour when contours is left out.",
         params=(NAME, CONTOURS), destructive=False, idempotent=True)
def skin_clear(doc, name: str, contours: str = "") -> dict:
    data = doc.need()
    _have(doc, name)
    picked = set(_pick(data["masters"][0]["glyphs"][name], contours, open_only=False)) if contours.strip() else None
    for i, m in enumerate(data["masters"]):
        gg = copy.deepcopy(m["glyphs"][name])
        gg["skins"] = [x for x in gg.get("skins") or [] if picked is not None and x["contour"] not in picked]
        if not gg["skins"]:
            gg.pop("skins")
        doc.set(("masters", i, "glyphs", name), gg)
    return {"name": name, "skins": doc.data["masters"][0]["glyphs"][name].get("skins") or []}


@command("skin.expand", "Expand Skin",
         "Turn skinned skeleton paths of a glyph into their plain filled outlines, so they can be edited point by point; the skeletons and their skins are gone. In every master unless master is given; remove_overlap merges the pieces, which may make masters incompatible.",
         params=(NAME, CONTOURS, Param("remove_overlap", "boolean", "true merges overlapping pieces; true with one master, false otherwise, when left out.", False), MASTER),
         destructive=False, idempotent=False)
def skin_expand(doc, name: str, contours: str = "", remove_overlap: bool | None = None, master: str = "") -> dict:
    data = doc.need()
    _have(doc, name)
    targets = [model.master_index(data, master)] if master else range(len(data["masters"]))
    merge = len(data["masters"]) == 1 if remove_overlap is None else remove_overlap
    expanded = 0
    for i in targets:
        m = data["masters"][i]
        gg = copy.deepcopy(m["glyphs"][name])
        assigned = gg.get("skins") or []
        picked = set(_pick(gg, contours, open_only=False)) if contours.strip() else {x["contour"] for x in assigned}
        doing = [x for x in assigned if x["contour"] in picked]
        if not doing:
            continue
        drawn = skins.outline_for(data, dict(gg, skins=doing), m["name"])
        if merge and drawn:
            try:
                drawn = paths.remove_overlap(drawn)
            except ModelError as exc:
                raise CommandError(str(exc)) from None
        gone = {x["contour"] for x in doing}
        kept = [c for k, c in enumerate(gg["contours"]) if k not in gone]
        shift = {k: k - sum(1 for d in gone if d < k) for k in range(len(gg["contours"]))}
        gg["contours"] = kept + model.clean_contours(drawn) if drawn else kept
        gg["skins"] = [dict(x, contour=shift[x["contour"]]) for x in assigned if x["contour"] not in gone]
        if not gg["skins"]:
            gg.pop("skins")
            gg.pop("skinOutline", None)
        for lm in gg.get("localMasters") or []:
            lm.pop("skinOutline", None)
            lm_drawn = skins.outline_for(data, dict(lm, skins=doing), m["name"])
            lm["contours"] = [c for k, c in enumerate(lm.get("contours", [])) if k not in gone] + model.clean_contours(lm_drawn)
        doc.set(("masters", i, "glyphs", name), gg)
        expanded += len(doing)
    if not expanded:
        raise CommandError("%s has no skinned contours to expand." % name)
    return {"name": name, "expanded": expanded, "merged": merge}


@command("skin.preview", "Preview Skin",
         "Answer the outline a glyph's skins draw for given skeleton points, without changing anything, as SVG path data with y up: for live previews while a skeleton is dragged.",
         params=(NAME, Param("points", "string", "The glyph's contours as JSON, like glyph.set_outline takes; the glyph's own when left out.", False, 400000), MASTER),
         read_only=True, destructive=False, idempotent=True)
def skin_preview(doc, name: str, points: str = "", master: str = "") -> dict:
    data = doc.need()
    _have(doc, name)
    i = model.master_index(data, master or None)
    g = data["masters"][i]["glyphs"][name]
    if points.strip():
        try:
            contours = model.clean_contours(json.loads(points))
        except ValueError:
            raise CommandError("points is not valid JSON.") from None
        g = dict(g, contours=contours, skins=skins.remap(g.get("contours", []), contours, g.get("skins") or []))
    drawn = skins.outline_for(data, g, data["masters"][i]["name"])
    return {"name": name, "path": outline.svg_path({"contours": drawn}, {}), "contours": len(drawn)}
