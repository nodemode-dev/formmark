import copy
import re
import tempfile
from pathlib import Path

import ufo2ft
from fontTools.designspaceLib import DesignSpaceDocument
from fontTools.otlLib.builder import buildStatTable
from fontTools.ttLib import TTFont
from ufo2ft.featureWriters import KernFeatureWriter, MarkFeatureWriter
from ufo2ft.outlineCompiler import OutlineOTFCompiler

from app.build import colour, hinting, overlaps, tthint
from app.core import config
from app.build import varc as varc_table
from app.doc import booleans, features, fmark, interp, model, paths, tthints, varc, variation

UFO2FT_TAGS = ("kern", "mark", "mkmk")


def _can(module: str) -> bool:
    import importlib.util

    try:
        return importlib.util.find_spec(module) is not None
    except (ImportError, ValueError):
        return False


def _cff_level():
    return ufo2ft.CFFOptimization.SUBROUTINIZE if _can("cffsubr") else ufo2ft.CFFOptimization.SPECIALIZE


def _limits(fmt: str) -> list:
    notes = []
    if not paths.available():
        notes.append(config.not_on_android("Removing overlaps while building", "Overlapping contours are kept as drawn; most systems render them correctly.") if config.on_android() else "Overlaps were kept: skia-pathops is missing.")
    if fmt == "otf" and not _can("cffsubr"):
        notes.append(config.not_on_android("CFF subroutinisation", "The font is correct, only larger.") if config.on_android() else "The CFF was not subroutinised: cffsubr is missing.")
    return notes


def _writers(project: dict) -> list:
    off = set((project.get("fea") or {}).get("off", []))
    out = []
    if "kern" not in off:
        out.append(KernFeatureWriter())
    if not {"mark", "mkmk"} <= off:
        out.append(MarkFeatureWriter())
    return out


def feature_text(project: dict, master_index: int = 0) -> str:
    person = project.get("features") or ""
    mine = features.defined_tags(person)
    off = set((project.get("fea") or {}).get("off", []))
    gen = features.generate(project, master_index)
    head = "" if re.search(r"\blanguagesystem\b", features.strip_comments(person)) else "\n".join(features.languages(project, master_index)) + "\n"
    tail = "\n".join(x for t, parts in gen.items() if t not in mine and t not in off and t not in UFO2FT_TAGS for x in parts if x)
    return head + person + ("\n" if person and not person.endswith("\n") else "") + tail


def family(project: dict) -> str:
    return str(project["masters"][0]["info"].get("familyName") or project["name"])


def safe(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "", text) or "Font"


def styles(project: dict) -> list:
    if project.get("instances") and project["axes"]:
        return [i["name"] for i in project["instances"] if i.get("static", True)]
    return [m["info"].get("styleName") or m["name"] for m in project["masters"]]


def stems(project: dict) -> list:
    used, out = set(), []
    for style in styles(project):
        plain = "%s-%s" % (safe(family(project)), safe(style))
        stem, n = plain, 2
        while stem.lower() in used:
            stem, n = "%s-%d" % (plain, n), n + 1
        used.add(stem.lower())
        out.append(stem)
    return out


def file_names(project: dict, want: set) -> list:
    web = [f for f in ("woff", "woff2") if f in want]
    static = [f for f in ("otf", "ttf") if f in want]
    variable = [ending for f, ending in (("variable", "ttf"), ("cff2", "otf")) if f in want]
    return (["%s.%s" % (stem, ending) for stem in stems(project) for ending in static + web if static]
            + ["%s-VF.%s" % (safe(family(project)), ending) for ending in variable + web if variable])


class PlainNames(OutlineOTFCompiler):
    def setupTable_CFF(self):
        super().setupTable_CFF()
        cff = self.otf["CFF "].cff
        top, name = cff.topDictIndex[0], cff.fontNames[0]
        for field, plain in (("FullName", name), ("FamilyName", name.partition("-")[0])):
            if getattr(top, field).encode("latin-1", "ignore").decode("latin-1") != getattr(top, field):
                setattr(top, field, plain)


