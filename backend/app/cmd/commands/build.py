import json
import os
import re
import shutil
import tempfile
import time
from pathlib import Path

from app.build import fonts, hinting, iconfont, install, jobs, validate
from app.cmd.commands.autohint import project_hinting
from app.cmd.commands.glyph import MASTER
from app.cmd.registry import CommandError, Exists, Param, command
from app.core import config
from app.doc import fmark, model
from app.export import icons as exporter

FOLDER = Param("folder", "string", "Where to write; a new folder under FormMark's data folder when left out.", False, 1000)
OVERWRITE = Param("overwrite", "boolean", "true replaces files of the same names that are already in the folder given, which may be the originals; when left out, nothing is written if there are any, and they are named. Ask the person first.", False)
BASKET = "export-basket.json"
HEX = re.compile(r"^#?([0-9a-fA-F]{3}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})$")


def _folder(folder: str, label: str) -> Path:
    if folder:
        out = Path(folder).expanduser()
    else:
        out = Path(config.data_dir()) / "builds" / ("%s-%s" % (re.sub(r"[^A-Za-z0-9]+", "-", label).strip("-") or "build", time.strftime("%Y%m%d-%H%M%S")))
    out.mkdir(parents=True, exist_ok=True)
    return out


def _refuse_taken(folder: str, out: Path, names, overwrite: bool) -> None:
    there = [] if overwrite or not folder else [n for n in dict.fromkeys(names) if os.path.lexists(os.path.normpath(out / n))]
    if there:
        raise Exists("%s already has %s." % (out, fmark.listed(there)), "overwrite")


def _hand_over(made: list, stage: Path, folder: str, out: Path, overwrite: bool) -> None:
    names = [os.path.relpath(f, stage) for f in dict.fromkeys(made)]
    _refuse_taken(folder, out, names, overwrite)
    for name in names:
        target = Path(os.path.normpath(out / name))
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(stage / name, target)


def _job(kind: str, work):
    try:
        return jobs.run(kind, work)
    except jobs.Busy as exc:
        raise CommandError(str(exc)) from None
    except model.ModelError as exc:
        raise CommandError(str(exc)) from None


@command("build.validate", "Check Before Building",
         "Check a project before building: family name, metrics, duplicate code points, open contours, missing components, empty mapped glyphs and overlaps. Errors stop a build; warnings say what the build fixes.",
         params=(MASTER,), read_only=True, destructive=False, idempotent=True)
def build_validate(doc, master: str = "") -> dict:
    data = doc.need()
    return validate.check(data, model.master_index(data, master or None))


@command("build.hinters", "Hinting Tools", "Say which hinting tools are ready: otfautohint for CFF fonts, ttfautohint for TrueType, which FormMark downloads on request and checks against its record, and FormMark's own TrueType hinting, always ready.",
         params=(), read_only=True, destructive=False, idempotent=True)
def build_hinters(doc) -> dict:
    return {**hinting.status(), "formmark": {"available": True, "licence": "Apache-2.0"}, "jobs": jobs.state()}


@command("build.font", "Build Font",
         "Build the font: static OTF and TTF for each master, or each named instance marked static, a variable TTF or CFF2 OTF from the axes, with WOFF and WOFF2 beside them, optional automatic hinting and colour tables. Answers the files and notes; one build runs at a time.",
         params=(Param("formats", "string", "Any of otf, ttf, variable, cff2, woff, woff2, separated by commas; otf, ttf, woff2 when left out.", False, 200), FOLDER,
                 Param("hint", "boolean", "true hints static fonts: otfautohint for OTF, and ttfautohint for TTF unless hinter says otherwise; the project's autohint setting (font.set_hinting) when left out.", False),
                 Param("download", "boolean", "true lets FormMark download its checked ttfautohint when TTF hinting needs it.", False),
                 Param("colour", "string", "none, colr0 or colr1 for colour layers, with bitmap strikes (sbix, CBDT) and SVG glyph sources; colr1 adds gradients and variable colour and keeps flat layers as COLRv0; none when left out.", False, 10), Param("svg", "boolean", "true adds an SVG table for colour layers.", False),
                 Param("hinter", "string", "How static TTFs are hinted: none, ttfautohint, or formmark (each glyph's own TrueType hints, FormMark's autohinter for glyphs without them); ttfautohint when hint is true, none otherwise, when left out.", False, 12),
                 Param("varc", "boolean", "true keeps variable components in the variable TTF as a VARC table, with glyph axes as hidden axes and decomposed outlines beside them; static fonts always have them decomposed.", False), OVERWRITE),
         read_only=False, destructive=False, idempotent=False)
