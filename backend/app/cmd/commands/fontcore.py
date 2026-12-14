import base64
import builtins
import copy
import re
import unicodedata
from functools import lru_cache

from app.cmd.commands.glyph import MASTER, NAME, _have
from app.cmd.commands.glyph import add as add_glyph
from app.cmd.registry import CommandError, Param, command
from app.doc import charsets, compile, model, outline, textoutline

KEY = re.compile(r"^=\s*(\|?)\s*([A-Za-z0-9_.\-]+?)\s*(?:([+\-*])\s*(\d+(?:\.\d+)?))?$")
UNICODE_CATEGORY = {"L": "Letter", "N": "Number", "P": "Punctuation", "S": "Symbol", "Z": "Separator", "M": "Mark", "C": "Other"}
NAMES = Param("names", "string", "Glyph names separated by commas or spaces.", True, 40000)


@lru_cache(maxsize=20000)
def _data(name: str, code: int) -> tuple:
    try:
        from glyphsLib import glyphdata

        g = glyphdata.get_glyph(name)
        if g and g.category:
            return g.category or "", g.subCategory or "", g.script or ""
    except Exception:
        pass
    if code >= 0:
        cat = unicodedata.category(chr(code))
        return UNICODE_CATEGORY.get(cat[0], ""), "", ""
    return "", "", ""


def _info_of(name: str, g: dict) -> tuple:
    return _data(name, g["unicodes"][0] if g.get("unicodes") else -1)


def _side(g: dict, glyphs: dict) -> tuple:
    box = outline.bounds(g, glyphs)
    if not box:
        return None, None
    return outline._num(round(box[0], 2)), outline._num(round(g.get("width", 0) - box[2], 2))


def _names(text: str) -> list:
    return [n for n in re.split(r"[\s,]+", text or "") if n]


@command("font.glyphs", "Glyph Table",
         "List the glyphs with name, Unicode values, category, subcategory, script, width, sidebearings, components, colour mark and export flag, filtered by category, script, mark, components, empty glyphs or a name.",
         params=(Param("category", "string", "Only this category, like Letter, Number, Mark.", False, 40), Param("script", "string", "Only this script, like latin, greek, arabic.", False, 40),
                 Param("mark", "string", "Only glyphs with this colour mark, as hex; any for any mark.", False, 10), Param("components", "boolean", "true for glyphs made of components only.", False),
                 Param("empty", "boolean", "true for glyphs with no outline.", False), Param("search", "string", "Only names containing this.", False, 63),
                 Param("sides", "boolean", "true adds left and right sidebearings, which takes longer on big fonts.", False), MASTER,
                 Param("names", "string", "Only these glyphs, separated by commas or spaces.", False, 40000)),
         read_only=True, destructive=False, idempotent=True)
def glyphs(doc, category: str = "", script: str = "", mark: str = "", components: bool | None = None, empty: bool | None = None, search: str = "", sides: bool = False, master: str = "", names: str = "") -> dict:
    data = doc.need()
    i = model.master_index(data, master or None)
    all_glyphs = data["masters"][i]["glyphs"]
    rows = []
    for name in (_names(names) if names else data["glyphOrder"]):
        g = all_glyphs.get(name)
        if g is None or (search and search.lower() not in name.lower()):
            continue
        cat, sub, scr = _info_of(name, g)
        if category and cat.lower() != category.lower():
            continue
        if script and scr.lower() != script.lower():
            continue
        if mark and (not g.get("mark") or (mark != "any" and g.get("mark", "").lower() != mark.lower())):
            continue
        only_comp = bool(g.get("components")) and not g.get("contours")
        if components is not None and only_comp != components:
            continue
        is_empty = not g.get("contours") and not g.get("components")
        if empty is not None and is_empty != empty:
            continue
        row = {"name": name, "unicodes": ["%04X" % u for u in g.get("unicodes", [])], "category": cat, "subCategory": sub, "script": scr,
               "width": g.get("width", 0), "components": [c["base"] for c in g.get("components", [])], "mark": g.get("mark", ""), "export": g.get("export", True) is not False}
        if sides:
            row["lsb"], row["rsb"] = _side(g, all_glyphs)
        rows.append(row)
    return {"count": len(rows), "glyphs": rows}


