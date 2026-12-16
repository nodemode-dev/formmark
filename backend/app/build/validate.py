from app.doc import booleans, paths

OVERLAP_LIMIT = 3000


def check(project: dict, master_index: int = 0) -> dict:
    errors, warnings = [], []
    m = project["masters"][master_index]
    info, glyphs = m["info"], m["glyphs"]
    if not str(info.get("familyName") or "").strip():
        errors.append({"kind": "names", "text": "The family name is empty."})
    upm = info.get("unitsPerEm", 1000)
    if not 16 <= int(upm) <= 16384:
        errors.append({"kind": "metrics", "text": "Units per em must be between 16 and 16384."})
    if info.get("ascender", 1) <= info.get("descender", 0):
        errors.append({"kind": "metrics", "text": "The ascender must be above the descender."})
    if project.get("kind") == "font" and ".notdef" not in glyphs:
        warnings.append({"kind": "glyphs", "text": "There is no .notdef glyph; one is made empty."})
    seen: dict = {}
    for name in project["glyphOrder"]:
        g = glyphs.get(name)
        if g is None:
            continue
        for u in g.get("unicodes", []):
            if u in seen:
                errors.append({"kind": "duplicates", "glyph": name, "text": "U+%04X is on both %s and %s." % (u, seen[u], name)})
            seen.setdefault(u, name)
        skinned = {s.get("contour") for s in g.get("skins") or []}
        for i, c in enumerate(g.get("contours", [])):
            if c and c[0].get("type") == "move" and i not in skinned:
                warnings.append({"kind": "open", "glyph": name, "text": "Contour %d of %s is open; it is closed in the build." % (i + 1, name)})
        for comp in g.get("components", []):
            if comp["base"] not in glyphs:
                errors.append({"kind": "components", "glyph": name, "text": "%s uses %s, which does not exist." % (name, comp["base"])})
        if g.get("unicodes") and not g.get("contours") and not g.get("components") and name not in ("space", "nbspace", "uni00A0") and g.get("width", 0) == 0:
            warnings.append({"kind": "empty", "glyph": name, "text": "%s has a code point but no drawing and no width." % name})
    checked = 0
    if not paths.available():
        warnings.append({"kind": "overlap", "text": "Overlaps were not checked: removing overlaps is not available in this build, so the build keeps contours as drawn."})
    for name in project["glyphOrder"] if paths.available() else []:
        g = glyphs.get(name)
        if g and g.get("booleans"):
            try:
                g = booleans.flat(g, glyphs)
            except Exception:
                warnings.append({"kind": "boolean", "glyph": name, "text": "The live booleans of %s could not be computed; the build draws its operands as they are." % name})
                continue
        if not g or len(g.get("contours", [])) < 2:
            continue
        checked += 1
        if checked > OVERLAP_LIMIT:
            warnings.append({"kind": "overlap", "text": "Overlaps were checked in the first %d glyphs only." % OVERLAP_LIMIT})
            break
        try:
            merged = paths.remove_overlap(g["contours"])
        except Exception:
            continue
        before = {(round(p["x"]), round(p["y"])) for c in g["contours"] for p in c if p.get("type")}
        after = {(round(p["x"]), round(p["y"])) for c in merged for p in c if p.get("type")}
        if after - before:
            warnings.append({"kind": "overlap", "glyph": name, "text": "%s has overlapping contours; they are merged in the build." % name})
    return {"ok": not errors, "errors": errors, "warnings": warnings[:2000]}
