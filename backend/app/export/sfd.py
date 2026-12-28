import re
from pathlib import Path

from app.build import fonts
from app.doc import features, kerning, outline

KERN, MARK, MKMK = "kern-1", "mark-1", "mkmk-1"


def _text(value) -> str:
    text = re.sub(r"[\r\n]+", " ", str(value or "")).strip()
    return text if text.isascii() else text.encode("utf-7").decode("ascii")


def _quoted(value) -> str:
    return '"%s"' % _text(value).replace('"', "'")


def _n(v) -> str:
    f = float(v)
    return str(int(f)) if f.is_integer() else ("%.3f" % f).rstrip("0").rstrip(".")


def _encoding(project: dict, master: dict) -> tuple:
    order = project["glyphOrder"]
    top = max((u for n in order for u in master["glyphs"][n].get("unicodes", [])), default=0)
    name, base = ("UnicodeFull", 0x110000) if top > 0xFFFF else ("UnicodeBmp", 0x10000)
    slots, primary, used, extra = {}, {}, set(), base
    for n in order:
        codes = [u for u in master["glyphs"][n].get("unicodes", []) if u not in used]
        if codes:
            slots[n], primary[n] = codes[0], codes[0]
            used.add(codes[0])
        else:
            slots[n], primary[n] = extra, -1
            extra += 1
    return name, extra, slots, primary


def _segments(contour: list) -> list:
    pts = [p for p in contour]
    if not pts:
        return []
    closed = pts[0].get("type") != "move"
    if closed:
        first = next((i for i, p in enumerate(pts) if p.get("type")), None)
        if first is None:
            return []
        pts = pts[first:] + pts[:first]
    out = [("m", [pts[0]], pts[0])]
    pending = []
    for p in pts[1:] + ([pts[0]] if closed else []):
        if not p.get("type"):
            pending.append(p)
            continue
        if not pending or p.get("type") == "line":
            out.append(("l", [p], p))
        else:
            c1, c2 = (pending[0], pending[-1]) if len(pending) > 1 else (pending[0], pending[0])
            out.append(("c", [c1, c2, p], p))
        pending = []
    if closed and len(out) > 2 and out[-1][0] == "l" and (out[-2][2]["x"], out[-2][2]["y"]) == (pts[0]["x"], pts[0]["y"]):
        out.pop()
    return out


def _spline_set(glyph: dict) -> list:
    lines = []
    for contour in outline.to_cubic(glyph).get("contours", []):
        segs = _segments(contour)
        if not segs:
            continue
        for i, (op, ps, end) in enumerate(segs):
            flag = 0 if end.get("smooth") else 1
            lines.append("%s%s %s %d" % ("" if i == 0 else " ", " ".join("%s %s" % (_n(p["x"]), _n(p["y"])) for p in ps), op, flag))
    if not lines:
        return []
    return ["SplineSet"] + lines + ["EndSplineSet"]


def _anchor_classes(master: dict) -> tuple:
    marks, bases, mkmk = set(), set(), set()
    for g in master["glyphs"].values():
        names = [a.get("name") or "" for a in g.get("anchors", [])]
        is_mark = any(n.startswith("_") for n in names)
        for n in names:
            if n.startswith("_") and n[1:]:
                marks.add(n[1:])
            elif n and is_mark:
                mkmk.add(n)
            elif n:
                bases.add(n)
    return sorted(marks | bases), sorted(mkmk & marks)


def _anchor_lines(glyph: dict, mkmk: set) -> list:
    names = [a.get("name") or "" for a in glyph.get("anchors", [])]
    is_mark = any(n.startswith("_") for n in names)
    out = []
    for a in glyph.get("anchors", []):
        n = a.get("name") or ""
        if not n or n == "_":
            continue
        if n.startswith("_"):
            out.append("AnchorPoint: %s %s %s mark 0" % (_quoted(n[1:]), _n(a["x"]), _n(a["y"])))
            if n[1:] in mkmk:
                out.append("AnchorPoint: %s %s %s mark 0" % (_quoted(n[1:] + " mkmk"), _n(a["x"]), _n(a["y"])))
        elif is_mark and n in mkmk:
            out.append("AnchorPoint: %s %s %s basemark 0" % (_quoted(n + " mkmk"), _n(a["x"]), _n(a["y"])))
        elif not is_mark:
            out.append("AnchorPoint: %s %s %s basechar 0" % (_quoted(n), _n(a["x"]), _n(a["y"])))
    return out