@command("font.charsets", "Character Sets", "List the character sets FormMark can check a font against, with how many characters each holds.",
         params=(), read_only=True, destructive=False, idempotent=True)
def charset_list(doc) -> dict:
    return {"charsets": charsets.listing()}


def _missing(data, key: str) -> list:
    if key not in charsets.CHARSETS:
        raise CommandError("There is no character set %s; font.charsets lists them." % key)
    have = {u for g in data["masters"][0]["glyphs"].values() for u in g.get("unicodes", [])}
    return [cp for cp in charsets.codepoints(key) if cp not in have]


@command("font.charset_report", "Character Set Report", "List the characters of a character set the font has no glyph for, with their standard glyph names.",
         params=(Param("charset", "string", "The set, like latin-ext-a; font.charsets lists them.", True, 40),), read_only=True, destructive=False, idempotent=True)
def charset_report(doc, charset: str) -> dict:
    data = doc.need()
    missing = _missing(data, charset)
    total = len(charsets.codepoints(charset))
    return {"charset": charset, "name": charsets.CHARSETS[charset][0], "total": total, "have": total - len(missing),
            "missing": [{"unicode": "%04X" % cp, "name": charsets.nice_name(cp), "character": chr(cp) if unicodedata.category(chr(cp))[0] in "LNPS" else ""} for cp in missing]}


@command("font.add_glyphs", "Add Glyphs",
         "Add many glyphs at once: by names, by a Unicode range like 0100-017F, or every missing character of a character set. Accented letters whose parts exist are built from components when build is true.",
         params=(Param("names", "string", "Glyph names separated by commas or spaces.", False, 40000), Param("range", "string", "A Unicode range, like 0100-017F.", False, 20),
                 Param("charset", "string", "A character set's id, like latin-ext-a.", False, 40), Param("build", "boolean", "true builds composites from parts that exist; true when left out.", False)),
         destructive=False, idempotent=False)
def add_glyphs(doc, names: str = "", range: str = "", charset: str = "", build: bool = True) -> dict:
    from app.cmd.commands.component import build as build_glyph

    data = doc.need()
    have_codes = {u for g in data["masters"][0]["glyphs"].values() for u in g.get("unicodes", [])}
    wanted = []
    if names.strip():
        wanted += [(n, None) for n in _names(names)]
    if range.strip():
        m = re.match(r"^\s*(?:U\+)?([0-9A-Fa-f]{2,6})\s*-\s*(?:U\+)?([0-9A-Fa-f]{2,6})\s*$", range)
        if not m:
            raise CommandError("range is two hex values like 0100-017F.")
        a, b = int(m.group(1), 16), int(m.group(2), 16)
        if b < a or b - a > 4000:
            raise CommandError("A range is at most 4,000 characters, low to high.")
        wanted += [(charsets.nice_name(cp), cp) for cp in builtins.range(a, b + 1) if cp not in have_codes and unicodedata.name(chr(cp), "")]
    if charset.strip():
        wanted += [(charsets.nice_name(cp), cp) for cp in _missing(data, charset.strip())]
    if not wanted:
        raise CommandError("Give names, a range or a character set.")
    added, built, skipped = [], [], []
    for name, cp in wanted:
        if name in doc.data["masters"][0]["glyphs"] or (cp is not None and cp in have_codes):
            skipped.append(name)
            continue
        try:
            add_glyph(doc, name=name, unicodes="%04X" % cp if cp is not None else "")
        except CommandError as exc:
            skipped.append("%s (%s)" % (name, exc))
            continue
        added.append(name)
        if cp is not None:
            have_codes.add(cp)
        if build and cp is not None and unicodedata.decomposition(chr(cp)) and not unicodedata.decomposition(chr(cp)).startswith("<"):
            try:
                build_glyph(doc, name=name)
                built.append(name)
            except CommandError:
                pass
    return {"added": len(added), "built": built, "skipped": skipped[:200], "names": added[:500]}


