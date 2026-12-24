import re
import unicodedata

from app.doc import charsets, kerning

POSITIONAL = ("isol", "init", "medi", "fina")
SUFFIXES = (
    ("case", (".case",), "Case-sensitive forms"), ("smcp", (".sc", ".smcp"), "Small capitals"), ("c2sc", (".c2sc",), "Capitals to small capitals"),
    ("sups", (".sups", ".superior"), "Superscript"), ("subs", (".subs", ".inferior"), "Subscript"), ("sinf", (".sinf",), "Scientific inferiors"),
    ("numr", (".numr",), "Numerators"), ("dnom", (".dnom",), "Denominators"), ("tnum", (".tf", ".tnum"), "Tabular figures"),
    ("pnum", (".pf", ".pnum"), "Proportional figures"), ("onum", (".osf", ".onum"), "Oldstyle figures"), ("lnum", (".lf", ".lnum"), "Lining figures"),
    ("zero", (".zero", ".slash"), "Slashed zero"), ("salt", (".salt", ".alt"), "Stylistic alternates"),
) + tuple(("ss%02d" % i, (".ss%02d" % i,), "Stylistic set %d" % i) for i in range(1, 21))
TITLES = {t: title for t, _, title in SUFFIXES}
TITLES.update({"kern": "Kerning", "mark": "Mark positioning", "mkmk": "Mark to mark positioning", "liga": "Standard ligatures", "dlig": "Discretionary ligatures",
               "frac": "Fractions", "isol": "Isolated forms", "init": "Initial forms", "medi": "Medial forms", "fina": "Final forms"})
ORDER = ("isol", "init", "medi", "fina", "liga", "dlig", "case", "smcp", "c2sc", "frac", "numr", "dnom", "sups", "subs", "sinf", "tnum", "pnum", "onum", "lnum", "zero", "salt") + tuple("ss%02d" % i for i in range(1, 21)) + ("kern", "mark", "mkmk")
SCRIPTS = (("latn", ((0x41, 0x24F), (0x1E00, 0x1EFF))), ("grek", ((0x370, 0x3FF), (0x1F00, 0x1FFF))), ("cyrl", ((0x400, 0x52F),)),
           ("hebr", ((0x590, 0x5FF), (0xFB1D, 0xFB4F))), ("arab", ((0x600, 0x6FF), (0x750, 0x77F), (0xFB50, 0xFDFF), (0xFE70, 0xFEFF))))
FIGURES = ("zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine")
ICON_CHARS = "abcdefghijklmnopqrstuvwxyz0123456789-_"


def defined_tags(text: str) -> set:
    return set(re.findall(r"\bfeature\s+([A-Za-z0-9]{4})\s*\{", strip_comments(text or "")))


def strip_comments(text: str) -> str:
    return re.sub(r"#[^\n]*", "", text)


def cls(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9_]", "_", name)


def _cmap(glyphs: dict, order: list) -> dict:
    out: dict = {}
    for n in order:
        for u in glyphs.get(n, {}).get("unicodes", []):
            out.setdefault(u, n)
    return out


def _with_suffix(order: list, have: set, suffixes: tuple) -> list:
    best: dict = {}
    for n in order:
        for rank, s in enumerate(suffixes):
            if n.endswith(s) and n[: -len(s)] in have:
                base = n[: -len(s)]
                if base not in best or rank < best[base][0]:
                    best[base] = (rank, n)
                break
    return [(base, n) for base, (_, n) in best.items()]


def _single(tag: str, pairs: list, names: dict) -> tuple:
    if not pairs:
        return "", ""
    head = ""
    if tag.startswith("ss") and names.get(tag):
        head = '  featureNames {\n    name "%s";\n  };\n' % names[tag].replace('"', "'")
    body = "\n".join("  sub %s by %s;" % p for p in pairs)
    return "", "feature %s {\n%s%s\n} %s;" % (tag, head, body, tag)


def _positional(order: list, have: set, cmap: dict) -> dict:
    forms: dict = {t: {} for t in POSITIONAL}
    names = {"<isolated>": "isol", "<initial>": "init", "<medial>": "medi", "<final>": "fina"}
    for u, glyph in cmap.items():
        if 0xFB50 <= u <= 0xFDFF or 0xFE70 <= u <= 0xFEFF:
            parts = unicodedata.decomposition(chr(u)).split()
            if len(parts) == 2 and parts[0] in names and int(parts[1], 16) in cmap:
                forms[names[parts[0]]].setdefault(cmap[int(parts[1], 16)], glyph)
    for tag in POSITIONAL:
        for base, glyph in _with_suffix(order, have, ("." + tag,)):
            forms[tag].setdefault(base, glyph)
    out = {}
    for tag in POSITIONAL:
        pairs = [(b, g) for b, g in forms[tag].items() if b != g]
        if pairs:
            out[tag] = ("", "feature %s {\n  lookupflag IgnoreMarks;\n%s\n} %s;" % (tag, "\n".join("  sub %s by %s;" % p for p in pairs), tag))
    return out