def flat_kerning(project: dict, master: dict) -> dict:
    groups = project.get("groups") or {}
    of_glyph = kerning.glyph_groups(groups)
    table = master.get("kerning") or {}
    have = set(master["glyphs"])
    pairs = set()
    for left, rights in table.items():
        ls = groups.get(left, []) if kerning.is_group(left) else [left]
        for right in rights:
            rs = groups.get(right, []) if kerning.is_group(right) else [right]
            pairs.update((a, b) for a in ls for b in rs if a in have and b in have)
    out: dict = {}
    for a, b in sorted(pairs):
        value = kerning.resolve(table, of_glyph, a, b)[0]
        if value:
            out.setdefault(a, {})[b] = value
    return out


def _scripts(project: dict, index: int) -> str:
    found = []
    for line in features.languages(project, index):
        m = re.match(r"\s*languagesystem\s+(\S+)\s+(\S+)\s*;", line)
        if m:
            found.append((m.group(1), m.group(2)))
    found = found or [("DFLT", "dflt"), ("latn", "dflt")]
    scripts: dict = {}
    for s, lang in found:
        scripts.setdefault(s, []).append(lang)
    return "(%s )" % " ".join("'%s' %s" % (s, " ".join("<'%s' >" % lang for lang in langs)) for s, langs in scripts.items())