def _shift(g: dict, dx: float) -> dict:
    g = copy.deepcopy(g)
    g["contours"] = [[{**p, "x": outline._num(round(p["x"] + dx, 3))} for p in c] for c in g.get("contours", [])]
    g["components"] = [{**c, "transform": c["transform"][:4] + [outline._num(round(c["transform"][4] + dx, 3)), c["transform"][5]]} for c in g.get("components", [])]
    g["anchors"] = [{**a, "x": outline._num(round(a["x"] + dx, 3))} for a in g.get("anchors", [])]
    return g


def set_sides(doc, i: int, name: str, lsb=None, rsb=None, width=None) -> dict:
    glyphs = doc.data["masters"][i]["glyphs"]
    g = glyphs[name]
    box = outline.bounds(g, glyphs)
    new = copy.deepcopy(g)
    if box:
        cur_l, cur_r = box[0], g.get("width", 0) - box[2]
        if lsb is not None:
            new = _shift(new, float(lsb) - cur_l)
        ink = box[2] - box[0]
        left = float(lsb) if lsb is not None else cur_l
        if width is not None:
            new["width"] = outline._num(round(float(width)))
        elif rsb is not None:
            new["width"] = outline._num(round(left + ink + float(rsb)))
        elif lsb is not None:
            new["width"] = outline._num(round(left + ink + cur_r))
    elif width is not None:
        new["width"] = outline._num(round(float(width)))
    if new.get("width", 0) < 0:
        raise CommandError("The width of %s would be below 0." % name)
    doc.set(("masters", i, "glyphs", name), new)
    return new


def _key_value(doc, i: int, key: str, side: str):
    m = KEY.match(key or "")
    if not m:
        raise CommandError("A metrics key looks like =n, =n+10, =o*1.1 or =|o (the other side of o).")
    flip, base, op, num = m.groups()
    glyphs = doc.data["masters"][i]["glyphs"]
    if base not in glyphs:
        raise CommandError("A metrics key names %s, which the font does not have." % base)
    if side == "width":
        value = glyphs[base].get("width", 0)
    else:
        lsb, rsb = _side(glyphs[base], glyphs)
        use = {"left": rsb if flip else lsb, "right": lsb if flip else rsb}[side]
        if use is None:
            raise CommandError("%s is empty, so it has no sidebearings to follow." % base)
        value = use
    if op:
        value = value + float(num) if op == "+" else value - float(num) if op == "-" else value * float(num)
    return value, base


def apply_keys(doc, names, depth: int = 0) -> list:
    changed = []
    data = doc.data
    for i in range(len(data["masters"])):
        glyphs = data["masters"][i]["glyphs"]
        for name in names:
            keys = glyphs.get(name, {}).get("metricsKeys") or {}
            if not keys:
                continue
            values = {}
            for side in ("left", "right", "width"):
                if keys.get(side):
                    values[side], _ = _key_value(doc, i, keys[side], side)
            set_sides(doc, i, name, values.get("left"), values.get("right") if "width" not in values else None, values.get("width"))
            if i == 0:
                changed.append(name)
    if changed and depth < 5:
        followers = [n for n, g in data["masters"][0]["glyphs"].items() if any(KEY.match(v or "") and KEY.match(v).group(2) in changed for v in (g.get("metricsKeys") or {}).values()) and n not in changed]
        changed += apply_keys(doc, followers, depth + 1)
    return changed


def _followers(doc, names) -> list:
    return [n for n, g in doc.data["masters"][0]["glyphs"].items()
            if n not in names and any(KEY.match(v or "") and KEY.match(v).group(2) in names for v in (g.get("metricsKeys") or {}).values())]