def ufo_for(project: dict, master_index: int = 0, style: str | None = None, ps_name: str = ""):
    font = fmark.ufo_from_master(booleans.flat_master(project, master_index), project)
    font.info.familyName = family(project)
    if style:
        font.info.styleName = style
    font.info.styleName = font.info.styleName or "Regular"
    font.info.postscriptFontName = ps_name or "%s-%s" % (safe(font.info.familyName), safe(font.info.styleName))
    font.features.text = feature_text(project, master_index)
    if not font.info.postscriptBlueValues:
        info = project["masters"][master_index]["info"]
        upm = float(info.get("unitsPerEm", 1000))
        over = max(1, round(upm * 0.012))
        tops = sorted({int(v) for v in (info.get("xHeight"), info.get("capHeight"), info.get("ascender")) if v})
        zones = [-over, 0] + [z for t in tops for z in (t, t + over)]
        font.info.postscriptBlueValues = zones[:14]
    own = tthints.loose_settings(project["masters"][master_index].get("ttHinting"))
    if not font.info.postscriptStemSnapV and not font.info.postscriptStemSnapH and own and own["stems"]:
        for axis, field in (("x", "postscriptStemSnapV"), ("y", "postscriptStemSnapH")):
            widths = list(dict.fromkeys(round(s["width"]) for s in own["stems"] if s["axis"] == axis))[:12]
            if widths:
                setattr(font.info, field, widths)
    if not font.info.postscriptStemSnapV:
        v, h = _stems(project["masters"][master_index])
        if v:
            font.info.postscriptStemSnapV = [v]
        if h and not font.info.postscriptStemSnapH:
            font.info.postscriptStemSnapH = [h]
    if ".notdef" not in font:
        g = font.newGlyph(".notdef")
        g.width = int(project["masters"][master_index]["info"].get("unitsPerEm", 1000) * 0.5)
    order = [".notdef"] + [n for n in font.lib.get("public.glyphOrder", []) if n != ".notdef"]
    font.lib["public.glyphOrder"] = order
    return font


def _runs(segments: list, at: float, vertical: bool) -> list:
    xs = []
    for (x0, y0), (x1, y1) in segments:
        a0, a1, b0, b1 = (x0, x1, y0, y1) if vertical else (y0, y1, x0, x1)
        if (a0 <= at < a1) or (a1 <= at < a0):
            xs.append(b0 + (at - a0) * (b1 - b0) / (a1 - a0))
    xs.sort()
    return [xs[i + 1] - xs[i] for i in range(0, len(xs) - 1, 2)]


def _stems(master: dict) -> tuple:
    from app.doc.kerning import _Flat
    from app.doc import outline

    glyphs = master["glyphs"]
    info = master["info"]
    mid = float(info.get("xHeight") or info.get("capHeight") or 500) / 2
    v = h = 0
    for name in ("l", "I", "n", "H"):
        if name in glyphs and glyphs[name].get("contours"):
            pen = _Flat()
            outline.draw(glyphs[name], glyphs, pen)
            runs = _runs(pen.segments, mid, False)
            if runs:
                v = round(min(runs))
                break
    for name in ("o", "O", "H", "e"):
        if name in glyphs and glyphs[name].get("contours"):
            pen = _Flat()
            outline.draw(glyphs[name], glyphs, pen)
            runs = _runs(pen.segments, glyphs[name].get("width", 0) / 2, True)
            if runs:
                h = round(min(runs))
                break
    return v, h


def static_sources(project: dict) -> list:
    project = booleans.flat_project(project)
    if project.get("instances") and project["axes"]:
        out = []
        for inst in project["instances"]:
            if not inst.get("static", True):
                continue
            single = interp.instance_project(project, inst["location"], design_coords=True)
            out.append((inst["name"], varc.flatten_instance(project, single, dict(inst["location"])), 0))
        return out
    flat = varc.flatten_project(project)
    return [(m["info"].get("styleName") or m["name"], flat, i) for i, m in enumerate(project["masters"])]


def _finish(font: TTFont, path: Path, woff: bool, woff2: bool) -> list:
    font.save(path)
    files = [path]
    for flavor, on in (("woff", woff), ("woff2", woff2)):
        if on:
            f = TTFont(path)
            f.flavor = flavor
            out = path.with_suffix("." + flavor)
            f.save(out)
            files.append(out)
    return files


def build_static(project: dict, folder: Path, fmt: str, hint: bool, woff: bool, woff2: bool, download: bool = False, progress=None, colour_version: int | None = None, svg: bool = False, hinter: str = "") -> dict:
    files, notes = [], _limits(fmt)
    tt = hinter or ("ttfautohint" if hint else "none")
    for (style, source, i), stem in zip(static_sources(project), stems(project)):
        if progress:
            progress("Building %s %s" % (style, fmt.upper()))
        ufo = ufo_for(source, i, style, stem)
        writers = _writers(source)
        path = folder / ("%s.%s" % (stem, fmt))
        plain = "%s-%s" % (safe(family(project)), safe(style))
        if stem != plain:
            notes.append("The style %s is in %s, because another style already has the file name %s.%s" % (style, path.name, plain, fmt))
        kept: list = []
        options = {"removeOverlaps": paths.available(), "preProcessorClass": overlaps.pre_processor(fmt, kept), "featureWriters": writers}
        if fmt == "otf":
            font = ufo2ft.compileOTF(ufo, optimizeCFF=_cff_level(), outlineCompilerClass=PlainNames, **options)
        elif tt == "formmark":
            report: dict = {}
            font = ufo2ft.compileTTF(ufo, postProcessorClass=tthint.post_processor(source, i, report), **options)
            notes.append(tthint.note(path.name, report))
        else:
            font = ufo2ft.compileTTF(ufo, **options)
        if kept:
            notes.append(overlaps.note(path.name, kept))
        if colour_version is not None:
            tables = colour.add_colour(font, source, colour_version, svg, i)
            if tables:
                notes.append("%s has %s" % (path.name, ", ".join(tables)))
        font.save(path)
        if hint and fmt == "otf" or fmt == "ttf" and tt == "ttfautohint":
            try:
                notes.append("%s hinted by %s" % (path.name, hinting.hint_otf(path) if fmt == "otf" else hinting.hint_ttf(path, download, progress)))
            except Exception as exc:
                notes.append("%s not hinted: %s" % (path.name, exc))
        files += _finish(TTFont(path), path, woff, woff2)
    return {"files": [str(f) for f in files], "notes": notes}