def _ligatures(order: list, have: set) -> dict:
    liga, dlig = [], []
    for n in order:
        base, _, suffix = n.partition(".")
        if "_" not in base or suffix not in ("", "liga", "dlig") or suffix == "liga" and base in have:
            continue
        parts = base.split("_")
        if len(parts) < 2 or not all(p in have for p in parts):
            continue
        (dlig if suffix == "dlig" else liga).append((parts, n))
    out = {}
    for tag, items in (("liga", liga), ("dlig", dlig)):
        if items:
            items.sort(key=lambda x: -len(x[0]))
            out[tag] = ("", "feature %s {\n%s\n} %s;" % (tag, "\n".join("  sub %s by %s;" % (" ".join(p), n) for p, n in items), tag))
    return out


def icon_ligature_text(name: str, glyph: dict) -> str:
    text = (glyph.get("icon") or {}).get("ligature") or name
    return "".join(ch for ch in text.lower() if ch in ICON_CHARS)


def icon_letters(project: dict, master_index: int = 0) -> dict:
    glyphs = project["masters"][master_index]["glyphs"]
    need = set()
    for n in project["glyphOrder"]:
        text = icon_ligature_text(n, glyphs[n])
        if len(text) > 1:
            need.update(text)
    return {charsets.nice_name(ord(ch)): ord(ch) for ch in sorted(need)}


def _icon_liga(project: dict, glyphs: dict, have: set, cmap: dict) -> dict:
    items, taken = [], set()
    for n in project["glyphOrder"]:
        if n in cmap.values() and len(n) == 1:
            continue
        text = icon_ligature_text(n, glyphs[n])
        if len(text) < 2 or text in taken:
            continue
        taken.add(text)
        items.append(([cmap.get(ord(ch)) or charsets.nice_name(ord(ch)) for ch in text], n))
    if not items:
        return {}
    items.sort(key=lambda x: -len(x[0]))
    return {"liga": ("", "feature liga {\n%s\n} liga;" % "\n".join("  sub %s by %s;" % (" ".join(p), n) for p, n in items))}


def _frac(have: set) -> dict:
    numr = [(f, f + ".numr") for f in FIGURES if f in have and f + ".numr" in have]
    dnom = [(f, f + ".dnom") for f in FIGURES if f in have and f + ".dnom" in have]
    if len(numr) < 10 or len(dnom) < 10 or "fraction" not in have:
        return {}
    figs = " ".join(f for f, _ in numr)
    classes = "@FRAC_figures = [%s];\n@FRAC_numr = [%s];\n@FRAC_dnom = [%s];" % (figs, " ".join(n for _, n in numr), " ".join(d for _, d in dnom))
    bar = "  lookup FRAC_bar {\n    sub slash by fraction;\n  } FRAC_bar;\n" if "slash" in have else ""
    body = "feature frac {\n%s  lookup FRAC_numr {\n    sub @FRAC_figures by @FRAC_numr;\n  } FRAC_numr;\n  lookup FRAC_dnom {\n    sub [fraction @FRAC_dnom] @FRAC_numr' by @FRAC_dnom;\n  } FRAC_dnom;\n} frac;" % bar
    return {"frac": (classes, body)}


def _small_caps(order: list, have: set, glyphs: dict, cmap: dict, names: dict) -> dict:
    out = {}
    sc = _with_suffix(order, have, (".sc", ".smcp"))
    if sc:
        out["smcp"] = _single("smcp", sc, names)
    c2 = dict(_with_suffix(order, have, (".c2sc",)))
    loose = {}
    for base, small in sc:
        for u in glyphs[base].get("unicodes", []):
            upper = chr(u).upper()
            if len(upper) == 1 and ord(upper) != u and ord(upper) in cmap:
                (c2 if upper.lower() == chr(u) else loose).setdefault(cmap[ord(upper)], small)
    c2 = {**loose, **c2}
    if c2:
        out["c2sc"] = _single("c2sc", sorted(c2.items()), names)
    return out


def _kern(master: dict, have: set, groups: dict, glyphs: dict) -> dict:
    kern = master.get("kerning") or {}
    if not kern:
        return {}
    used = {g for g, members in groups.items() if kerning.is_group(g) and any(m in have for m in members)}

    kept = {g: [m for m in ms if m in have] for g, ms in groups.items() if g in used}

    def rtl(name):
        return kerning.direction_of(name, glyphs, kept) == "rtl"

    def ref(name):
        return "@" + cls(name) if name in used else name

    specific, mixed, classes = [], [], []
    for left, rights in sorted(kern.items()):
        lg = kerning.is_group(left)
        if not (left in have or left in used):
            continue
        for right, value in sorted(rights.items()):
            if not value or not (right in have or right in used):
                continue
            v = int(round(value))
            record = "<%d 0 %d 0>" % (v, v) if rtl(left) or rtl(right) else str(v)
            rg = kerning.is_group(right)
            line = "pos %s %s %s;" % (ref(left), ref(right), record)
            (classes if lg and rg else mixed if lg or rg else specific).append(line)
    if not (specific or mixed or classes):
        return {}
    defs = "\n".join("@%s = [%s];" % (cls(g), " ".join(m for m in groups[g] if m in have)) for g in sorted(used))
    body = "\n".join(["  " + s for s in specific] + ["  enum " + s for s in mixed] + ["  " + s for s in classes])
    return {"kern": (defs, "feature kern {\n%s\n} kern;" % body)}