@command("glyph.set_metrics", "Set Sidebearings",
         "Set the left and right sidebearings and the width of one or many glyphs; delta true adds the values to what each glyph has. Glyphs whose metrics keys follow them update too.",
         params=(NAMES, Param("left", "number", "Left sidebearing in units.", False), Param("right", "number", "Right sidebearing in units.", False),
                 Param("width", "number", "Advance width in units; wins over right.", False), Param("delta", "boolean", "true adds to each glyph's values.", False),
                 Param("all_masters", "boolean", "true changes every master; the given or first master when left out.", False), MASTER),
         destructive=False, idempotent=False)
def set_metrics(doc, names: str, left: float | None = None, right: float | None = None, width: float | None = None, delta: bool = False, all_masters: bool = False, master: str = "") -> dict:
    data = doc.need()
    targets = _names(names)
    for n in targets:
        _have(doc, n)
    if left is None and right is None and width is None:
        raise CommandError("Give left, right or width.")
    masters = range(len(data["masters"])) if all_masters else [model.master_index(data, master or None)]
    for i in masters:
        glyphs = doc.data["masters"][i]["glyphs"]
        for n in targets:
            lsb, rsb = _side(glyphs[n], glyphs)
            if delta:
                set_sides(doc, i, n, (lsb or 0) + left if left is not None and lsb is not None else None,
                          (rsb or 0) + right if right is not None and rsb is not None else None,
                          glyphs[n].get("width", 0) + width if width is not None else None)
            else:
                set_sides(doc, i, n, left, right, width)
    followed = apply_keys(doc, _followers(doc, targets))
    g = doc.data["masters"][masters[0]]["glyphs"][targets[0]]
    lsb, rsb = _side(g, doc.data["masters"][masters[0]]["glyphs"])
    return {"glyphs": len(targets), "first": {"name": targets[0], "left": lsb, "right": rsb, "width": g.get("width", 0)}, "followed": followed}


@command("glyph.set_metrics_keys", "Set Metrics Keys",
         "Link a glyph's spacing to another glyph: =n takes n's left (or right) sidebearing, =n+10 adds, =o*1.1 scales, =|o takes the opposite side of o; width =n takes n's width. Empty clears a key. The glyph is spaced at once.",
         params=(NAME, Param("left", "string", "Left key, like =n.", False, 40), Param("right", "string", "Right key, like =|n.", False, 40), Param("width", "string", "Width key, like =zero.", False, 40)),
         destructive=False, idempotent=True)
def set_metrics_keys(doc, name: str, left: str | None = None, right: str | None = None, width: str | None = None) -> dict:
    data = doc.need()
    _have(doc, name)
    for i in range(len(data["masters"])):
        g = copy.deepcopy(data["masters"][i]["glyphs"][name])
        keys = dict(g.get("metricsKeys") or {})
        for side, value in (("left", left), ("right", right), ("width", width)):
            if value is None:
                continue
            value = value.strip()
            if value:
                if not KEY.match(value):
                    raise CommandError("A metrics key looks like =n, =n+10, =o*1.1 or =|o.")
                if KEY.match(value).group(2) == name:
                    raise CommandError("A glyph cannot follow itself.")
                keys[side] = value
            else:
                keys.pop(side, None)
        g["metricsKeys"] = keys
        if not keys:
            g.pop("metricsKeys")
        doc.set(("masters", i, "glyphs", name), g)
    changed = apply_keys(doc, [name])
    return {"name": name, "keys": data["masters"][0]["glyphs"][name].get("metricsKeys", {}), "spaced": changed}


@command("font.apply_metrics_keys", "Apply Metrics Keys", "Space every glyph that has metrics keys (or the given ones) from the glyphs they follow.",
         params=(Param("names", "string", "Only these glyphs; all with keys when left out.", False, 40000),), destructive=False, idempotent=True)
def apply_metrics_keys(doc, names: str = "") -> dict:
    data = doc.need()
    targets = _names(names) or [n for n, g in data["masters"][0]["glyphs"].items() if g.get("metricsKeys")]
    return {"spaced": apply_keys(doc, targets)}