def _name_axes(font: TTFont, project: dict) -> None:
    named = {n["tag"]: n["values"] for n in variation.axis_names(project)}
    if not any(named.values()):
        return
    axes = []
    for k, a in enumerate(font["fvar"].axes):
        bold = {v["value"] for v in named.get(a.axisTag, [])}
        values = []
        for v in named.get(a.axisTag, []):
            linked = {"linkedValue": 700} if a.axisTag == "wght" and v["value"] == 400 and 700 in bold else {}
            values.append({"value": v["value"], "name": v["name"], "flags": 2 if v["elidable"] else 0, **linked})
        axes.append({"tag": a.axisTag, "name": font["name"].getDebugName(a.axisNameID) or a.axisTag, "ordering": k, "values": values})
    buildStatTable(font, axes, elidedFallbackName=2, macNames=False)


def build_variable(project: dict, folder: Path, fmt: str, woff: bool, woff2: bool, progress=None, colour_version: int | None = None, svg: bool = False,
                   keep_varc: bool = False) -> dict:
    if not project["axes"] or len(project["masters"]) < 2:
        raise model.ModelError("A variable font needs at least one axis and two masters.")
    report = interp.check(project)
    if report["incompatible"]:
        raise model.ModelError("%d glyphs are not compatible between masters; run interp.check." % report["incompatible"])
    if progress:
        progress("Building the variable %s" % ("TTF" if fmt == "ttf" else "CFF2 OTF"))
    notes = []
    keys, kept = {}, []
    with_varc = keep_varc and fmt == "ttf" and varc.has_variation(project)
    if keep_varc and fmt != "ttf":
        notes.append("Variable components are kept as a VARC table only in the variable TTF; the CFF2 font has them decomposed.")
    with tempfile.TemporaryDirectory() as tmp:
        staged = copy.deepcopy(varc.flatten_project(booleans.flat_project(project)))
        for m in staged["masters"]:
            m["info"]["familyName"] = family(project)
        where = fmark.save(staged, Path(tmp) / "build.fmark")
        ds = DesignSpaceDocument.fromfile(str(where / fmark.DESIGNSPACE))
        text = feature_text(project, 0)
        names = [m["name"] for m in project["masters"]]
        for source in ds.sources:
            source.font = fmark._open_ufo(Path(source.path))
            source.font.features.text = text
            if colour_version is not None and not source.layerName and source.name in names:
                source.font.lib.update(colour.lib_keys(project, names.index(source.name), colour_version, set(source.font.keys())))
        ds.instances = [i for i in ds.instances if (i.lib or {}).get("ai.formmark.export", {}).get("variable", True)]
        if with_varc:
            keys = varc_table.hidden_axes(project)
            varc_table.add_sources(ds, project, keys)
        if fmt == "ttf":
            font = ufo2ft.compileVariableTTF(ds, featureWriters=_writers(project))
        else:
            font = ufo2ft.compileVariableCFF2(ds, featureWriters=_writers(project))
    _name_axes(font, project)
    if with_varc:
        kept = varc_table.add_table(font, project, keys, varc_table.candidates(project))
    path = folder / ("%s-VF.%s" % (safe(family(project)), "ttf" if fmt == "ttf" else "otf"))
    if with_varc:
        notes.append("%s keeps %d glyphs as variable components in a VARC table%s, with decomposed outlines for programs that do not read it." %
                     (path.name, len(kept), " and %d glyph axes as hidden axes" % len(keys) if keys else ""))
    elif varc.has_variation(project):
        notes.append("%s has variable components and skins decomposed into outlines at each master." % path.name)
    if colour_version is not None:
        tables = (["COLR v%d" % font["COLR"].version, "CPAL"] if "COLR" in font else []) + colour.add_colour(font, project, colour_version, svg, 0, colr=False)
        if tables:
            notes.append("%s has %s" % (path.name, ", ".join(tables)))
    return {"files": [str(f) for f in _finish(font, path, woff, woff2)], "notes": notes}
