import re

PRESENTATION = frozenset((
    "alignment-baseline", "baseline-shift", "clip-path", "clip-rule", "color", "color-interpolation", "color-interpolation-filters", "display",
    "dominant-baseline", "fill", "fill-opacity", "fill-rule", "filter", "flood-color", "flood-opacity", "font-family", "font-size", "font-stretch",
    "font-style", "font-variant", "font-weight", "letter-spacing", "lighting-color", "marker-end", "marker-mid", "marker-start", "mask", "opacity",
    "overflow", "paint-order", "stop-color", "stop-opacity", "stroke", "stroke-dasharray", "stroke-dashoffset", "stroke-linecap", "stroke-linejoin",
    "stroke-miterlimit", "stroke-opacity", "stroke-width", "text-anchor", "text-decoration", "vector-effect", "visibility", "word-spacing"))
SHAPING = ("fill", "stroke", "display", "visibility", "opacity")
DECLARATION = re.compile(r"([-\w]+)\s*:\s*((?:url\([^)]*\)|\"[^\"]*\"|'[^']*'|[^;{}])+)")
COMPOUND = re.compile(r"(\*|-?[^\W\d][\w-]*)?((?:[.#]-?[^\W\d][\w-]*)*)")


def _tag(el) -> str:
    return el.tag.split("}", 1)[1] if isinstance(el.tag, str) and "}" in el.tag else str(el.tag)


def declarations(text: str) -> list:
    out = []
    for name, value in DECLARATION.findall(text or ""):
        value, mark, word = value.partition("!")
        if value.strip():
            out.append((name.lower(), value.strip(), bool(mark) and word.strip().lower() == "important"))
    return out


def _blocks(css: str):
    at = 0
    while (start := css.find("{", at)) >= 0:
        depth, end = 1, start + 1
        while end < len(css) and depth:
            depth += {"{": 1, "}": -1}.get(css[end], 0)
            end += 1
        yield css[at:start].rsplit(";", 1)[-1].strip(), css[start + 1:end - 1 if not depth else end]
        at = end


def _selector(text: str):
    steps, direct = [], False
    for word in re.sub(r"\s*>\s*", " > ", text).split():
        if word == ">":
            direct = True
            continue
        m = COMPOUND.fullmatch(word)
        if not m:
            return None
        marks = re.findall(r"([.#])([\w-]+)", m.group(2))
        steps.append(((m.group(1) or "").replace("*", ""), [n for k, n in marks if k == "."], [n for k, n in marks if k == "#"], direct))
        direct = False
    return steps if steps and not direct else None


def _fits(el, step) -> bool:
    tag, classes, ids, _ = step
    return (not tag or _tag(el) == tag) and all(i == el.attrib.get("id") for i in ids) and set(classes) <= set((el.attrib.get("class") or "").split())


def _matches(el, steps, parents) -> bool:
    if not _fits(el, steps[-1]):
        return False
    if len(steps) == 1:
        return True
    up = parents.get(el)
    while up is not None:
        if _matches(up, steps[:-1], parents):
            return True
        if steps[-1][3]:
            return False
        up = parents.get(up)
    return False


def inline(root) -> bool:
    sheets = [el for el in root.iter() if _tag(el) == "style"]
    if not sheets:
        return True
    known, order, rules = True, 0, {}
    for sheet in sheets:
        css = re.sub(r"/\*.*?\*/|<!--|-->", " ", "".join(sheet.itertext()), flags=re.S)
        for head, body in _blocks(css):
            given = declarations(body)
            for text in [head] if head.startswith("@") else head.split(","):
                steps = _selector(text)
                if steps is None:
                    known = known and not any(name.startswith(SHAPING) for name, _, _ in given)
                    continue
                tag, classes, ids, _ = steps[-1]
                key = "#" + ids[0] if ids else "." + classes[0] if classes else tag
                weight = (sum(len(s[2]) for s in steps), sum(len(s[1]) for s in steps), sum(1 for s in steps if s[0]))
                order += 1
                rules.setdefault(key, []).append((weight, order, steps, given))
    parents = {child: el for el in root.iter() for child in el}
    for el in root.iter():
        keys = ["", _tag(el)] + ["." + c for c in dict.fromkeys((el.attrib.get("class") or "").split())] + (["#" + el.attrib["id"]] if el.attrib.get("id") else [])
        found = [r for key in keys for r in rules.get(key, []) if _matches(el, r[2], parents)]
        if not found:
            continue
        first, last = [], []
        for _, _, _, given in sorted(found, key=lambda r: r[:2]):
            for name, value, strong in given:
                if strong:
                    last.append("%s:%s" % (name, value))
                elif name in PRESENTATION:
                    el.attrib[name] = value
                else:
                    first.append("%s:%s" % (name, value))
        style = ";".join(first + [s for s in [(el.attrib.get("style") or "").strip().strip(";")] if s] + last)
        if style:
            el.attrib["style"] = style
    for sheet in sheets:
        if sheet in parents:
            parents[sheet].remove(sheet)
    return known