@command("font.set_tabular", "Make Tabular", "Give glyphs one width with their outlines centred, as tabular figures and monospaced fonts need.",
         params=(NAMES, Param("width", "number", "The shared width; the widest glyph's when left out.", False), Param("all_masters", "boolean", "true changes every master.", False), MASTER),
         destructive=False, idempotent=True)
def set_tabular(doc, names: str, width: float | None = None, all_masters: bool = True, master: str = "") -> dict:
    data = doc.need()
    targets = _names(names)
    for n in targets:
        _have(doc, n)
    masters = range(len(data["masters"])) if all_masters else [model.master_index(data, master or None)]
    for i in masters:
        glyphs = doc.data["masters"][i]["glyphs"]
        w = float(width) if width is not None else max(glyphs[n].get("width", 0) for n in targets)
        for n in targets:
            box = outline.bounds(glyphs[n], glyphs)
            ink = (box[2] - box[0]) if box else 0
            set_sides(doc, i, n, (w - ink) / 2 if box else None, None, w)
    return {"glyphs": len(targets), "width": outline._num(round(w))}


@command("glyph.set_info", "Set Glyph Info", "Set a glyph's note, colour mark (hex, or empty to clear) and whether it is exported into fonts.",
         params=(NAME, Param("note", "string", "A note.", False, 2000), Param("mark", "string", "A colour like #ff8000; empty clears.", False, 10),
                 Param("export", "boolean", "false keeps the glyph out of built fonts.", False)),
         destructive=False, idempotent=True)
def set_glyph_info(doc, name: str, note: str | None = None, mark: str | None = None, export: bool | None = None) -> dict:
    data = doc.need()
    _have(doc, name)
    if mark and not re.match(r"^#[0-9a-fA-F]{6}$", mark.strip()):
        raise CommandError("A mark is a hex colour like #ff8000.")
    for i in range(len(data["masters"])):
        g = copy.deepcopy(data["masters"][i]["glyphs"][name])
        if note is not None:
            g["note"] = note[:2000]
        if mark is not None:
            if mark.strip():
                g["mark"] = mark.strip().lower()
            else:
                g.pop("mark", None)
        if export is not None:
            if export:
                g.pop("export", None)
            else:
                g["export"] = False
        doc.set(("masters", i, "glyphs", name), g)
    g = data["masters"][0]["glyphs"][name]
    cat, sub, scr = _info_of(name, g)
    return {"name": name, "note": g.get("note", ""), "mark": g.get("mark", ""), "export": g.get("export", True) is not False, "category": cat, "subCategory": sub, "script": scr}


@command("font.set_metrics", "Set Vertical Metrics",
         "Set the font's vertical metrics in one place: ascender, descender, x-height, cap height and line gap; sync true writes the OS/2 typo, win and hhea values to match, as browsers and systems read them.",
         params=(Param("ascender", "integer", "Ascender in units.", False), Param("descender", "integer", "Descender in units, negative below the baseline.", False),
                 Param("x_height", "integer", "x-height in units.", False), Param("cap_height", "integer", "Cap height in units.", False),
                 Param("line_gap", "integer", "Line gap in units.", False), Param("sync", "boolean", "true sets OS/2 and hhea from these; true when left out.", False), MASTER),
         destructive=False, idempotent=True)