def build_font(doc, formats: str = "otf,ttf,woff2", folder: str = "", hint: bool | None = None, download: bool = False, colour: str = "none", svg: bool = False, hinter: str = "", varc: bool = False, overwrite: bool = False) -> dict:
    data = doc.need()
    want = {f.strip().lower() for f in formats.split(",") if f.strip()}
    bad = want - {"otf", "ttf", "variable", "cff2", "woff", "woff2"}
    if bad:
        raise CommandError("Unknown formats: %s." % ", ".join(sorted(bad)))
    if hinter not in ("", "none", "ttfautohint", "formmark"):
        raise CommandError("hinter is none, ttfautohint or formmark.")
    report = validate.check(data)
    if report["errors"]:
        raise CommandError("Fix these first: %s" % "; ".join(e["text"] for e in report["errors"][:6]))
    cv = {"none": None, "colr0": 0, "colr1": 1}.get(colour)
    if colour not in ("none", "colr0", "colr1"):
        raise CommandError("colour is none, colr0 or colr1.")
    out = _folder(folder, fonts.family(data))
    _refuse_taken(folder, out, fonts.file_names(data, want), overwrite)

    def work(progress):
        files, notes = [], []
        woff, woff2 = "woff" in want, "woff2" in want
        for fmt in ("otf", "ttf"):
            if fmt in want:
                web = fmt == "ttf" or "ttf" not in want
                hinted = project_hinting(data)[fmt] if hint is None else hint
                r = fonts.build_static(data, out, fmt, hinted, woff and web, woff2 and web, download, progress, cv, svg, hinter)
                files += r["files"]
                notes += r["notes"]
        for fmt, kind in (("variable", "ttf"), ("cff2", "otf")):
            if fmt in want:
                web = fmt == "variable" or "variable" not in want
                r = fonts.build_variable(data, out, kind, woff and web, woff2 and web, progress, cv, svg, varc)
                files += r["files"]
                notes += r["notes"]
                if hinter == "formmark" and fmt == "variable":
                    notes.append("The variable TTF is left unhinted: FormMark's TrueType hints are built into static TTFs.")
        return {"folder": str(out), "files": files, "notes": notes, "warnings": [w["text"] for w in report["warnings"][:40]]}

    return _job("font build", work)


@command("build.iconfont", "Build Icon Font",
         "Build the icon set as an icon font (TTF, WOFF2, WOFF) with Private Use Area code points that stay the same from build to build, ligature words, colour layers, a CSS file, a code point JSON and an HTML cheatsheet.",
         params=(FOLDER, Param("prefix", "string", "The CSS class prefix; icon when left out.", False, 40),
                 Param("colour", "string", "none, colr0 or colr1; colr0 when left out.", False, 10), Param("svg", "boolean", "true adds an SVG table for colour icons.", False), OVERWRITE),
         destructive=False, idempotent=False)
def build_iconfont(doc, folder: str = "", prefix: str = "icon", colour: str = "colr0", svg: bool = False, overwrite: bool = False) -> dict:
    data = doc.need()
    if not re.match(r"^[a-z][a-z0-9-]{0,39}$", prefix or ""):
        raise CommandError("The prefix is lowercase letters, digits and hyphens, starting with a letter.")
    cv = {"none": None, "colr0": 0, "colr1": 1}.get(colour, 0)
    out = _folder(folder, fonts.family(data) + " icon font")
    _refuse_taken(folder, out, ["%s.%s" % (fonts.safe(fonts.family(data)), ending) for ending in iconfont.ENDINGS], overwrite)
    result = _job("icon font build", lambda progress: iconfont.build(data, out, prefix, cv, svg, progress))
    points = result.pop("codepoints")
    if points != (data.get("icons") or {}).get("codepoints"):
        doc.set(("icons",), dict(data.get("icons") or {}, codepoints=points))
    result["folder"] = str(out)
    return result


def _basket_path() -> Path:
    return Path(config.data_dir()) / BASKET


def _basket() -> list:
    try:
        items = json.loads(_basket_path().read_text(encoding="utf-8"))
        return [i for i in items if isinstance(i, str)]
    except (OSError, ValueError):
        return []


@command("export.basket", "Export Basket",
         "Collect icons from many library sets and the open project into one basket for a single export: add or remove items like lucide:arrow-left or project:home, or clear it. Answers what the basket holds.",
         params=(Param("add", "string", "Items to add, separated by commas.", False, 20000), Param("remove", "string", "Items to remove.", False, 20000),
                 Param("clear", "boolean", "true empties the basket.", False)), session=True, destructive=False, idempotent=False)