def write(project: dict, index: int, path: Path) -> dict:
    master = project["masters"][index]
    info = master["info"]
    upm = int(info.get("unitsPerEm", 1000))
    fam = fonts.family(project)
    style = info.get("styleName") or master["name"] or "Regular"
    order = project["glyphOrder"]
    gid = {n: i for i, n in enumerate(order)}
    enc_name, slots_total, slots, primary = _encoding(project, master)
    classes, mkmk = _anchor_classes(master)
    kerns = flat_kerning(project, master)
    sparse = list(project.get("sparse") or []) if index == _default(project) else []
    scripts = _scripts(project, index)
    descent = -int(info.get("descender", -round(upm * 0.2)))
    head = [
        "SplineFontDB: 3.0",
        "FontName: %s-%s" % (fonts.safe(fam), fonts.safe(style)),
        "FullName: %s" % _text("%s %s" % (fam, style)),
        "FamilyName: %s" % _text(fam),
        "Weight: %s" % _text(style),
    ]
    if info.get("copyright"):
        head.append("Copyright: %s" % _text(info["copyright"]))
    head += [
        "Version: %d.%03d" % (int(info.get("versionMajor", 1)), int(info.get("versionMinor", 0))),
        "ItalicAngle: %s" % _n(info.get("italicAngle", 0)),
        "UnderlinePosition: %s" % _n(info.get("postscriptUnderlinePosition", -round(upm * 0.1))),
        "UnderlineWidth: %s" % _n(info.get("postscriptUnderlineThickness", round(upm * 0.05))),
        "Ascent: %d" % (upm - descent),
        "Descent: %d" % descent,
        "LayerCount: %d" % (2 + len(sparse)),
        'Layer: 0 0 "Back" 1',
        'Layer: 1 0 "Fore" 0',
    ]
    head += ["Layer: %d 0 %s 0" % (2 + k, _quoted("%s %s" % (s.get("name") or "sparse.%d" % (k + 1), " ".join("%s=%s" % (a, _n(v)) for a, v in (s.get("location") or {}).items())))) for k, s in enumerate(sparse)]
    if info.get("openTypeOS2WeightClass"):
        head.append("TTFWeight: %d" % int(info["openTypeOS2WeightClass"]))
    if info.get("openTypeOS2WidthClass"):
        head.append("TTFWidth: %d" % int(info["openTypeOS2WidthClass"]))
    for field, word, off in (("openTypeOS2TypoAscender", "OS2TypoAscent", "OS2TypoAOffset"), ("openTypeOS2TypoDescender", "OS2TypoDescent", "OS2TypoDOffset"),
                             ("openTypeOS2WinAscent", "OS2WinAscent", "OS2WinAOffset"), ("openTypeOS2WinDescent", "OS2WinDescent", "OS2WinDOffset"),
                             ("openTypeHheaAscender", "HheadAscent", "HheadAOffset"), ("openTypeHheaDescender", "HheadDescent", "HheadDOffset")):
        if info.get(field) is not None:
            head += ["%s: %d" % (word, int(info[field])), "%s: 0" % off]
    if info.get("openTypeOS2TypoLineGap") is not None:
        head.append("OS2TypoLinegap: %d" % int(info["openTypeOS2TypoLineGap"]))
    if info.get("openTypeHheaLineGap") is not None:
        head.append("LineGap: %d" % int(info["openTypeHheaLineGap"]))
    if kerns:
        head.append("Lookup: 258 0 0 \"kern\" {\"%s\" } ['kern' %s ]" % (KERN, scripts))
    if classes:
        head.append("Lookup: 260 0 0 \"mark\" {\"%s\" } ['mark' %s ]" % (MARK, scripts))
    if mkmk:
        head.append("Lookup: 262 0 0 \"mkmk\" {\"%s\" } ['mkmk' %s ]" % (MKMK, scripts))
    head += ["Encoding: %s" % enc_name, "UnicodeInterp: none"]
    if classes or mkmk:
        head.append("AnchorClass2: " + " ".join("%s \"%s\"" % (_quoted(c), MARK) for c in classes) + "".join(" %s \"%s\"" % (_quoted(c + " mkmk"), MKMK) for c in mkmk))
    head += ["BeginChars: %d %d" % (slots_total, len(order)), ""]
    body, points, refs = [], 0, 0
    for n in order:
        g = master["glyphs"][n]
        alt = [u for u in g.get("unicodes", []) if u != primary[n]]
        lines = ["StartChar: %s" % n, "Encoding: %d %d %d" % (slots[n], primary[n], gid[n])]
        if alt:
            lines.append("AltUni2: " + " ".join("%06x.ffffffff.0" % u for u in alt))
        lines += ["Width: %s" % _n(g.get("width", 0)), "Flags: W"]
        lines += _anchor_lines(g, set(mkmk))
        if g.get("mark") and re.match(r"^#[0-9a-fA-F]{6}$", g["mark"]):
            lines.append("Colour: %s" % g["mark"][1:].lower())
        if n in kerns:
            lines.append("Kerns2: " + " ".join("%d %s \"%s\"" % (gid[b], _n(v), KERN) for b, v in kerns[n].items() if b in gid))
        layered = [s for s in sparse if n in s["glyphs"]]
        if layered:
            lines.append("LayerCount: %d" % (2 + len(sparse)))
        lines += ["Fore"] + _spline_set(g)
        points += sum(len(c) for c in outline.to_cubic(g).get("contours", []))
        for c in g.get("components", []):
            if c.get("base") in gid:
                t = list(c.get("transform") or outline.IDENTITY)
                lines.append("Refer: %d %d N %s 2" % (gid[c["base"]], primary[c["base"]], " ".join(_n(v) for v in t)))
                refs += 1
        for k, s in enumerate(sparse):
            if n in s["glyphs"]:
                lines += ["Layer: %d" % (2 + k)] + _spline_set(s["glyphs"][n])
        lines += ["EndChar", ""]
        body += lines
    text = "\n".join(head + body + ["EndChars", "EndSplineFont", ""])
    path.write_text(text, encoding="ascii", errors="replace")
    return {"file": str(path), "glyphs": len(order), "points": points, "references": refs, "kerningPairs": sum(len(v) for v in kerns.values()),
            "anchorClasses": len(classes) + len(mkmk), "layers": len(sparse)}


def _default(project: dict) -> int:
    from app.doc import fmark

    return fmark._default_index(project)


def file_names(project: dict) -> list[str]:
    used, out = set(), []
    for m in project["masters"]:
        name = "%s-%s" % (fonts.safe(fonts.family(project)), fonts.safe(m["info"].get("styleName") or m["name"]))
        while name.lower() in used:
            name += "_"
        used.add(name.lower())
        out.append(name + ".sfd")
    return out


def export(project: dict, folder: Path, progress=None) -> dict:
    files, details = [], []
    for i, name in enumerate(file_names(project)):
        if progress:
            progress("Writing %s" % name)
        r = write(project, i, folder / name)
        files.append(r["file"])
        details.append(r)
    notes = []
    if len(project["masters"]) > 1:
        notes.append("Each of the %d masters is its own SFD file." % len(project["masters"]))
    return {"files": files, "masters": details, "notes": notes}