def _marks(master: dict, order: list) -> dict:
    glyphs = master["glyphs"]
    marks: dict = {}
    bases: dict = {}
    for n in order:
        for a in glyphs[n].get("anchors", []):
            name = a.get("name") or ""
            if name.startswith("_") and len(name) > 1:
                marks.setdefault(name[1:], {})[n] = a
            elif name and not re.search(r"_\d+$", name):
                bases.setdefault(name, {})[n] = a
    classes, mark_lines, mkmk_lines = [], [], []
    for anchor, members in sorted(marks.items()):
        mc = "@MC_%s" % cls(anchor)
        for n, a in members.items():
            classes.append("markClass %s <anchor %d %d> %s;" % (n, round(a["x"]), round(a["y"]), mc))
        for n, a in sorted(bases.get(anchor, {}).items()):
            line = "pos %s %s <anchor %d %d> mark %s;" % ("mark" if n in _all_marks(marks) else "base", n, round(a["x"]), round(a["y"]), mc)
            (mkmk_lines if n in _all_marks(marks) else mark_lines).append(line)
    out = {}
    if mark_lines:
        out["mark"] = ("\n".join(classes), "feature mark {\n%s\n} mark;" % "\n".join("  " + x for x in mark_lines))
    if mkmk_lines:
        out["mkmk"] = ("" if mark_lines else "\n".join(classes), "feature mkmk {\n%s\n} mkmk;" % "\n".join("  " + x for x in mkmk_lines))
    return out


def _all_marks(marks: dict) -> set:
    return {n for members in marks.values() for n in members}


def languages(project: dict, master_index: int = 0) -> list:
    glyphs = project["masters"][master_index]["glyphs"]
    codes = {u for g in glyphs.values() for u in g.get("unicodes", [])}
    scripts = [tag for tag, ranges in SCRIPTS if any(lo <= u <= hi for u in codes for lo, hi in ranges)]
    lines = ["languagesystem DFLT dflt;"]
    for tag in scripts or ["latn"]:
        lines.append("languagesystem %s dflt;" % tag)
    for entry in (project.get("fea") or {}).get("languages", []):
        script, lang = entry.split()[:2]
        if script in (scripts or ["latn"]):
            lines.append("languagesystem %s %s;" % (script, lang))
    return lines


def generate(project: dict, master_index: int = 0) -> dict:
    master = project["masters"][master_index]
    glyphs = master["glyphs"]
    order = [n for n in project["glyphOrder"] if n in glyphs]
    have = set(order)
    cmap = _cmap(glyphs, order)
    names = (project.get("fea") or {}).get("names", {})
    out: dict = {}
    out.update(_positional(order, have, cmap))
    if project.get("kind") == "icons":
        out.update(_icon_liga(project, glyphs, have, cmap))
    else:
        out.update(_ligatures(order, have))
    for tag, suffixes, _ in SUFFIXES:
        if tag in ("smcp", "c2sc"):
            continue
        pairs = _with_suffix(order, have, suffixes)
        if tag == "tnum":
            pairs = [p for p in pairs if p[0].split(".")[0] in FIGURES]
        if pairs:
            out[tag] = _single(tag, pairs, names)
    out.update(_small_caps(order, have, glyphs, cmap, names))
    out.update(_frac(have))
    out.update(_kern(master, have, project.get("groups") or {}, glyphs))
    out.update(_marks(master, order))
    return {t: out[t] for t in ORDER if t in out}


def build(project: dict, master_index: int = 0, text: str | None = None) -> tuple:
    person = (project.get("features") or "") if text is None else text
    mine = defined_tags(person)
    off = set((project.get("fea") or {}).get("off", []))
    gen = generate(project, master_index)
    if "mkmk" in gen and "mark" in gen and not gen["mkmk"][0] and ("mark" in off or "mark" in mine) and not re.search(r"\bmarkClass\b", strip_comments(person)):
        gen["mkmk"] = (gen["mark"][0], gen["mkmk"][1])
    parts = []
    if not re.search(r"\blanguagesystem\b", strip_comments(person)):
        parts.append("\n".join(languages(project, master_index)))
    head = "\n".join(parts) + ("\n" if parts else "")
    used = [t for t in gen if t not in mine and t not in off]
    tail = "\n".join(x for t in used for x in gen[t] if x)
    full = head + person + ("\n" if person and not person.endswith("\n") else "") + tail
    return full, len(head.splitlines()), len(person.splitlines()), used, gen


def lock_text(project: dict, tag: str, master_index: int = 0) -> str:
    gen = generate(project, master_index)
    if tag not in gen:
        return ""
    classes, body = gen[tag]
    if tag == "mkmk" and not classes and "mark" in gen and not re.search(r"\bmarkClass\b", strip_comments(project.get("features") or "")):
        classes = gen["mark"][0]
    return ("%s\n%s" % (classes, body)).strip() + "\n"