def export_basket(doc, add: str = "", remove: str = "", clear: bool = False) -> dict:
    items = [] if clear else _basket()
    for x in [s.strip() for s in add.split(",") if s.strip()]:
        if ":" not in x:
            raise CommandError("Write items as set:name or project:name: %s" % x)
        if x not in items:
            items.append(x)
    drop = {s.strip() for s in remove.split(",") if s.strip()}
    items = [i for i in items if i not in drop][:5000]
    _basket_path().write_text(json.dumps(items, indent=1), encoding="utf-8")
    return {"items": items, "count": len(items)}


def _records(doc, source: str, names: str, master: str, location: str) -> tuple:
    data = doc.data
    sf = {}
    if source == "basket":
        items = _basket()
        lib = [i for i in items if not i.startswith("project:")]
        own = [i.split(":", 1)[1] for i in items if i.startswith("project:")]
        recs = (exporter.library_records(lib) if lib else []) + (exporter.project_records(data, [n for n in own if data and n in data["masters"][0]["glyphs"]]) if data and own else [])
        return recs, sf
    if source == "library":
        return exporter.library_records(list(dict.fromkeys(s.strip() for s in names.split(",") if s.strip()))), sf
    data = doc.need()
    targets = list(dict.fromkeys(n for n in re.split(r"[\s,]+", names) if n))
    if not targets:
        targets = iconfont.icon_names(data) if data.get("kind") == "icons" else [n for n in data["glyphOrder"] if n != ".notdef"]
    for n in targets:
        if n not in data["masters"][0]["glyphs"]:
            raise CommandError("There is no glyph %s." % n)
    loc = None
    if location:
        from app.cmd.commands.variable import _location

        loc = _location(doc, location, user=False)
    recs = exporter.project_records(data, targets, model.master_index(data, master or None), loc)
    wght = next((a for a in data["axes"] if a["tag"] == "wght"), None)
    if wght:
        for wid, v in (("Ultralight-S", 100), ("Regular-S", 400), ("Black-S", 900)):
            v = min(max(v, wght["minimum"]), wght["maximum"])
            for r in exporter.project_records(data, targets, 0, {wght["name"]: v}):
                sf.setdefault(r["name"], {})[wid] = r
    return recs, sf


def _whole(value, least: int) -> bool:
    try:
        return int(value) >= least
    except (TypeError, ValueError, OverflowError):
        return False


def _options(text: str, saved: dict) -> dict:
    try:
        given = json.loads(text) if text.strip() else {}
    except ValueError:
        raise CommandError("options is not JSON.") from None
    if not isinstance(given, dict):
        raise CommandError("options is a JSON object, like {\"sizes\": [24, 48]}.")
    opts = {k: v for k, v in {**saved, **given}.items() if not (k in ("sizes", "scales") and v == [])}
    if opts.get("case", "kebab") not in exporter.CASES:
        raise CommandError("case is one of %s." % ", ".join(exporter.CASES))
    for key in ("sizes", "scales"):
        if key in opts and not (isinstance(opts[key], list) and all(_whole(v, 1) for v in opts[key])):
            raise CommandError("%s is a list of whole numbers from 1, like [24, 48]." % key)
    if "precision" in opts and not _whole(opts["precision"], 0):
        raise CommandError("precision is a whole number from 0, the decimals of each point.")
    for key in ("colour", "background"):
        if opts.get(key) and not HEX.match(str(opts[key])):
            raise CommandError("%s is a hex colour like #1F2937, not %s." % (key, opts[key]))
    return opts


@command("export.icons", "Export Icons",
         "Export icons as files and code: svg, png, webp, jpg, pdf, ico, icns, xcode, android, adaptive, sfsymbols, ts, react, vue, svelte, sprite and web. From the open project (all icons, or names), the export basket, or library icons. Options set sizes, scales, precision, colour, names and zipping; a saved preset gives them all.",
         params=(Param("formats", "string", "Formats separated by commas; svg when left out.", False, 400), FOLDER,
                 Param("names", "string", "Glyph names, or library icons like lucide:x with source library; every icon when left out.", False, 40000),
                 Param("source", "string", "project, basket or library; project when left out.", False, 10),
                 Param("options", "string", "JSON: sizes, scales, precision, currentColour, colour, background, prefix, suffix, case (kebab, snake, camel, pascal, keep), appName, zip.", False, 4000),
                 Param("preset", "string", "A saved preset's name; its formats and options are used.", False, 60), MASTER,
                 Param("location", "string", "Export at a place on the axes, like Weight=600.", False, 2000), OVERWRITE),
         read_only=True, destructive=False, idempotent=False)