def set_vertical(doc, ascender: int | None = None, descender: int | None = None, x_height: int | None = None, cap_height: int | None = None, line_gap: int | None = None, sync: bool = True, master: str = "") -> dict:
    data = doc.need()
    targets = range(len(data["masters"])) if not master else [model.master_index(data, master)]
    for i in targets:
        info = dict(data["masters"][i]["info"])
        for field, value in (("ascender", ascender), ("descender", descender), ("xHeight", x_height), ("capHeight", cap_height), ("openTypeHheaLineGap", line_gap)):
            if value is not None:
                info[field] = int(value)
        if sync:
            asc, desc, gap = info.get("ascender", 800), info.get("descender", -200), info.get("openTypeHheaLineGap", 0)
            tall = max([asc] + [b[3] for b in (outline.bounds(g, data["masters"][i]["glyphs"]) for g in list(data["masters"][i]["glyphs"].values())[:3000]) if b])
            low = min([desc] + [b[1] for b in (outline.bounds(g, data["masters"][i]["glyphs"]) for g in list(data["masters"][i]["glyphs"].values())[:3000]) if b])
            info.update(openTypeOS2TypoAscender=asc, openTypeOS2TypoDescender=desc, openTypeOS2TypoLineGap=gap, openTypeHheaAscender=asc, openTypeHheaDescender=desc,
                        openTypeOS2WinAscent=int(round(tall)), openTypeOS2WinDescent=int(round(-low)))
        doc.set(("masters", i, "info"), info)
    first = doc.data["masters"][targets[0]]["info"]
    return {k: first.get(k) for k in ("ascender", "descender", "xHeight", "capHeight") + model.VERTICAL}


@command("font.get_info", "Read Font Info", "Read every font info field of one master: names, licence, version, classes, metrics, OS/2 and hhea values, italic angle, underline and stems.",
         params=(MASTER,), read_only=True, destructive=False, idempotent=True)
def get_info(doc, master: str = "") -> dict:
    data = doc.need()
    i = model.master_index(data, master or None)
    info = data["masters"][i]["info"]
    return {"master": data["masters"][i]["name"], "info": {k: info.get(k) for k in model.INFO_FIELDS if info.get(k) is not None}}


@command("font.preview_binary", "Preview Font",
         "Answer the open font as a small OpenType binary for text previews: glyph order, Unicode map, widths, features and kerning, with empty outlines (the window draws the glyphs). Base64 in data.",
         params=(MASTER,), read_only=True, destructive=False, idempotent=True)
def preview_binary(doc, master: str = "") -> dict:
    data = doc.need()
    i = model.master_index(data, master or None)
    built = compile.build_font(data, i)
    tags = set()
    for table in ("GSUB", "GPOS"):
        if table in built["font"] and built["font"][table].table.FeatureList:
            tags.update(r.FeatureTag for r in built["font"][table].table.FeatureList.FeatureRecord)
    return {"data": base64.b64encode(built["data"]).decode(), "glyphOrder": built["order"], "revision": doc.revision, "warning": built["warning"],
            "unitsPerEm": data["masters"][i]["info"].get("unitsPerEm", 1000), "features": sorted(tags)}


@command("font.system_fonts", "System Fonts", "List the fonts installed on this computer by name, for reference text in the preview or to import; filter narrows the list.",
         params=(Param("filter", "string", "Only names containing this text.", False, 63),), read_only=True, destructive=False, idempotent=True)
def system_fonts(doc, filter: str = "") -> dict:
    names = sorted(n for n in textoutline.installed() if filter.lower() in n.lower())
    return {"fonts": names[:1000], "count": len(names)}


@command("font.reference_binary", "Reference Font", "Answer an installed font's file as base64, for reference text in the preview; at most 30 MB.",
         params=(Param("font", "string", "The font's name, as font.system_fonts lists it.", True, 200),), read_only=True, destructive=False, idempotent=True)
def reference_binary(doc, font: str) -> dict:
    table = textoutline.installed()
    low = font.lower()
    near = sorted((k for k in table if k.lower() == low or k.lower().startswith(low + " ")), key=lambda k: (k.lower() not in (low, low + " book", low + " regular"), len(k)))
    where = table.get(font) or (table[near[0]] if near else None)
    if not where:
        raise CommandError("No installed font is called %s." % font)
    from pathlib import Path

    raw = Path(where[0]).read_bytes()
    if len(raw) > 30_000_000:
        raise CommandError("That font file is larger than 30 MB.")
    return {"font": near[0] if near else font, "index": where[1], "data": base64.b64encode(raw).decode()}