def export_icons(doc, formats: str = "svg", folder: str = "", names: str = "", source: str = "project", options: str = "", preset: str = "", master: str = "", location: str = "",
                 overwrite: bool = False) -> dict:
    opts = {}
    fmts = [f.strip() for f in formats.split(",") if f.strip()]
    if preset:
        p = _presets(doc).get(preset)
        if not p:
            raise CommandError("There is no preset %s." % preset)
        fmts, opts = list(p["formats"]), dict(p["options"])
    opts = _options(options, opts)
    recs, sf = _records(doc, source, names, master, location)
    if not recs:
        raise CommandError("Nothing to export.")
    label = (doc.data or {}).get("name", "icons") if source == "project" else source
    out = _folder(folder, label + " export")
    with tempfile.TemporaryDirectory(prefix="formmark-icons-") as tmp:
        stage = Path(tmp) / (out.name or "icons")
        stage.mkdir()
        try:
            result = _job("export", lambda progress: exporter.export(recs, stage, fmts, opts, sf))
        except model.ModelError as exc:
            raise CommandError(str(exc)) from None
        _hand_over(result["files"] + ([result["zip"]] if result.get("zip") else []), stage, folder, out, overwrite)
    result["files"] = [str(out / Path(f).relative_to(stage)) for f in result["files"]]
    if result.get("zip"):
        result["zip"] = str(out.with_name(Path(result["zip"]).name))
    result["folder"] = str(out)
    result["files"] = result["files"][:500]
    return result


def _presets(doc) -> dict:
    data = doc.need()
    return dict(data.get("exportPresets") or {})


@command("export.presets", "Export Presets", "List the export presets saved with the project.", params=(), read_only=True, destructive=False, idempotent=True)
def export_presets(doc) -> dict:
    return {"presets": _presets(doc)}


@command("export.preset", "Save Export Preset", "Save formats and options under a name with the project, or remove a preset with remove true.",
         params=(Param("name", "string", "The preset's name.", True, 60), Param("formats", "string", "Formats separated by commas.", False, 400),
                 Param("options", "string", "Options as JSON, like export.icons takes.", False, 4000), Param("remove", "boolean", "true removes the preset.", False)),
         destructive=False, idempotent=True)
def export_preset(doc, name: str, formats: str = "svg", options: str = "", remove: bool = False) -> dict:
    presets = _presets(doc)
    if remove:
        presets.pop(name, None)
    else:
        fmts = [f.strip() for f in formats.split(",") if f.strip()]
        bad = [f for f in fmts if f not in exporter.FORMATS]
        if bad:
            raise CommandError("Unknown formats: %s." % ", ".join(bad))
        opts = _options(options, {})
        presets[name] = {"formats": fmts, "options": opts}
    doc.set(("exportPresets",), presets)
    return {"presets": presets}


@command("build.verify", "Verify Built Fonts",
         "Open built fonts again and round trip each through fontTools' TTX XML and back, reporting the tables, glyph count, axes and any table that fails. Takes files or a build folder.",
         params=(Param("paths", "string", "Font files or a folder, separated by new lines.", True, 20000),), read_only=True, destructive=False, idempotent=True)
def build_verify(doc, paths: str) -> dict:
    import io

    from fontTools.ttLib import TTFont

    files = []
    for line in [p.strip() for p in paths.splitlines() if p.strip()]:
        p = Path(line).expanduser()
        files += sorted(f for f in p.iterdir() if f.suffix.lower() in (".otf", ".ttf", ".woff", ".woff2")) if p.is_dir() else [p]
    out = []
    for f in files[:200]:
        row = {"file": str(f), "ok": False}
        try:
            font = TTFont(f)
            xml = io.StringIO()
            font.saveXML(xml)
            back = TTFont()
            back.importXML(io.StringIO(xml.getvalue()))
            back.save(io.BytesIO())
            row.update(ok=True, tables=sorted(font.keys()), glyphs=len(font.getGlyphOrder()),
                       axes=[a.axisTag for a in font["fvar"].axes] if "fvar" in font else [], flavor=font.flavor or "")
        except Exception as exc:
            row["error"] = str(exc)[:300]
        out.append(row)
    return {"fonts": out, "ok": all(r["ok"] for r in out) and bool(out)}


@command("build.install", "Install Font for Testing", "Install a built OTF or TTF for the person's account so other apps can use it; FormMark marks it so build.uninstall can remove it again.",
         params=(Param("path", "string", "The built font file.", True, 1000),), session=True, destructive=False, idempotent=False)
def build_install(doc, path: str) -> dict:
    p = Path(path).expanduser()
    if not p.is_file():
        raise CommandError("There is no file %s." % path)
    try:
        return install.install(p)
    except (ValueError, OSError) as exc:
        raise CommandError(str(exc)) from None


@command("build.uninstall", "Remove Test Font", "Remove fonts FormMark installed for testing: one by its file name, or all of them.",
         params=(Param("path", "string", "A file name or path; every FormMark test font when left out.", False, 1000),), session=True, destructive=True, idempotent=True)
def build_uninstall(doc, path: str = "") -> dict:
    return {**install.remove(path), "left": install.installed()}
